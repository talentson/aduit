from typing import Any, Dict, List, Optional

from app.core.logger import logger
from app.services.knowledge_base import KnowledgeEngine


class KnowledgeService:
    def __init__(self):
        self._engine = KnowledgeEngine.instance()
        self._initialized = False

    async def initialize(self) -> None:
        self._initialized = True
        logger.info("KnowledgeService initialized")

    async def get_by_id(self, entity_id: str) -> Optional[Dict[str, Any]]:
        return self._engine.get_entry(entity_id)

    async def list_entities(
        self, skip: int = 0, limit: int = 100, **filters
    ) -> List[Dict[str, Any]]:
        return self._engine.list_entries(skip=skip, limit=limit, **filters)

    async def create_entity(self, data: Dict[str, Any]) -> Dict[str, Any]:
        entry_id = self._engine.add_entry(data)
        if not entry_id:
            raise ValueError("创建知识条目失败")
        entry = self._engine.get_entry(entry_id)
        return entry or {}

    async def update_entity(
        self, entity_id: str, data: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        success = self._engine.update_entry(entity_id, data)
        if not success:
            return None
        return self._engine.get_entry(entity_id)

    async def delete_entity(self, entity_id: str) -> bool:
        return self._engine.delete_entry(entity_id)

    async def search_knowledge(
        self, query: str, limit: int = 10
    ) -> List[Dict[str, Any]]:
        return self._engine.search(query=query, top_k=limit)

    async def get_versions(self, entity_id: str) -> List[Dict[str, Any]]:
        return self._engine.get_versions(entity_id)

    async def rollback(self, entity_id: str, version: int) -> bool:
        return self._engine.rollback_version(entity_id, version)

    async def get_related(self, entity_id: str) -> List[Dict[str, Any]]:
        return self._engine.get_related_knowledge(entity_id)

    async def get_stats(self) -> Dict[str, Any]:
        return self._engine.get_statistics()


knowledge_service = KnowledgeService()
