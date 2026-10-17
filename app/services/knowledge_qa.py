"""知识库RAG问答服务。

融合混合检索结果 + 图谱推理证据 + 网络搜索,提供智能问答。
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

from app.core.graph_reasoner import GraphReasoner
from app.core.knowledge_graph import get_global_graph

logger = logging.getLogger(__name__)


@dataclass
class QASource:
    """引用来源。"""
    item_id: str
    title: str
    snippet: str
    score: float
    category: str = ""
    url: str = ""
    source_type: str = "local"


@dataclass
class QAResponse:
    """问答响应。"""
    answer: str
    sources: list[QASource] = field(default_factory=list)
    intent: str = ""
    entity: str = ""
    confidence: float = 0.0
    graph_answer: str = ""
    took_ms: int = 0
    used_llm: bool = False
    web_used: bool = False
    web_sources: list[QASource] = field(default_factory=list)


class KnowledgeQAService:
    """知识库RAG问答服务。"""

    WEB_CONFIDENCE_THRESHOLD = 0.3
    WEB_MIN_LOCAL_SOURCES = 2

    def __init__(self, knowledge_service=None, web_search=None):
        self._ks = knowledge_service
        self._graph = get_global_graph()
        self._reasoner = None
        self._web_search = web_search

    def _get_reasoner(self) -> GraphReasoner:
        if self._reasoner is None:
            self._reasoner = GraphReasoner(self._graph)
        return self._reasoner

    def _get_web_search(self):
        if self._web_search is not None:
            return self._web_search
        try:
            from app.services.web_search import get_web_search_service
            self._web_search = get_web_search_service()
            return self._web_search
        except Exception as e:
            logger.debug("Web search service unavailable: %s", e)
            return None

    async def answer(
        self,
        question: str,
        category: str | None = None,
        top_k: int = 5,
        use_web: bool = False,
        auto_web: bool = True,
    ) -> QAResponse:
        """回答问题,融合检索+图谱推理+可选网络搜索。

        Args:
            question: 用户问题
            category: 限定分类
            top_k: 本地检索返回数量
            use_web: 强制使用网络搜索
            auto_web: 本地结果不足时自动联网
        """
        t0 = time.perf_counter()
        response = QAResponse(answer="", sources=[], web_sources=[])

        graph_result = self._query_graph(question)
        if graph_result:
            response.intent = graph_result.intent
            response.confidence = graph_result.confidence
            response.graph_answer = graph_result.answer
            if graph_result.entities:
                response.entity = graph_result.entities[0].name

        search_results = await self._search(question, category, top_k)
        sources: list[QASource] = []
        for item in search_results:
            snippet = item.get("content", "")[:200]
            sources.append(QASource(
                item_id=item.get("id", ""),
                title=item.get("title", ""),
                snippet=snippet,
                score=item.get("score", 0.0),
                category=item.get("category", ""),
                source_type="local",
            ))
        response.sources = sources

        should_use_web = use_web or (
            auto_web
            and not use_web
            and (
                response.confidence < self.WEB_CONFIDENCE_THRESHOLD
                or len(sources) < self.WEB_MIN_LOCAL_SOURCES
            )
        )

        web_results: list[dict] = []
        if should_use_web:
            web_results = await self._web_search_query(question, top_k=min(top_k, 5))
            web_sources: list[QASource] = []
            for wr in web_results:
                web_sources.append(QASource(
                    item_id=wr.get("url", ""),
                    title=wr.get("title", ""),
                    snippet=wr.get("snippet", "")[:200],
                    score=wr.get("score", 0.0),
                    url=wr.get("url", ""),
                    source_type="web",
                ))
            response.web_sources = web_sources
            response.web_used = bool(web_sources)

        llm_answer = await self._try_llm(question, search_results, web_results, graph_result)
        response.used_llm = llm_answer is not None

        all_sources_for_fallback = sources + response.web_sources

        if llm_answer:
            response.answer = llm_answer
        elif graph_result and graph_result.answer and graph_result.confidence > 0.3:
            response.answer = graph_result.answer
            if all_sources_for_fallback:
                response.answer += "\n\n---\n**参考条目:**\n"
                for i, src in enumerate(all_sources_for_fallback[:5], 1):
                    marker = "🌐" if src.source_type == "web" else "📚"
                    response.answer += f"\n[{i}] {marker} {src.title}"
        elif all_sources_for_fallback:
            response.answer = "根据检索到以下相关内容:\n\n"
            for i, src in enumerate(all_sources_for_fallback[:top_k], 1):
                marker = "🌐" if src.source_type == "web" else "📚"
                response.answer += f"**[{i}] {marker} {src.title}**\n{src.snippet}\n\n"
            if response.web_used and response.web_sources:
                response.answer += "\n⚠️ 以上部分内容来自网络搜索,请核实引用来源。"
        else:
            response.answer = "抱歉,知识库及网络中均未找到相关内容。请尝试换个方式提问,或联系管理员添加相关知识。"

        response.took_ms = int((time.perf_counter() - t0) * 1000)
        return response

    def _query_graph(self, question: str):
        """图谱推理查询。"""
        try:
            reasoner = self._get_reasoner()
            result = reasoner.answer(question)
            return result
        except Exception as e:
            logger.warning("图谱推理失败: %s", e)
            return None

    async def _search(self, question: str, category: str | None, top_k: int) -> list[dict]:
        """混合检索。"""
        if not self._ks:
            return []
        try:
            from app.infrastructure.database import get_session_context
            async with get_session_context() as session:
                results = await self._ks.search(question, category=category, top_k=top_k, session=session)
            normalized = []
            for r in (results or []):
                meta = r.get("metadata", {}) or {}
                normalized.append({
                    "id": r.get("id", ""),
                    "title": meta.get("title", r.get("title", "")),
                    "content": r.get("content", ""),
                    "score": r.get("score", 0.0),
                    "category": meta.get("category", r.get("category", "")),
                })
            return normalized
        except Exception as e:
            logger.warning("知识检索失败: %s", e)
            return []

    async def _web_search_query(self, question: str, top_k: int = 5) -> list[dict]:
        """网络搜索查询。"""
        ws = self._get_web_search()
        if ws is None:
            return []
        try:
            resp = await ws.search(question, top_k=top_k)
            if resp.error or not resp.results:
                return []
            return [
                {
                    "title": r.title,
                    "url": r.url,
                    "snippet": r.snippet,
                    "content": f"{r.title}\n{r.snippet}",
                    "score": 0.5,
                    "source": "web",
                }
                for r in resp.results
            ]
        except Exception as e:
            logger.warning("网络搜索失败: %s", e)
            return []

    async def _try_llm(
        self,
        question: str,
        search_results: list[dict],
        web_results: list[dict],
        graph_result,
    ) -> str | None:
        """尝试用LLM生成回答,不可用返回None。"""
        try:
            from app.core.container import get_container
            container = get_container()
            if not container.has("llm_manager"):
                return None
            mgr = container.llm_manager()
            if mgr is None:
                return None
            if not getattr(mgr, "is_available", lambda: False)():
                return None

            context_parts: list[str] = []
            idx = 1
            for item in search_results[:5]:
                title = item.get("title", "")
                content = item.get("content", "")[:500]
                context_parts.append(f"[本地{idx}] {title}\n{content}")
                idx += 1
            for item in web_results[:5]:
                title = item.get("title", "")
                content = item.get("snippet", "")[:300]
                url = item.get("url", "")
                context_parts.append(f"[网络{idx}] {title} (来源: {url})\n{content}")
                idx += 1

            graph_ctx = ""
            if graph_result and graph_result.evidence:
                graph_ctx = "\n图谱知识:\n" + "\n".join(f"- {e}" for e in graph_result.evidence[:5])

            context = "\n\n".join(context_parts) + graph_ctx

            system_prompt = (
                "你是一个专业的审计知识助手。根据以下知识内容回答用户问题。"
                "回答要准确、简洁,引用相关法规条文时注明出处。"
                "如果上下文不足以回答问题,请明确说明。"
                "内容分为[本地]知识库资料和[网络]搜索结果,网络信息请标注来源URL,"
                "对于网络来源的信息需提醒用户核实,不要编造内容。"
            )
            user_prompt = f"问题: {question}\n\n参考知识:\n{context}\n\n请回答:"

            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]

            import asyncio
            loop = asyncio.get_event_loop()
            answer = await loop.run_in_executor(
                None, lambda: mgr.chat(messages) if hasattr(mgr, "chat") else None
            )
            return answer if answer and isinstance(answer, str) and len(answer) > 10 else None
        except Exception as e:
            logger.debug("LLM回答不可用: %s", e)
            return None
