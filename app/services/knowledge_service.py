"""Knowledge service - 全面使用 Repository (R12 收口)。

R12 增强:
  - 移除 service 内的直接 SQL/SQLAlchemy 操作
  - 全部 DB 访问通过 KnowledgeRepository
  - 保留 jieba 分词、相关度打分、向量回退等业务逻辑

重构要点:
  - 移除懒加载 property(_ai_lazy, _cache_lazy, _vector_store_lazy),改为统一通过容器注入
  - search 方法要求 session 参数必传
  - 简化向量搜索 fallback 逻辑
"""
from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.infrastructure.cache import Cache

if TYPE_CHECKING:
    from app.infrastructure.repositories.repository import KnowledgeRepository
    from app.infrastructure.vector.store import ChromaVectorStore

logger = get_logger("audit.knowledge_service")


def _tokenize_chinese(text: str) -> list[str]:
    """简单的中文分词(jieba 优先,fallback 字符级)。"""
    if not text:
        return []
    tokens: list[str] = []
    try:
        import jieba
        tokens = [t.strip() for t in jieba.cut(text) if t.strip() and len(t.strip()) > 1]
    except Exception:
        # fallback: 字符级 + 英文/数字 token
        import re
        tokens = re.findall(r"[a-zA-Z0-9]+", text.lower())
        for ch in text:
            if "\u4e00" <= ch <= "\u9fff":
                tokens.append(ch)
    return tokens


def _score_item(item, tokens: list[str]) -> int:
    """根据 tokens 在 title/content 出现次数计算相关度。"""
    score = 0
    title_lower = (item.title or "").lower()
    content_lower = (item.content or "").lower()
    for tok in tokens:
        t = tok.lower()
        if t in title_lower:
            score += 2
        if t in content_lower:
            score += 1
    return score


class KnowledgeService:
    """Service for knowledge base operations.

    所有 DB 操作委托给 KnowledgeRepository,service 只保留业务编排。

    重构要点:
      - 移除懒加载 property,改为统一通过容器注入
      - search 方法要求 session 参数必传
      - 简化向量搜索 fallback 逻辑
    """

    def __init__(
        self,
        repo: "KnowledgeRepository | None" = None,
        vector_store: "ChromaVectorStore | None" = None,
        ai=None,
        cache: Cache | None = None,
        container=None,
    ):
        self.repo = repo
        self.vector_store = vector_store
        self.ai = ai
        self.cache = cache
        self._container = container  # 仅用于从容器补全未注入的依赖(初始化时)
        self._stats_cache: dict | None = None
        self._stats_cache_time: float = 0.0

        # 初始化时从容器补全未注入的依赖(一次性,不再每次 property 调用时懒加载)
        if self._container is not None:
            if self.ai is None:
                try:
                    self.ai = self._container.ai_service()
                except Exception:
                    pass
            if self.cache is None:
                try:
                    self.cache = self._container.cache()
                except Exception:
                    pass
            if self.vector_store is None:
                try:
                    self.vector_store = self._container.vector_store()
                except Exception:
                    pass

    # -------- vector / hybrid search --------

    async def _try_vector_search(self, query: str, top_k: int) -> list[dict]:
        """尝试向量检索;不可用或失败时返回 []。

        简化逻辑:仅检查 is_available,不再尝试 lazy init。
        """
        if self.vector_store is None:
            return []
        if not getattr(self.vector_store, "is_available", lambda: False)():
            return []
        try:
            return await self.vector_store.search(query, top_k)
        except Exception as e:
            logger.warning("向量搜索失败,回退到 DB: %s", e)
            return []

    async def _db_search(
        self, session: AsyncSession, query: str, top_k: int, category: str | None
    ) -> list[dict]:
        """数据库关键词搜索(分词 + LIKE OR),通过 Repository 实现。"""
        if self.repo is None:
            logger.warning("repo 未注入,跳过 DB 搜索")
            return []
        tokens = _tokenize_chinese(query)
        if not tokens:
            return []
        items = await self.repo.search_keyword(session, tokens, category=category, top_k=top_k)
        scored = [
            {
                "id": str(item.id),
                "content": item.content,
                "metadata": {"title": item.title, "category": item.category},
                "score": -_score_item(item, tokens),
                "_score": _score_item(item, tokens),
            }
            for item in items
        ]
        scored.sort(key=lambda x: x["_score"], reverse=True)
        return scored

    async def search(
        self,
        query: str,
        top_k: int = 10,
        category: str | None = None,
        mode: str = "hybrid",
        threshold: float = 0.3,
        highlight: bool = False,
        session: AsyncSession | None = None,
    ) -> list[dict]:
        """搜索知识库。

        优先级:
          1. 向量检索(如果 vector_store 可用)
          2. 数据库关键词搜索(jieba 分词 + LIKE,需要 session)

        重构要点:
          - session 参数推荐必传,若为 None 则发出警告并尝试从容器获取(向后兼容)
          - 简化 fallback 逻辑:向量搜索失败直接走 DB
        """
        if not query or not query.strip():
            return []

        # 1) 向量搜索
        results = await self._try_vector_search(query, top_k)

        # 2) DB fallback
        if not results and self.repo is not None:
            if session is not None:
                results = await self._db_search(session, query, top_k, category)
            else:
                # 向后兼容:session 为 None 时发出警告并尝试从容器获取
                logger.warning(
                    "KnowledgeService.search() 的 session 参数推荐必传。"
                    "当前 session=None,将从容器自动获取(此行为将在未来版本中移除)。"
                )
                try:
                    from app.core.container import get_container
                    container = get_container()
                    async with container.database().session() as auto_session:
                        results = await self._db_search(auto_session, query, top_k, category)
                except Exception as e:
                    logger.warning("DB fallback 失败: %s", e)
                    results = []

        # 分类过滤
        if category:
            results = [r for r in results if r.get("metadata", {}).get("category") == category]

        return results[:top_k]

    async def search_with_context(
        self,
        question: str,
        context_limit: int = 5,
        category: str | None = None,
        mode: str = "hybrid",
        highlight: bool = False,
        session: AsyncSession | None = None,
    ) -> dict[str, Any]:
        context_results = await self.search(
            query=question, top_k=context_limit, category=category, mode=mode, highlight=highlight,
            session=session,
        )
        context_text = "\n\n".join([
            f"[文档{i+1}] {r.get('content', '')[:500]}"
            for i, r in enumerate(context_results)
        ])

        answer = ""
        if self.ai and getattr(self.ai, "llm", None) and context_text:
            try:
                answer = await self.ai.chat([{
                    "role": "user",
                    "content": f"根据以下参考资料回答问题。如果资料不足请说明。\n\n资料：\n{context_text}\n\n问题：{question}",
                }], temperature=0.2)
            except Exception as e:
                logger.warning("RAG 回答生成失败: %s", e)
                answer = "（AI 生成失败，请参考检索结果）"
        else:
            answer = "RAG功能需要配置 LLM 才能生成 AI 回答。"

        return {
            "answer": answer,
            "context": context_results,
            "context_text": context_text,
            "sources": [r.get("id", "") for r in context_results],
        }

    # -------- stats / export / cursor --------

    async def get_stats(self, session: AsyncSession) -> dict:
        now = time.time()
        if self._stats_cache and (now - self._stats_cache_time) < 300:
            return self._stats_cache

        if self.repo is None:
            return {"total_items": 0, "categories": [], "vector_status": "unavailable"}

        total = await self.repo.count(session)
        cat_counts = await self.repo.get_category_counts(session)
        categories = [{"name": k, "count": v} for k, v in cat_counts.items()]

        stats = {
            "total_items": total,
            "categories": categories,
            "vector_status": "healthy" if (self.vector_store and getattr(self.vector_store, '_initialized', False)) else "unavailable",
        }
        self._stats_cache = stats
        self._stats_cache_time = now
        return stats

    async def export_items(self, session: AsyncSession, category: str | None = None, format: str = "json") -> list[dict]:
        """Export knowledge items from database (通过 Repository)。"""
        if self.repo is None:
            return []
        items = await self.repo.list_all(session, category=category, order_desc=True)
        return [
            {
                "id": str(item.id),
                "title": item.title,
                "content": item.content,
                "category": item.category,
                "created_at": item.created_at.isoformat() if item.created_at else None,
            }
            for item in items
        ]

    async def list_items_cursor(
        self, session: AsyncSession, limit: int = 20, cursor: str | None = None, category: str | None = None
    ) -> dict:
        """Cursor-based pagination (通过 Repository)。"""
        if self.repo is None:
            return {"items": [], "next_cursor": None, "has_more": False, "total": 0}

        items, total = await self.repo.cursor_paginate(session, limit=limit, cursor=cursor, category=category)
        has_more = len(items) > limit
        if has_more:
            items = items[:limit]
        next_cursor = str(items[-1].id) if items else None

        return {
            "items": [
                {
                    "id": str(item.id),
                    "title": item.title,
                    "content": (item.content[:200] + "...") if (item.content and len(item.content) > 200) else item.content,
                    "category": item.category,
                    "created_at": item.created_at.isoformat() if item.created_at else None,
                }
                for item in items
            ],
            "next_cursor": next_cursor,
            "has_more": has_more,
            "total": total,
        }

    # -------- CRUD (已通过 repo) --------

    async def create_item(self, session: AsyncSession, title: str, content: str, category: str = "general") -> Any:
        if not self.repo:
            raise RuntimeError("KnowledgeRepository not initialized")
        item = await self.repo.create(session, title, content, category)
        self._stats_cache = None
        return item

    async def get_item(self, session: AsyncSession, item_id: str) -> Any:
        if not self.repo:
            raise RuntimeError("KnowledgeRepository not initialized")
        return await self.repo.get_by_id(session, item_id)

    async def list_items(self, session: AsyncSession, category: str | None = None, limit: int = 20, offset: int = 0) -> tuple[list, int]:
        if not self.repo:
            raise RuntimeError("KnowledgeRepository not initialized")
        return await self.repo.list_by_category(session, category, limit, offset)

    async def update_item(
        self, session: AsyncSession, item: Any, title: str | None = None, content: str | None = None, category: str | None = None
    ) -> Any:
        if not self.repo:
            raise RuntimeError("KnowledgeRepository not initialized")
        updated = await self.repo.update(session, item, title, content, category)
        self._stats_cache = None
        return updated

    async def delete_item(self, session: AsyncSession, item_id: str) -> bool:
        if not self.repo:
            raise RuntimeError("KnowledgeRepository not initialized")
        ok = await self.repo.delete(session, item_id)
        if ok:
            self._stats_cache = None
        return ok
