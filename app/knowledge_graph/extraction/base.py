from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from app.knowledge_graph.models import Entity, Relation


class ExtractionStrategy(ABC):
    @abstractmethod
    def extract_entities(self, text: str, context: Optional[Dict[str, Any]] = None) -> List[Entity]:
        ...

    @abstractmethod
    def extract_relations(self, text: str, entities: List[Entity],
                          context: Optional[Dict[str, Any]] = None) -> List[Relation]:
        ...

    @property
    @abstractmethod
    def strategy_name(self) -> str:
        ...