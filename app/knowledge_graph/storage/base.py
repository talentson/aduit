from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional
from app.knowledge_graph.models import Entity, Relation


class StorageBackend(ABC):
    @property
    @abstractmethod
    def backend_name(self) -> str: ...

    @abstractmethod
    def add_entity(self, entity: Entity) -> bool: ...

    @abstractmethod
    def add_entities_batch(self, entities: List[Entity]) -> int: ...

    @abstractmethod
    def get_entity(self, entity_id: str) -> Optional[Entity]: ...

    @abstractmethod
    def find_entities(self, name: str = None, entity_type: str = None) -> List[Entity]: ...

    @abstractmethod
    def delete_entity(self, entity_id: str) -> bool: ...

    @abstractmethod
    def add_relation(self, relation: Relation) -> bool: ...

    @abstractmethod
    def add_relations_batch(self, relations: List[Relation]) -> int: ...

    @abstractmethod
    def get_relations(self, entity_id: str, direction: str = "both") -> List[Relation]: ...

    @abstractmethod
    def find_path(self, source_id: str, target_id: str, max_depth: int) -> List[List[str]]: ...

    @abstractmethod
    def count(self) -> Dict[str, int]: ...

    @abstractmethod
    def clear(self): ...

    @abstractmethod
    def export_all(self) -> Dict[str, Any]: ...

    @abstractmethod
    def import_all(self, data: Dict[str, Any]): ...