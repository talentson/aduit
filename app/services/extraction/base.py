from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from enum import Enum


class EntityType(str, Enum):
    REGULATION_ARTICLE = "regulation_article"
    AMOUNT = "amount"
    DATE = "date"
    PERSON = "person"
    ORGANIZATION = "organization"
    VIOLATION = "violation"
    LEGAL_BASIS = "legal_basis"
    EVIDENCE = "evidence"
    RISK_LEVEL = "risk_level"
    OTHER = "other"


@dataclass
class Entity:
    text: str
    entity_type: EntityType
    start: int = 0
    end: int = 0
    confidence: float = 1.0
    source: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ExtractionContext:
    document_type: str = ""
    audit_scope: str = ""
    hint_types: Optional[List[EntityType]] = None
    extra: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ExtractionResult:
    entities: List[Entity]
    source_breakdown: Dict[str, int] = field(default_factory=dict)
    text_length: int = 0
    duration_ms: float = 0.0


class EntityExtractor(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        ...

    @abstractmethod
    async def extract(self, text: str, context: Optional[ExtractionContext] = None) -> List[Entity]:
        ...