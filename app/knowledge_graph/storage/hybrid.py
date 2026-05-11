import threading
from typing import Dict, List, Any, Optional
from app.knowledge_graph.models import Entity, Relation
from app.knowledge_graph.storage.base import StorageBackend
from app.knowledge_graph.storage.json_file import JSONFileBackend
from app.knowledge_graph.storage.neo4j import Neo4jBackend


class HybridBackend(StorageBackend):
    backend_name = "hybrid"

    AUTO_SWITCH_THRESHOLD = 5000

    def __init__(self):
        self._light = JSONFileBackend()
        self._heavy: Optional[Neo4jBackend] = None
        self._active: StorageBackend = self._light
        self._lock = threading.Lock()

    def _ensure_heavy(self):
        if self._heavy is not None:
            return
        try:
            self._heavy = Neo4jBackend()
            data = self._light.export_all()
            if data["entities"]:
                self._heavy.import_all(data)
        except Exception:
            self._heavy = None

    def _maybe_switch(self):
        count = self._active.count()
        if count["entities"] >= self.AUTO_SWITCH_THRESHOLD:
            if self._active is self._light:
                self._ensure_heavy()
                if self._heavy:
                    self._active = self._heavy
        elif count["entities"] < int(self.AUTO_SWITCH_THRESHOLD * 0.8):
            if self._active is self._heavy:
                self._active = self._light

    def add_entity(self, entity: Entity) -> bool:
        with self._lock:
            result = self._active.add_entity(entity)
            self._maybe_switch()
            return result

    def add_entities_batch(self, entities: List[Entity]) -> int:
        with self._lock:
            result = self._active.add_entities_batch(entities)
            self._maybe_switch()
            return result

    def get_entity(self, entity_id: str) -> Optional[Entity]:
        return self._active.get_entity(entity_id)

    def find_entities(self, name: str = None, entity_type: str = None) -> List[Entity]:
        return self._active.find_entities(name=name, entity_type=entity_type)

    def delete_entity(self, entity_id: str) -> bool:
        return self._active.delete_entity(entity_id)

    def add_relation(self, relation: Relation) -> bool:
        with self._lock:
            result = self._active.add_relation(relation)
            return result

    def add_relations_batch(self, relations: List[Relation]) -> int:
        with self._lock:
            return self._active.add_relations_batch(relations)

    def get_relations(self, entity_id: str, direction: str = "both") -> List[Relation]:
        return self._active.get_relations(entity_id, direction=direction)

    def find_path(self, source_id: str, target_id: str, max_depth: int) -> List[List[str]]:
        return self._active.find_path(source_id, target_id, max_depth)

    def count(self) -> Dict[str, int]:
        return self._active.count()

    def clear(self):
        with self._lock:
            self._active.clear()

    def export_all(self) -> Dict[str, Any]:
        return self._active.export_all()

    def import_all(self, data: Dict[str, Any]):
        with self._lock:
            self._active.import_all(data)