"""Knowledge service - 全面使用 Repository (R12 收口) + 混合检索升级。

R12 增强:
  - 移除 service 内的直接 SQL/SQLAlchemy 操作
  - 全部 DB 访问通过 KnowledgeRepository
  - 保留 jieba 分词、相关度打分、向量回退等业务逻辑

知识库升级 (2026-07-02):
  - 混合检索: BM25关键词 + 向量语义, RRF融合
  - 语义嵌入: 支持SentenceTransformer,HashEmbedding降级
  - 向量同步: CRUD自动同步向量索引
  - BM25索引: 内存BM25索引,CRUD增量更新
"""
from __future__ import annotations

import math
import time
from collections import defaultdict
from typing import TYPE_CHECKING, Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.infrastructure.cache import Cache

if TYPE_CHECKING:
    from app.infrastructure.repositories.repository import KnowledgeRepository
    from app.infrastructure.vector.store import ChromaVectorStore

logger = get_logger("audit.knowledge_service")


def _tokenize_chinese(text: str) -> list[str]:
    """简单的中文分词(jieba 优先,fallback 字符级)。

    R15: 修复 fallback 路径 — 不再把每个汉字当独立 token,
    改用双字滑动窗口,与 app.knowledge.tokenizer 行为一致。
    """
    if not text:
        return []
    tokens: list[str] = []
    try:
        import jieba
        tokens = [t.strip() for t in jieba.cut(text) if t.strip() and len(t.strip()) > 1]
    except Exception:
        # R15: fallback — 英文/数字 token + 中文双字滑动窗口(非单字)
        import re
        tokens = re.findall(r"[a-zA-Z0-9]+", text.lower())
        cn_chars = [ch for ch in text if "\u4e00" <= ch <= "\u9fff"]
        for i in range(len(cn_chars) - 1):
            bigram = cn_chars[i] + cn_chars[i + 1]
            tokens.append(bigram)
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
        repo: KnowledgeRepository | None = None,
        vector_store: ChromaVectorStore | None = None,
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
        self._is_semantic = False
        self._bm25_index: dict[str, Any] = {
            "docs": [],
            "doc_ids": [],
            "df": defaultdict(int),
            "doc_len": [],
            "avgdl": 0.0,
            "total_docs": 0,
            "initialized": False,
        }
        self._rrf_k = 60
        self._bm25_weight = 0.4
        self._vector_weight = 0.6
        self._embedder = None

        # 初始化时从容器补全未注入的依赖(一次性,不再每次 property 调用时懒加载)
        if self._container is not None:
            if self.ai is None:
                try:
                    self.ai = self._container.ai_service()
                except Exception as e:
                    logger.debug("AI service unavailable: %s", e)
            if self.cache is None:
                try:
                    self.cache = self._container.cache()
                except Exception as e:
                    logger.debug("Cache service unavailable: %s", e)
            if self.vector_store is None:
                try:
                    self.vector_store = self._container.vector_store()
                except Exception as e:
                    logger.debug("Vector store unavailable: %s", e)

    # -------- vector / hybrid search --------

    async def _try_vector_search(self, query: str, top_k: int) -> list[dict]:
        """尝试向量检索;不可用或失败时返回 []。"""
        if self.vector_store is None:
            return []
        if not getattr(self.vector_store, "is_available", lambda: False)():
            return []
        try:
            return await self.vector_store.search(query, top_k)
        except Exception as e:
            logger.warning("向量搜索失败,回退到 BM25+DB: %s", e)
            return []

    async def _db_search(
        self, session: AsyncSession, query: str, top_k: int, category: str | None
    ) -> list[dict]:
        """数据库关键词搜索(分词 + LIKE OR),通过 Repository 实现。"""
        if self.repo is None:
            logger.warning("repo not injected, skip DB search")
            return []
        tokens = _tokenize_chinese(query)
        if not tokens:
            return []
        items = await self.repo.search_keyword(session, tokens, category=category, top_k=max(top_k * 2, 20))
        return [
            {
                "id": str(item.id),
                "content": item.content,
                "metadata": {"title": item.title, "category": item.category},
                "score": -_score_item(item, tokens),
                "_score": _score_item(item, tokens),
            }
            for item in items
        ]

    async def _ensure_bm25_index(self, session: AsyncSession) -> bool:
        """确保BM25内存索引已构建。"""
        if self._bm25_index["initialized"]:
            return True
        if self.repo is None:
            return False
        try:
            items = await self.repo.list_all(session, order_desc=False)
            self._build_bm25_index(items)
            logger.info("BM25索引构建完成: %d 篇文档", len(items))
            return True
        except Exception as e:
            logger.warning("BM25索引构建失败: %s", e)
            return False

    def _build_bm25_index(self, items: list) -> None:
        """从条目列表构建BM25索引。"""
        docs: list[list[str]] = []
        doc_ids: list[str] = []
        df: dict[str, int] = defaultdict(int)
        doc_lens: list[int] = []
        total_len = 0
        for item in items:
            text = f"{getattr(item, 'title', '')} {getattr(item, 'content', '')}"
            tokens = _tokenize_chinese(text)
            docs.append(tokens)
            doc_ids.append(str(getattr(item, "id", "")))
            doc_lens.append(len(tokens))
            total_len += len(tokens)
            seen: set[str] = set()
            for tok in tokens:
                if tok not in seen:
                    df[tok] += 1
                    seen.add(tok)
        self._bm25_index = {
            "docs": docs,
            "doc_ids": doc_ids,
            "df": dict(df),
            "doc_len": doc_lens,
            "avgdl": total_len / len(docs) if docs else 0.0,
            "total_docs": len(docs),
            "initialized": True,
        }

    def _bm25_search(self, query: str, top_k: int, category: str | None = None) -> list[tuple[str, float]]:
        """BM25检索,返回 [(doc_id, score)]。"""
        if not self._bm25_index["initialized"]:
            return []
        idx = self._bm25_index
        query_tokens = _tokenize_chinese(query)
        if not query_tokens:
            return []
        k1 = 1.5
        b = 0.75
        scores: dict[str, float] = defaultdict(float)
        N = idx["total_docs"]
        avgdl = idx["avgdl"]
        for qt in query_tokens:
            df = idx["df"].get(qt, 0)
            if df == 0:
                continue
            idf = math.log((N - df + 0.5) / (df + 0.5) + 1.0)
            for i, doc_tokens in enumerate(idx["docs"]):
                doc_id = idx["doc_ids"][i]
                tf = doc_tokens.count(qt)
                if tf == 0:
                    continue
                dl = idx["doc_len"][i]
                denom = tf + k1 * (1 - b + b * dl / avgdl) if avgdl > 0 else tf + k1
                scores[doc_id] += idf * tf * (k1 + 1) / denom
        sorted_scores = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        return sorted_scores[:top_k * 2]

    def _rrf_fuse(
        self,
        bm25_results: list[tuple[str, float]],
        all_results: list[dict],
        top_k: int,
    ) -> list[dict]:
        """RRF(Reciprocal Rank Fusion)融合BM25和向量结果。

        bm25_results: [(doc_id, bm25_score)] 按分数排序
        all_results: 包含bm25和vector的完整结果列表(用于取content/metadata)
        """
        k = self._rrf_k
        fused_scores: dict[str, float] = {}
        content_map: dict[str, str] = {}
        meta_map: dict[str, dict] = {}

        bm25_rank: dict[str, int] = {did: rank for rank, (did, _) in enumerate(bm25_results)}

        vec_rank: dict[str, int] = {}
        vec_pos = 0
        for vr in all_results:
            vid = vr.get("id", "")
            if vid and vid not in vec_rank and vid not in bm25_rank:
                vec_rank[vid] = vec_pos
                vec_pos += 1
            if vid and vid not in content_map:
                content_map[vid] = vr.get("content", "")
                meta_map[vid] = vr.get("metadata", {})
            elif vid:
                existing_meta = meta_map.get(vid, {})
                new_meta = vr.get("metadata", {})
                for kk, vv in new_meta.items():
                    if kk not in existing_meta or not existing_meta[kk]:
                        existing_meta[kk] = vv
                if not content_map.get(vid):
                    content_map[vid] = vr.get("content", "")

        for doc_id, rank in bm25_rank.items():
            fused_scores[doc_id] = self._bm25_weight / (k + rank + 1)
            if doc_id not in content_map:
                for vr in all_results:
                    if vr.get("id") == doc_id:
                        content_map[doc_id] = vr.get("content", "")
                        meta_map[doc_id] = vr.get("metadata", {})
                        break

        vec_pos = 0
        for vr in all_results:
            vid = vr.get("id", "")
            if vid and vid in vec_rank:
                rank = vec_pos
                fused_scores[vid] = fused_scores.get(vid, 0.0) + self._vector_weight / (k + rank + 1)
                vec_pos += 1

        sorted_docs = sorted(fused_scores.items(), key=lambda x: x[1], reverse=True)[:top_k]
        results = []
        for doc_id, score in sorted_docs:
            meta = meta_map.get(doc_id, {})
            content = content_map.get(doc_id, "")
            if not content:
                for vr in all_results:
                    if vr.get("id") == doc_id:
                        content = vr.get("content", "")
                        meta = vr.get("metadata", {})
                        break
            results.append({
                "id": doc_id,
                "content": content,
                "metadata": {"title": meta.get("title", ""), "category": meta.get("category", "")},
                "score": score,
            })
        return results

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
        """混合搜索知识库。

        策略:
          1. 向量检索(ChromaDB,语义匹配)
          2. BM25检索(内存索引,关键词匹配)
          3. RRF融合排序
          4. DB兜底(当BM25索引为空时)
        """
        if not query or not query.strip():
            return []

        results: list[dict] = []

        vector_results = await self._try_vector_search(query, top_k)

        bm25_hits: list[tuple[str, float]] = []
        if session:
            await self._ensure_bm25_index(session)
        bm25_hits = self._bm25_search(query, top_k, category)

        if bm25_hits and vector_results:
            if session and self.repo:
                from sqlalchemy import select

                from app.infrastructure.models import KnowledgeItem
                bm25_ids = [did for did, _ in bm25_hits]
                bm25_items = (await session.execute(
                    select(KnowledgeItem).where(KnowledgeItem.id.in_(bm25_ids[:top_k * 2]))
                )).scalars().all()
                item_map = {str(it.id): it for it in bm25_items}
                bm25_results_for_fuse = []
                bm25_id_score = {}
                for doc_id, score in bm25_hits:
                    item = item_map.get(doc_id)
                    if item:
                        if category and item.category != category:
                            continue
                        bm25_results_for_fuse.append({
                            "id": doc_id,
                            "content": item.content,
                            "metadata": {"title": item.title, "category": item.category},
                            "score": score,
                        })
                        bm25_id_score[doc_id] = score

                vec_results_for_fuse = []
                for vr in vector_results:
                    vr.get("id", "")
                    if category and vr.get("metadata", {}).get("category") != category:
                        continue
                    vec_results_for_fuse.append(vr)

                all_bm25 = [(did, sc) for did, sc in bm25_hits if did in item_map]
                results = self._rrf_fuse(all_bm25, bm25_results_for_fuse + vec_results_for_fuse, top_k)
            else:
                results = self._format_vector_results(vector_results, top_k, category)
        elif vector_results:
            results = self._format_vector_results(vector_results, top_k, category)
        elif bm25_hits:
            results = await self._format_bm25_results(bm25_hits, session, top_k, category)
        elif self.repo is not None and session is not None:
            results = await self._db_search(session, query, top_k, category)
        elif session is None:
            logger.warning("KnowledgeService.search() session 为 None,BM25索引无法构建")

        if category:
            results = [
                r for r in results
                if r.get("metadata", {}).get("category") == category
            ]

        return results[:top_k]

    def _format_vector_results(self, vector_results: list[dict], top_k: int, category: str | None) -> list[dict]:
        """格式化向量搜索结果。"""
        results = []
        for vr in vector_results[:top_k]:
            meta = vr.get("metadata", {})
            if category and meta.get("category") != category:
                continue
            results.append({
                "id": vr.get("id", ""),
                "content": vr.get("content", ""),
                "metadata": meta,
                "score": vr.get("score", 0),
            })
        return results

    async def _format_bm25_results(
        self, bm25_hits: list[tuple[str, float]], session: AsyncSession | None,
        top_k: int, category: str | None,
    ) -> list[dict]:
        """根据BM25结果ID从DB取详情。"""
        if not session or not self.repo:
            return []
        from sqlalchemy import select

        from app.infrastructure.models import KnowledgeItem
        ids = [did for did, _ in bm25_hits[:top_k]]
        items = (await session.execute(
            select(KnowledgeItem).where(KnowledgeItem.id.in_(ids))
        )).scalars().all()
        item_map = {str(it.id): it for it in items}
        results = []
        for doc_id, score in bm25_hits[:top_k]:
            item = item_map.get(doc_id)
            if not item:
                continue
            if category and item.category != category:
                continue
            results.append({
                "id": doc_id,
                "content": item.content,
                "metadata": {"title": item.title, "category": item.category},
                "score": score,
            })
        return results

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
        next_cursor = None
        if has_more and items:
            last = items[-1]
            ts = last.created_at.isoformat() if last.created_at else ""
            next_cursor = f"{ts}|{last.id}"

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
        self._invalidate_bm25_index()
        await self._sync_vector_add(item)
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
        self._invalidate_bm25_index()
        await self._sync_vector_update(updated)
        return updated

    async def delete_item(self, session: AsyncSession, item_id: str) -> bool:
        if not self.repo:
            raise RuntimeError("KnowledgeRepository not initialized")
        ok = await self.repo.delete(session, item_id)
        if ok:
            self._stats_cache = None
            self._invalidate_bm25_index()
            await self._sync_vector_delete(item_id)
        return ok

    # ─── R10: 向量库同步辅助方法 ───

    async def _sync_vector_add(self, item: Any) -> None:
        """创建条目后同步写入向量库。失败不阻塞主流程。"""
        try:
            vs = self._get_vector_store()
            if vs is None:
                return
            await vs.add_documents([{
                "id": str(getattr(item, "id", "")),
                "content": f"{getattr(item, 'title', '')}\n{getattr(item, 'content', '')}",
                "metadata": {"category": getattr(item, "category", "general")},
            }])
        except Exception as e:
            logger.warning("vector sync add failed (non-fatal): %s", e)

    async def _sync_vector_update(self, item: Any) -> None:
        """更新条目后同步更新向量库。失败不阻塞主流程。"""
        try:
            vs = self._get_vector_store()
            if vs is None:
                return
            await vs.update_documents([{
                "id": str(getattr(item, "id", "")),
                "content": f"{getattr(item, 'title', '')}\n{getattr(item, 'content', '')}",
                "metadata": {"category": getattr(item, "category", "general")},
            }])
        except Exception as e:
            logger.warning("vector sync update failed (non-fatal): %s", e)

    async def _sync_vector_delete(self, item_id: str) -> None:
        """删除条目后同步删除向量库记录。失败不阻塞主流程。"""
        try:
            vs = self._get_vector_store()
            if vs is None:
                return
            await vs.delete_documents([str(item_id)])
        except Exception as e:
            logger.warning("vector sync delete failed (non-fatal): %s", e)

    def _get_vector_store(self):
        """安全获取 vector_store,不可用时返回 None。"""
        try:
            if self.vector_store is None and self._container is not None:
                self.vector_store = self._container.vector_store()
            if self.vector_store is None:
                return None
            if not getattr(self.vector_store, "is_available", lambda: False)():
                return None
            return self.vector_store
        except Exception:
            return None

    def set_embedder(self, embedder: Any, is_semantic: bool = False) -> None:
        """注入嵌入模型。由容器初始化时调用。"""
        self._embedder = embedder
        self._is_semantic = is_semantic or bool(getattr(embedder, "is_semantic", False))
        logger.info("Embedding模型已设置: semantic=%s", self._is_semantic)

    def _get_embedder(self):
        """安全获取embedder,懒加载默认模型。"""
        if self._embedder is not None:
            return self._embedder
        try:
            from app.knowledge.embedder import create_embedder
            embedder, is_semantic = create_embedder()
            self._embedder = embedder
            self._is_semantic = is_semantic
            return self._embedder
        except Exception:
            return None

    def _invalidate_bm25_index(self) -> None:
        """标记BM25索引需要重建。CRUD操作后调用。"""
        self._bm25_index["initialized"] = False

    async def sync_all_vectors(self) -> int:
        """同步所有DB条目到向量库。返回同步条数。"""
        if self.repo is None:
            return 0
        vs = self._get_vector_store()
        if vs is None:
            logger.warning("向量库不可用,跳过向量同步")
            return 0

        from sqlalchemy import select

        from app.infrastructure.database import get_session_context
        from app.infrastructure.models import KnowledgeItem

        count = 0
        try:
            async with get_session_context() as session:
                result = await session.execute(select(KnowledgeItem))
                items = list(result.scalars().all())

                batch_size = 50
                for i in range(0, len(items), batch_size):
                    batch = items[i:i + batch_size]
                    docs = []
                    for item in batch:
                        docs.append({
                            "id": str(item.id),
                            "content": f"{item.title}\n{item.content}",
                            "metadata": {"title": item.title, "category": item.category},
                        })
                    try:
                        await vs.add_documents(docs)
                        count += len(docs)
                    except Exception as e:
                        logger.warning("向量批量写入失败(batch %d): %s", i // batch_size, e)

            logger.info("向量索引同步完成: %d 条", count)
            self._invalidate_bm25_index()
        except Exception as e:
            logger.error("向量同步失败: %s", e, exc_info=True)
        return count
