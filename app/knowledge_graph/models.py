from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from datetime import datetime
from enum import Enum
import hashlib


class EntityType(str, Enum):
    PERSON = "人员"
    ORGANIZATION = "组织"
    AMOUNT = "金额"
    TIME = "时间"
    LOCATION = "地点"
    DOCUMENT = "文件"
    VIOLATION = "违规类型"
    REGULATION = "法规"
    CASE = "案例"
    RULE = "审计规则"
    TOPIC = "主题"
    CONCEPT = "概念"
    CUSTOM = "自定义"


class RelationType(str, Enum):
    BELONGS_TO = "属于"
    RELATED_TO = "相关"
    VIOLATES = "违反"
    BASED_ON = "依据"
    PROCESSES = "处理"
    FUND_FLOW = "资金流向"
    TEMPORAL = "时间顺序"
    CAUSAL = "因果"
    PARALLEL = "并列"
    CONTAINS = "包含"
    CITES = "引用"
    SIMILAR_TO = "相似"
    IS_A = "是一种"
    PART_OF = "部分"
    REGULATES = "规范"
    DERIVED_FROM = "衍生"


@dataclass
class Entity:
    id: str
    name: str
    entity_type: EntityType
    properties: Dict[str, Any] = field(default_factory=dict)
    aliases: List[str] = field(default_factory=list)
    labels: List[str] = field(default_factory=list)
    confidence: float = 1.0
    source: str = "unknown"
    frequency: int = 1
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    access_count: int = 0

    @staticmethod
    def generate_id(name: str, entity_type: str) -> str:
        raw = f"{name}_{entity_type}"
        return hashlib.md5(raw.encode()).hexdigest()[:12]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "entity_type": self.entity_type.value if isinstance(self.entity_type, EntityType) else self.entity_type,
            "type": self.entity_type.value if isinstance(self.entity_type, EntityType) else self.entity_type,
            "properties": self.properties,
            "aliases": self.aliases,
            "labels": self.labels,
            "confidence": self.confidence,
            "source": self.source,
            "frequency": self.frequency,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass
class Relation:
    id: str
    source_id: str
    target_id: str
    relation_type: RelationType
    properties: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 1.0
    source: str = "unknown"
    bidirectional: bool = False
    strength: float = 1.0
    context: Optional[str] = None
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())

    @staticmethod
    def generate_id(source: str, target: str, rel_type: str) -> str:
        raw = f"{source}_{target}_{rel_type}"
        return hashlib.md5(raw.encode()).hexdigest()[:12]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "source_id": self.source_id,
            "target_id": self.target_id,
            "relation_type": self.relation_type.value if isinstance(self.relation_type, RelationType) else self.relation_type,
            "type": self.relation_type.value if isinstance(self.relation_type, RelationType) else self.relation_type,
            "properties": self.properties,
            "confidence": self.confidence,
            "source": self.source,
            "bidirectional": self.bidirectional,
            "strength": self.strength,
            "context": self.context,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass
class KnowledgeGraph:
    entities: Dict[str, Entity] = field(default_factory=dict)
    relations: Dict[str, Relation] = field(default_factory=dict)
    entity_index: Dict[str, List[str]] = field(default_factory=dict)
    relation_index: Dict[str, List[str]] = field(default_factory=dict)
    statistics: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def add_entity(self, entity: Entity):
        self.entities[entity.id] = entity
        t = entity.entity_type.value if isinstance(entity.entity_type, EntityType) else entity.entity_type
        self.entity_index.setdefault(t, []).append(entity.id)

    def add_relation(self, relation: Relation):
        if relation.source_id in self.entities and relation.target_id in self.entities:
            self.relations[relation.id] = relation
            t = relation.relation_type.value if isinstance(relation.relation_type, RelationType) else relation.relation_type
            self.relation_index.setdefault(t, []).append(relation.id)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "entities": {k: v.to_dict() for k, v in self.entities.items()},
            "relations": {k: v.to_dict() for k, v in self.relations.items()},
            "statistics": self.statistics,
            "metadata": self.metadata,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }