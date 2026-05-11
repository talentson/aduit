"""Search functionality mixin for UnifiedKnowledgeBase."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from app.core.logger import logger
from app.services.hybrid_search import create_hybrid_searcher


class UnifiedKnowledgeBaseSearchMixin:
    """Search functionality for UnifiedKnowledgeBase.

    Requires the host class to provide:
    - self.db: asyncpg.Connection
    - self.vector_index: FAISSVectorIndex
    - self.cache: RedisCacheManager
    - self.component_status: Dict[str, ComponentStatus]
    - self.degraded_mode: bool
    """

    # ── Search ──

    async def search_knowledge(
        self,
        query: str,
        top_k: int = 10,
        min_similarity: float = 0.5,
        category: Optional[str] = None,
        sub_category: Optional[str] = None,
        tags: Optional[List[str]] = None,
        status: Optional[str] = None,
        source: Optional[str] = None,
        access_level: Optional[str] = None,
        sort_by: str = "relevance",
        use_semantic: bool = True,
    ) -> List[Dict[str, Any]]:
        logger.info(f"搜索知识: {query}")

        if self.degraded_mode:
            logger.warning("系统处于降级模式，搜索功能受限")
            return await self._degraded_search(query, top_k, category)

        if self.component_status["hybrid_search"].healthy and use_semantic:
            try:
                results = await self._hybrid_search(
                    query, top_k, min_similarity, category, sub_category,
                    tags, status, source, access_level,
                )
                return self._sort_results(results, sort_by)
            except Exception as e:
                logger.warning(f"混合搜索失败，回退到向量检索: {e}")
                self.component_status["hybrid_search"].error_count += 1
                self.component_status["hybrid_search"].error_message = str(e)

        if self.component_status["vector_index"].healthy and use_semantic:
            try:
                results = await self._vector_search(
                    query, top_k, min_similarity, category, sub_category,
                    tags, status, source, access_level,
                )
                return self._sort_results(results, sort_by)
            except Exception as e:
                logger.warning(f"向量检索失败，回退到全文搜索: {e}")
                self.component_status["vector_index"].error_count += 1
                self.component_status["vector_index"].error_message = str(e)

        results = await self._fulltext_search(
            query, top_k, category, sub_category, tags, status, source, access_level,
        )
        return self._sort_results(results, sort_by)

    async def _hybrid_search(
        self,
        query: str,
        top_k: int,
        min_similarity: float,
        category: Optional[str],
        sub_category: Optional[str],
        tags: Optional[List[str]],
        status: Optional[str],
        source: Optional[str],
        access_level: Optional[str],
    ) -> List[Dict[str, Any]]:
        candidate_limit = top_k * 3
        all_knowledge = await self.get_knowledge_list(
            category=category,
            sub_category=sub_category,
            tags=tags,
            status=status,
            source=source,
            access_level=access_level,
            limit=candidate_limit,
            offset=0,
        )

        if not all_knowledge:
            logger.warning("没有可搜索的知识数据")
            return []

        hybrid_searcher = create_hybrid_searcher(
            vector_weight=0.7,
            bm25_weight=0.3,
            enable_rerank=True,
        )
        hybrid_searcher.set_vector_searcher(self.vector_index)

        documents = [
            {
                "id": k.knowledge_id,
                "title": k.title,
                "content": k.content,
                "category": k.category,
                "sub_category": k.sub_category,
                "tags": k.tags,
                "status": k.status,
                "source": k.source,
                "metadata": k.metadata,
                "created_at": k.created_at.isoformat() if k.created_at else None,
                "updated_at": k.updated_at.isoformat() if k.updated_at else None,
            }
            for k in all_knowledge
        ]

        hybrid_results = await hybrid_searcher.search(
            query=query,
            documents=documents,
            top_k=top_k * 2,
            min_similarity=min_similarity,
        )

        results = []
        for r in hybrid_results:
            knowledge = next((k for k in all_knowledge if k.knowledge_id == r.get("id")), None)
            if knowledge:
                content = r.get("content", "")
                results.append({
                    "knowledge_id": r.get("id", r.get("knowledge_id")),
                    "title": r.get("title", ""),
                    "content": content[:200] + "..." if len(content) > 200 else content,
                    "category": r.get("category", ""),
                    "sub_category": r.get("sub_category", ""),
                    "tags": r.get("tags", []),
                    "status": r.get("status", ""),
                    "source": r.get("source", ""),
                    "version": knowledge.version,
                    "similarity": r.get("hybrid_score", r.get("vector_score", 0)),
                    "bm25_score": r.get("bm25_score", 0),
                    "vector_score": r.get("vector_score", 0),
                    "created_at": r.get("created_at", knowledge.created_at.isoformat() if knowledge.created_at else ""),
                    "updated_at": r.get("updated_at", knowledge.updated_at.isoformat() if knowledge.updated_at else ""),
                    "metadata": r.get("metadata", knowledge.metadata),
                })

        results = results[:top_k]
        logger.info(f"混合搜索完成，返回 {len(results)} 个结果")
        return results

    async def _vector_search(
        self,
        query: str,
        top_k: int,
        min_similarity: float,
        category: Optional[str],
        sub_category: Optional[str],
        tags: Optional[List[str]],
        status: Optional[str],
        source: Optional[str],
        access_level: Optional[str],
    ) -> List[Dict[str, Any]]:
        vector_results = await self.vector_index.search(query, top_k * 3, min_similarity)

        if not vector_results:
            return []

        knowledge_ids = [result["knowledge_id"] for result in vector_results]
        rows = await self.db.fetch(
            "SELECT * FROM knowledge_items WHERE knowledge_id = ANY($1)", knowledge_ids
        )

        knowledge_map = {row["knowledge_id"]: row for row in rows}

        results = []
        for result in vector_results:
            kid = result["knowledge_id"]
            row = knowledge_map.get(kid)
            if not row:
                continue

            if category and row["category"] != category:
                continue
            if sub_category and row.get("sub_category", "") != sub_category:
                continue
            if status and row.get("status", "active") != status:
                continue
            if source and row.get("source", "manual") != source:
                continue
            if access_level and row["access_level"] != access_level:
                continue
            if tags:
                row_tags = row["tags"] if isinstance(row["tags"], list) else []
                if not all(tag in row_tags for tag in tags):
                    continue

            content = row["content"]
            results.append({
                "knowledge_id": kid,
                "title": row["title"],
                "content": content[:200] + "..." if len(content) > 200 else content,
                "category": row["category"],
                "sub_category": row.get("sub_category", ""),
                "tags": row["tags"],
                "status": row.get("status", "active"),
                "source": row.get("source", "manual"),
                "version": row["version"],
                "similarity": result["similarity"],
                "created_at": row["created_at"].isoformat() if row["created_at"] else "",
                "updated_at": row.get("updated_at", "").isoformat() if row.get("updated_at") else "",
                "metadata": row.get("metadata", {}),
            })

            if len(results) >= top_k:
                break

        logger.info(f"向量搜索完成，返回 {len(results)} 个结果")
        return results

    async def _fulltext_search(
        self,
        query: str,
        top_k: int,
        category: Optional[str],
        sub_category: Optional[str],
        tags: Optional[List[str]],
        status: Optional[str],
        source: Optional[str],
        access_level: Optional[str],
    ) -> List[Dict[str, Any]]:
        safe_query = query.replace("%", "\\%").replace("_", "\\_")
        like_pattern = f"%{safe_query}%"

        sql_query = """
            SELECT * FROM knowledge_items
            WHERE (title ILIKE $1 OR content ILIKE $1)
        """
        params: list = [like_pattern]
        param_count = 1

        if category:
            param_count += 1
            sql_query += f" AND category = ${param_count}"
            params.append(category)

        if sub_category:
            param_count += 1
            sql_query += f" AND sub_category = ${param_count}"
            params.append(sub_category)

        if status:
            param_count += 1
            sql_query += f" AND status = ${param_count}"
            params.append(status)

        if source:
            param_count += 1
            sql_query += f" AND source = ${param_count}"
            params.append(source)

        if access_level:
            param_count += 1
            sql_query += f" AND access_level = ${param_count}"
            params.append(access_level)

        if tags:
            param_count += 1
            sql_query += f" AND tags && ${param_count}"
            params.append(tags)

        param_count += 1
        sql_query += f" ORDER BY created_at DESC LIMIT ${param_count}"
        params.append(top_k)

        rows = await self.db.fetch(sql_query, *params)

        results = []
        for row in rows:
            content = row["content"]
            results.append({
                "knowledge_id": row["knowledge_id"],
                "title": row["title"],
                "content": content[:200] + "..." if len(content) > 200 else content,
                "category": row["category"],
                "sub_category": row.get("sub_category", ""),
                "tags": row["tags"],
                "status": row.get("status", "active"),
                "source": row.get("source", "manual"),
                "version": row["version"],
                "similarity": 0.5,
                "created_at": row["created_at"].isoformat() if row["created_at"] else "",
                "updated_at": row.get("updated_at", "").isoformat() if row.get("updated_at") else "",
                "metadata": row.get("metadata", {}),
            })

        logger.info(f"全文搜索完成，返回 {len(results)} 个结果")
        return results

    def _sort_results(self, results: List[Dict[str, Any]], sort_by: str) -> List[Dict[str, Any]]:
        if sort_by == "relevance":
            return sorted(results, key=lambda x: x.get("similarity", 0), reverse=True)
        elif sort_by == "created_at":
            return sorted(results, key=lambda x: x.get("created_at", ""), reverse=True)
        elif sort_by == "updated_at":
            return sorted(results, key=lambda x: x.get("updated_at", ""), reverse=True)
        else:
            return sorted(results, key=lambda x: x.get("similarity", 0), reverse=True)

    async def _degraded_search(self, query: str, top_k: int, category: Optional[str]) -> List[Dict[str, Any]]:
        logger.warning("使用降级搜索模式")
        return await self._fulltext_search(query, top_k, category, None, None, None, None, None)
