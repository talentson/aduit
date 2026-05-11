"""Status reporting mixin for UnifiedKnowledgeBase."""

from typing import Any, Dict

from app.core.logger import logger


class UnifiedKnowledgeBaseStatusMixin:
    """Status reporting functionality for UnifiedKnowledgeBase.

    Requires the host class to provide:
    - self.db: asyncpg.Connection
    - self.vector_index: FAISSVectorIndex
    - self.component_status: Dict[str, ComponentStatus]
    - self.degraded_mode: bool
    - self.degraded_reason: str
    """

    async def get_status(self) -> Dict[str, Any]:
        return {
            "degraded_mode": self.degraded_mode,
            "degraded_reason": self.degraded_reason,
            "component_status": {
                name: {
                    "healthy": comp.healthy,
                    "last_check": comp.last_check.isoformat() if comp.last_check else None,
                    "error_count": comp.error_count,
                    "error_message": comp.error_message,
                }
                for name, comp in self.component_status.items()
            },
            "knowledge_count": await self._get_knowledge_count(),
            "vector_index_size": await self._get_vector_index_size(),
        }

    async def _get_knowledge_count(self) -> int:
        try:
            count = await self.db.fetchval("SELECT COUNT(*) FROM knowledge_items")
            return count or 0
        except Exception as e:
            logger.warning(f"获取知识数量失败: {e}")
            return 0

    async def _get_vector_index_size(self) -> int:
        try:
            if self.component_status["vector_index"].healthy and self.vector_index.index:
                return self.vector_index.index.ntotal
            return 0
        except Exception as e:
            logger.warning(f"获取向量索引大小失败: {e}")
            return 0
