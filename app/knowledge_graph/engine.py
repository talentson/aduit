import threading
from typing import List, Dict, Any, Optional
from app.knowledge_graph.models import Entity, Relation, KnowledgeGraph
from app.knowledge_graph.storage.memory import InMemoryBackend
from app.knowledge_graph.storage.base import StorageBackend
from app.knowledge_graph.extraction.regex_extractor import RegexExtractor
from app.knowledge_graph.extraction.base import ExtractionStrategy
from app.knowledge_graph.query.path import PathFinder
from app.knowledge_graph.query.recommend import Recommender


class KnowledgeGraphEngine:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self.graph = KnowledgeGraph()
        self._storage: StorageBackend = InMemoryBackend()
        self._extractor: Optional[ExtractionStrategy] = None
        self._lock = threading.Lock()

    def set_storage(self, backend: StorageBackend):
        self._storage = backend

    def set_extractor(self, extractor: ExtractionStrategy):
        self._extractor = extractor

    @property
    def storage(self) -> StorageBackend:
        return self._storage

    @property
    def extractor(self) -> ExtractionStrategy:
        if self._extractor is None:
            self._extractor = RegexExtractor()
        return self._extractor

    def build_from_texts(self, texts: List[str]) -> Dict[str, Any]:
        all_entities = []
        all_relations = []
        for text in texts:
            entities = self.extractor.extract_entities(text)
            relations = self.extractor.extract_relations(text, entities)
            all_entities.extend(entities)
            all_relations.extend(relations)
        added_entities = self._storage.add_entities_batch(all_entities)
        added_relations = self._storage.add_relations_batch(all_relations)
        return {"entities_added": added_entities, "relations_added": added_relations}

    def add_entity(self, entity: Entity) -> bool:
        return self._storage.add_entity(entity)

    def get_entity(self, entity_id: str) -> Optional[Entity]:
        return self._storage.get_entity(entity_id)

    def find_entities(self, name: str = None, entity_type: str = None) -> List[Entity]:
        return self._storage.find_entities(name=name, entity_type=entity_type)

    def delete_entity(self, entity_id: str) -> bool:
        return self._storage.delete_entity(entity_id)

    def add_relation(self, relation: Relation) -> bool:
        return self._storage.add_relation(relation)

    def get_relations(self, entity_id: str, direction: str = "both") -> List[Relation]:
        return self._storage.get_relations(entity_id, direction=direction)

    def find_path(self, source_id: str, target_id: str, max_depth: int = 3) -> List[List[str]]:
        return self._storage.find_path(source_id, target_id, max_depth)

    def recommend(self, entity_id: str, top_k: int = 5) -> List[tuple]:
        graph = self._build_graph_for_query()
        recommender = Recommender(graph)
        return recommender.recommend(entity_id, top_k)

    def get_stats(self) -> Dict[str, Any]:
        storage_stats = self._storage.count()
        return {"entity_count": storage_stats["entities"], "relation_count": storage_stats["relations"]}

    def export_data(self) -> Dict[str, Any]:
        return self._storage.export_all()

    def import_data(self, data: Dict[str, Any]):
        self._storage.import_all(data)

    def _build_graph_for_query(self) -> KnowledgeGraph:
        data = self._storage.export_all()
        graph = KnowledgeGraph()
        for e_data in data.get("entities", []):
            entity = Entity(
                id=e_data["id"], name=e_data["name"],
                entity_type=e_data.get("entity_type", e_data.get("type", "自定义")),
                labels=e_data.get("labels", []),
                properties=e_data.get("properties", {}),
            )
            graph.add_entity(entity)
        for r_data in data.get("relations", []):
            relation = Relation(
                id=r_data["id"],
                source_id=r_data["source_id"],
                target_id=r_data["target_id"],
                relation_type=r_data.get("relation_type", r_data.get("type", "相关")),
            )
            graph.add_relation(relation)
        return graph


_engine = None


def get_knowledge_graph_engine() -> KnowledgeGraphEngine:
    global _engine
    if _engine is None:
        _engine = KnowledgeGraphEngine()
    return _engine