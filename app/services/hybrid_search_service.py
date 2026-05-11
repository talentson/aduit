"""
混合知识检索服务
整合本地知识库(FAISS+RAG) + 联网搜索，为AI对话提供上下文支撑
架构：内部知识优先(70%) + 联网补充(30%)
"""
import json
import os
import time
import re
from typing import List, Dict, Any, Optional, Tuple
from app.core.logger import logger
from app.core.settings import settings
from app.core.settings import settings


class SearchResult:
    """统一检索结果"""
    def __init__(self, source: str, title: str, content: str, url: str = "",
                 score: float = 1.0, doc_type: str = "unknown",
                 metadata: Optional[Dict] = None):
        self.source = source      # "local" | "web"
        self.title = title
        self.content = content
        self.url = url
        self.score = score
        self.doc_type = doc_type  # "regulation" | "case" | "knowledge" | "web"
        self.metadata = metadata or {}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source,
            "title": self.title,
            "content": self.content,
            "url": self.url,
            "score": self.score,
            "doc_type": self.doc_type,
            "metadata": self.metadata,
        }

    def relevance_label(self) -> str:
        """中文可读性评分标签"""
        if self.score >= 0.85:
            return "高相关"
        elif self.score >= 0.6:
            return "中相关"
        elif self.score >= 0.3:
            return "低相关"
        return "参考"


class HybridSearchService:
    """
    混合检索服务
    本地FAISS向量检索 + 联网搜索，双路并行/串行获取后合并排序
    """

    def __init__(self):
        self._index_loaded = False
        self._web_search = None  # 延迟加载避免循环依赖
        self._embedding_model = "nomic-embed-text"
        self._dim = 768  # nomic-embed-text实测维度

    @property
    def web_search(self):
        """延迟加载联网搜索服务（绕过包导入避免循环依赖）"""
        if self._web_search is None:
            try:
                import importlib.util
                spec = importlib.util.spec_from_file_location(
                    "_web_search",
                    r"E:\audit\app\services\web_search_service.py"
                )
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                get_fn = getattr(mod, 'get_web_search_service', None)
                if get_fn:
                    self._web_search = get_fn()
                else:
                    self._web_search = mod.WebSearchService()
            except Exception as e:
                import logging
                logging.getLogger().warning(f"联网搜索服务加载失败: {e}")
                self._web_search = None
        return self._web_search

    def search(self, query: str, k: int = 5, include_web: bool = True,
              web_k: int = 3, language: str = "zh") -> Dict[str, Any]:
        """
        统一检索入口

        Args:
            query: 用户查询
            k: 本地检索数量
            include_web: 是否启用联网搜索
            web_k: 联网搜索数量
            language: 搜索语言

        Returns:
            {
                "local": [SearchResult],      # 本地知识库结果
                "web": [SearchResult],        # 联网搜索结果
                "total_local": int,
                "total_web": int,
                "web_available": bool,
                "query_expanded": str,
                "time_ms": int
            }
        """
        start = time.time()
        
        # 1. 本地检索（始终执行）
        local_results = self._search_local(query, k)
        
        # 2. 判断是否需要联网
        need_web = include_web and self.web_search is not None and self.web_search.should_search_online(query)
        
        web_results = []
        web_available = self.web_search is not None and self.web_search._check_prosearch()
        
        if need_web and web_available:
            try:
                web_raw = self.web_search.search(query, k=web_k, language=language)
                web_results = [
                    SearchResult(
                        source="web",
                        title=r.title,
                        content=r.content,
                        url=r.url,
                        score=r.score,
                        doc_type="web",
                        metadata={"search_source": r.source}
                    )
                    for r in web_raw
                ]
            except Exception as e:
                logger.warning(f"联网搜索失败: {e}")

        elapsed_ms = int((time.time() - start) * 1000)
        
        # 3. 构建可读的检索报告
        report = self._build_search_report(query, local_results, web_results, elapsed_ms)

        return {
            "local": [r.to_dict() for r in local_results],
            "web": [r.to_dict() for r in web_results],
            "total_local": len(local_results),
            "total_web": len(web_results),
            "web_available": web_available,
            "web_triggered": len(web_results) > 0,
            "search_report": report,
            "time_ms": elapsed_ms,
        }

    def _search_local(self, query: str, k: int) -> List[SearchResult]:
        """本地FAISS向量检索"""
        results = []
        try:
            import faiss
            import numpy as np
            import requests
            import sqlite3

            idx_path = r"E:\audit\data\vector_index\faiss.index"
            id_map_path = r"E:\audit\data\vector_index\id_map.json"
            DB_PATH = r"E:\audit\audit_system.db"

            if not os.path.exists(idx_path):
                logger.warning("FAISS索引不存在")
                return results

            # 加载索引
            index = faiss.read_index(idx_path)
            ntotal = index.ntotal
            
            # 加载ID映射
            with open(id_map_path, 'r', encoding='utf-8') as f:
                id_map = json.load(f)
            ids = id_map.get("ids", [])
            
            # 批量从DB获取文本
            doc_texts = {}
            conn = sqlite3.connect(DB_PATH)
            
            reg_ids = [int(i.split("_")[1]) for i in ids if i.startswith("reg_")]
            case_ids = [int(i.split("_")[1]) for i in ids if i.startswith("case_")]
            
            if reg_ids:
                rows = conn.execute(
                    "SELECT id, title, content FROM regulations WHERE id IN ("
                    + ",".join("?" * len(reg_ids)) + ")",
                    reg_ids
                ).fetchall()
                for rid, title, content in rows:
                    # content不含title，避免重复
                    text = (content or "")[:1500]
                    doc_texts[f"reg_{rid}"] = text
            
            if case_ids:
                rows = conn.execute(
                    "SELECT id, violation_type, case_name, problem_desc FROM cases WHERE id IN ("
                    + ",".join("?" * len(case_ids)) + ")",
                    case_ids
                ).fetchall()
                for cid, vtype, name, desc in rows:
                    text = f"{vtype} {name}. {desc}"[:1500]
                    doc_texts[f"case_{cid}"] = text
            
            conn.close()

            # 生成query embedding
            resp = requests.post(
                f"{settings.OLLAMA_BASE_URL}/api/embeddings",
                json={"model": self._embedding_model, "prompt": query},
                timeout=60
            )
            if resp.status_code != 200:
                logger.error(f"Embedding失败: {resp.status_code}")
                return results

            q_emb = np.array([resp.json()["embedding"]], dtype=np.float32)
            faiss.normalize_L2(q_emb)

            # 检索（检索数量不超过索引总量）
            search_n = min(k * 3, ntotal)
            distances, indices = index.search(q_emb, search_n)
            
            seen = set()
            for i, idx in enumerate(indices[0]):
                if idx < 0 or idx >= len(ids):
                    continue
                doc_id = ids[idx]
                if doc_id in seen:
                    continue
                seen.add(doc_id)
                
                text = doc_texts.get(doc_id, "")
                if not text or len(text) < 30:
                    continue
                
                if doc_id.startswith("reg_"):
                    doc_type = "regulation"
                    title = self._extract_title(text)
                elif doc_id.startswith("case_"):
                    doc_type = "case"
                    title = self._extract_case_title(text)
                else:
                    doc_type = "knowledge"
                    title = text[:60]
                
                score = float(distances[0][i])
                
                results.append(SearchResult(
                    source="local",
                    title=title,
                    content=text[:1000],
                    score=score,
                    doc_type=doc_type,
                    metadata={"doc_id": doc_id, "raw_score": float(distances[0][i])}
                ))
                
                if len(results) >= k:
                    break

            # 按原始距离降序（IndexFlatIP用内积，距离越大越相似）
            results.sort(key=lambda x: x.score, reverse=True)
            logger.info(f"本地检索: {query[:30]} -> {len(results)}条, top_score={results[0].score if results else 0:.3f}")

        except Exception as e:
            logger.error(f"本地检索失败: {e}")

        return results

    def _extract_title(self, text: str) -> str:
        """从法规文本提取标题（前80字符作为伪标题）"""
        return text[:80]

    def _extract_case_title(self, text: str) -> str:
        """从案例文本提取标题（前违规类型+名称）"""
        # Format: "violation_type case_name. problem_desc"
        if " " in text:
            parts = text.split(" ", 1)
            if len(parts) > 1 and "." in parts[1]:
                name_part = parts[1].split(".", 1)[0].strip()
                return f"{parts[0]} {name_part}"[:80]
            return parts[0][:80]
        return text[:60]

    def _build_search_report(self, query: str, local: List[SearchResult],
                             web: List[SearchResult], elapsed_ms: int) -> str:
        """构建检索报告（供LLM理解检索过程）"""
        lines = []
        lines.append(f"检索「{query}」，耗时{elapsed_ms}ms")
        
        if local:
            lines.append(f"\n📚 内部知识库({len(local)}条):")
            for i, r in enumerate(local[:3], 1):
                lines.append(f"  {i}. [{r.doc_type}][{r.relevance_label()}] {r.title}")
                lines.append(f"     {r.content[:150]}...")
        
        if web:
            lines.append(f"\n🌐 联网搜索({len(web)}条):")
            for i, r in enumerate(web[:3], 1):
                lines.append(f"  {i}. {r.title}")
                lines.append(f"     {r.content[:150]}...")
        elif self.web_search and self.web_search.should_search_online(query):
            lines.append("\n🌐 联网搜索: 判定需搜索但未获取到结果")
        
        return "\n".join(lines)

    def build_rag_context(self, query: str, search_result: Dict[str, Any],
                          max_local_chars: int = 2000,
                          max_web_chars: int = 800) -> str:
        """
        构建RAG上下文字符串（注入到LLM提示词）

        权重分配：
        - 本地知识: 70% 权重，内容更详细
        - 联网信息: 30% 权重，内容更精炼
        """
        blocks = []
        local = search_result.get("local", [])
        web = search_result.get("web", [])

        if not local and not web:
            return ""

        blocks.append("\n## 检索到的参考信息\n")

        # 本地知识（详细）
        if local:
            blocks.append(f"### 📚 内部知识库 ({len(local)}条相关)\n")
            remaining = max_local_chars
            for item in local:
                # 兼容dict和SearchResult对象
                if isinstance(item, dict):
                    title = item.get('title', '')
                    content = item.get('content', '')
                    doc_type = item.get('doc_type', '')
                    score = item.get('score', 0)
                else:
                    title = item.title
                    content = item.content
                    doc_type = item.doc_type
                    score = item.score
                
                excerpt = content[:min(len(content), max(1, remaining // max(len(local), 1)))]
                blocks.append(f"**[{doc_type.upper()}] {title}**")
                blocks.append(excerpt)
                blocks.append("")
                remaining -= len(excerpt)
                if remaining <= 0:
                    break

        # 联网信息（精炼）
        if web:
            blocks.append(f"### 🌐 联网补充 ({len(web)}条)\n")
            blocks.append("⚠️ 以下来自互联网，请交叉验证:\n")
            remaining = max_web_chars
            for item in web:
                # 兼容dict和SearchResult对象
                if isinstance(item, dict):
                    title = item.get('title', '')
                    content = item.get('content', '')
                    url = item.get('url', '')
                else:
                    title = item.title
                    content = item.content
                    url = item.url
                
                excerpt = content[:min(len(content), max(1, remaining // max(len(web), 1)))]
                blocks.append(f"• **{title}**")
                blocks.append(excerpt[:200])
                if url:
                    blocks.append(f"  来源: {url}")
                blocks.append("")
                remaining -= len(excerpt)
                if remaining <= 0:
                    break

        return "\n".join(blocks)

    def build_rich_prompt(self, query: str, role: str = "审计专家",
                          context_extra: str = "", include_web: bool = True) -> Tuple[str, Dict]:
        """
        构建带检索上下文的增强提示词

        Returns:
            (prompt_str, search_metadata)
        """
        search_result = self.search(query, k=5, include_web=include_web)
        
        rag_context = self.build_rag_context(query, search_result)
        search_report = search_result.get("search_report", "")

        prompt_parts = []
        prompt_parts.append(f"你是一名{role}。请回答以下问题。\n")
        
        if rag_context:
            prompt_parts.append(rag_context)
        
        prompt_parts.append(f"\n## 用户问题\n{query}\n")
        
        if context_extra:
            prompt_parts.append(f"\n## 附加上下文\n{context_extra}\n")
        
        prompt_parts.append("\n## 回答要求\n")
        prompt_parts.append("1. 优先使用内部知识库作为依据\n")
        prompt_parts.append("2. 联网信息仅供参考，需注明来源\n")
        prompt_parts.append("3. 回答专业、准确、有据可查\n")

        prompt = "".join(prompt_parts)
        return prompt, search_result


# 全局单例
_hybrid_search: Optional[HybridSearchService] = None


def get_hybrid_search_service() -> HybridSearchService:
    global _hybrid_search
    if _hybrid_search is None:
        _hybrid_search = HybridSearchService()
    return _hybrid_search
