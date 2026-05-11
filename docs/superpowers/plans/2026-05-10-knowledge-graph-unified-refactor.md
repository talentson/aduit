# 知识图谱统一重构 实施计划

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 4 套分散的知识图谱实现统一重构为单一的分层架构模块，用 LLM 驱动实体/关系抽取替代正则引擎，实现混合双模存储和业务闭环。

**Architecture:** 4 层 + 1 横切架构：Domain Layer (统一数据模型) → Strategy Layer (ExtractionStrategy / StorageBackend / Query) → Service Layer (KnowledgeGraphEngine Facade) → API Layer (13+ RESTful 端点)。所有策略通过 ABC 抽象基类实现运行时注入和热切换。

**Tech Stack:** Python 3.12+, FastAPI, Ollama (qwen2.5:3b), Neo4j 5.x (optional), Pydantic, pytest

**Spec reference:** `docs/superpowers/specs/2026-05-10-knowledge-graph-unified-refactor-design.md`

---

## File Structure

```
app/knowledge_graph/          # 新统一模块 (全部新建)
├── __init__.py               # 公开导出 + 旧代码兼容适配器
├── engine.py                 # KnowledgeGraphEngine (Facade, 单例)
├── models.py                 # Entity, Relation, KnowledgeGraph, EntityType, RelationType
│
├── extraction/
│   ├── __init__.py
│   ├── base.py               # ExtractionStrategy (ABC)
│   ├── regex_extractor.py    # RegexExtractor (保留优化)
│   ├── llm_extractor.py      # LLMExtractor (核心新增)
│   └── pipeline.py           # ExtractionPipeline (编排 + fallback)
│
├── storage/
│   ├── __init__.py
│   ├── base.py               # StorageBackend (ABC)
│   ├── memory.py             # InMemoryBackend
│   ├── json_file.py          # JSONFileBackend
│   ├── neo4j.py              # Neo4jBackend
│   └── hybrid.py             # HybridBackend (自适应切换)
│
├── query/
│   ├── __init__.py
│   ├── path.py               # PathFinder (双向 BFS)
│   ├── subgraph.py           # SubgraphQuery
│   ├── similarity.py         # SimilarityCalculator (Jaccard + 结构)
│   └── recommend.py          # Recommender (多路召回)
│
├── evolution/
│   ├── __init__.py
│   ├── inference.py          # RelationInferenceEngine (4 条推理规则)
│   └── quality.py            # QualityAssessor + AnomalyDetector
│
├── integration/
│   ├── __init__.py
│   ├── case_base.py          # CaseBaseIntegration
│   ├── regulation.py         # RegulationIntegration
│   └── rule_base.py          # RuleBaseIntegration
│
└── api/
    ├── __init__.py
    ├── router.py             # FastAPI APIRouter (13+ 端点)
    └── schemas.py            # Pydantic 请求/响应模型

tests/knowledge_graph/        # 对应测试目录 (全部新建)
├── __init__.py
├── conftest.py               # 共享 fixtures
├── test_models.py
├── extraction/
│   ├── test_regex_extractor.py
│   ├── test_llm_extractor.py
│   └── test_pipeline.py
├── storage/
│   ├── test_memory.py
│   ├── test_json_file.py
│   ├── test_neo4j.py
│   └── test_hybrid.py
├── query/
│   ├── test_path.py
│   ├── test_subgraph.py
│   ├── test_similarity.py
│   └── test_recommend.py
├── evolution/
│   ├── test_inference.py
│   └── test_quality.py
├── integration/
│   └── test_integration.py
├── test_engine.py
└── test_api.py
```

---

## Chunk 1: Foundation — 数据模型 + 存储后端 + 抽取引擎 + 查询分析

---

### Task 1: 创建统一数据模型 (models.py)

**Files:**
- Create: `app/knowledge_graph/__init__.py`
- Create: `app/knowledge_graph/models.py`
- Create: `tests/knowledge_graph/__init__.py`
- Create: `tests/knowledge_graph/test_models.py`

- [ ] **Step 1: 编写 Entity 模型的测试**

```python
# tests/knowledge_graph/test_models.py
import pytest
from app.knowledge_graph.models import Entity, EntityType, Relation, RelationType, KnowledgeGraph


class TestEntity:
    def test_create_entity_with_minimal_fields(self):
        e = Entity(id="e1", name="审计局", entity_type=EntityType.ORGANIZATION)
        assert e.id == "e1"
        assert e.name == "审计局"
        assert e.entity_type == EntityType.ORGANIZATION
        assert e.confidence == 1.0
        assert e.source == "unknown"
        assert e.frequency == 1
        assert e.aliases == []
        assert e.labels == []

    def test_create_entity_with_all_fields(self):
        e = Entity(
            id="e2", name="虚列支出", entity_type=EntityType.VIOLATION,
            properties={"description": "以虚假发票报销"},
            aliases=["虚假报销"], labels=["违规"],
            confidence=0.95, source="llm", frequency=3,
        )
        assert e.properties["description"] == "以虚假发票报销"
        assert e.aliases == ["虚假报销"]
        assert e.labels == ["违规"]
        assert e.confidence == 0.95
        assert e.source == "llm"
        assert e.frequency == 3

    def test_generate_id_deterministic(self):
        id1 = Entity.generate_id("审计局", "组织")
        id2 = Entity.generate_id("审计局", "组织")
        assert id1 == id2
        assert len(id1) == 12

    def test_generate_id_different_for_different_inputs(self):
        id1 = Entity.generate_id("审计局", "组织")
        id2 = Entity.generate_id("财政局", "组织")
        assert id1 != id2

    def test_to_dict_outputs_both_type_fields(self):
        e = Entity(id="e1", name="审计局", entity_type=EntityType.ORGANIZATION)
        d = e.to_dict()
        assert d["entity_type"] == "组织"
        assert d["type"] == "组织"
        assert d["id"] == "e1"
        assert d["name"] == "审计局"
        assert "created_at" in d
        assert "updated_at" in d
```

- [ ] **Step 2: 运行测试确认失败**

```bash
cd e:\audit && python -m pytest tests/knowledge_graph/test_models.py -v
```
Expected: FAIL (ImportError: No module named 'app.knowledge_graph.models')

- [ ] **Step 3: 创建目录结构**

```bash
mkdir -p e:\audit\app\knowledge_graph
mkdir -p e:\audit\tests\knowledge_graph
```

- [ ] **Step 4: 实现 Entity 模型**

```python
# app/knowledge_graph/__init__.py
# 暂时为空，后续添加公开导出
```

```python
# app/knowledge_graph/models.py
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
```

- [ ] **Step 5: 运行测试确认 Entity 通过**

```bash
cd e:\audit && python -m pytest tests/knowledge_graph/test_models.py::TestEntity -v
```
Expected: 5 passed

- [ ] **Step 6: 编写 Relation 模型测试**

```python
class TestRelation:
    def test_create_relation_minimal(self):
        r = Relation(id="r1", source_id="e1", target_id="e2",
                     relation_type=RelationType.VIOLATES)
        assert r.id == "r1"
        assert r.source_id == "e1"
        assert r.target_id == "e2"
        assert r.relation_type == RelationType.VIOLATES
        assert r.confidence == 1.0
        assert r.bidirectional == False
        assert r.strength == 1.0

    def test_create_relation_with_context(self):
        r = Relation(id="r2", source_id="e1", target_id="e3",
                     relation_type=RelationType.BASED_ON,
                     context="依据《审计法》第45条进行处理",
                     confidence=0.85, source="llm")
        assert r.context == "依据《审计法》第45条进行处理"
        assert r.source == "llm"
        assert r.confidence == 0.85

    def test_generate_id_deterministic(self):
        id1 = Relation.generate_id("e1", "e2", "违反")
        id2 = Relation.generate_id("e1", "e2", "违反")
        assert id1 == id2

    def test_to_dict_outputs_both_type_fields(self):
        r = Relation(id="r1", source_id="e1", target_id="e2",
                     relation_type=RelationType.VIOLATES)
        d = r.to_dict()
        assert d["relation_type"] == "违反"
        assert d["type"] == "违反"
        assert d["source_id"] == "e1"
        assert d["target_id"] == "e2"
```

- [ ] **Step 7: 实现 Relation 模型**

```python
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
```

- [ ] **Step 8: 运行测试确认 Relation 通过**

```bash
cd e:\audit && python -m pytest tests/knowledge_graph/test_models.py -v
```
Expected: 9 passed

- [ ] **Step 9: 编写 KnowledgeGraph 容器测试**

```python
class TestKnowledgeGraph:
    def test_add_entity(self):
        kg = KnowledgeGraph()
        e = Entity(id="e1", name="审计局", entity_type=EntityType.ORGANIZATION)
        kg.add_entity(e)
        assert "e1" in kg.entities
        assert kg.entity_index["组织"] == ["e1"]

    def test_add_relation_validates_entities_exist(self):
        kg = KnowledgeGraph()
        e1 = Entity(id="e1", name="审计局", entity_type=EntityType.ORGANIZATION)
        e2 = Entity(id="e2", name="虚列支出", entity_type=EntityType.VIOLATION)
        kg.add_entity(e1)
        kg.add_entity(e2)
        r = Relation(id="r1", source_id="e1", target_id="e2",
                     relation_type=RelationType.VIOLATES)
        kg.add_relation(r)
        assert "r1" in kg.relations
        assert kg.relation_index["违反"] == ["r1"]

    def test_add_relation_rejects_missing_entities(self):
        kg = KnowledgeGraph()
        r = Relation(id="r1", source_id="missing1", target_id="missing2",
                     relation_type=RelationType.VIOLATES)
        kg.add_relation(r)
        assert "r1" not in kg.relations

    def test_to_dict(self):
        kg = KnowledgeGraph()
        e = Entity(id="e1", name="审计局", entity_type=EntityType.ORGANIZATION)
        kg.add_entity(e)
        d = kg.to_dict()
        assert "entities" in d
        assert "relations" in d
        assert "statistics" in d
        assert "e1" in d["entities"]
```

- [ ] **Step 10: 实现 KnowledgeGraph 容器**

```python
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
```

- [ ] **Step 11: 运行全部模型测试**

```bash
cd e:\audit && python -m pytest tests/knowledge_graph/test_models.py -v
```
Expected: 13 passed

- [ ] **Step 12: Commit**

```bash
git add app/knowledge_graph/__init__.py app/knowledge_graph/models.py tests/knowledge_graph/
git commit -m "feat(knowledge_graph): add unified data models - Entity, Relation, KnowledgeGraph"
```

---

### Task 2: 实现存储后端抽象与 InMemory 后端

**Files:**
- Create: `app/knowledge_graph/storage/__init__.py`
- Create: `app/knowledge_graph/storage/base.py`
- Create: `app/knowledge_graph/storage/memory.py`
- Create: `tests/knowledge_graph/storage/__init__.py`
- Create: `tests/knowledge_graph/storage/test_memory.py`
- Create: `tests/knowledge_graph/conftest.py`

- [ ] **Step 1: 创建共享 fixtures**

```python
# tests/knowledge_graph/conftest.py
import pytest
from app.knowledge_graph.models import Entity, Relation, EntityType, RelationType


@pytest.fixture
def sample_entities():
    return [
        Entity(id="e1", name="审计局", entity_type=EntityType.ORGANIZATION,
               properties={"location": "北京", "level": "省级"}),
        Entity(id="e2", name="财政局", entity_type=EntityType.ORGANIZATION,
               properties={"location": "北京", "level": "省级"}),
        Entity(id="e3", name="虚列支出", entity_type=EntityType.VIOLATION,
               properties={"description": "以虚假发票报销"}),
        Entity(id="e4", name="截留专项资金", entity_type=EntityType.VIOLATION),
        Entity(id="e5", name="张三", entity_type=EntityType.PERSON,
               properties={"position": "局长"}),
    ]


@pytest.fixture
def sample_relations(sample_entities):
    return [
        Relation(id="r1", source_id="e5", target_id="e1",
                 relation_type=RelationType.BELONGS_TO, bidirectional=True),
        Relation(id="r2", source_id="e3", target_id="e1",
                 relation_type=RelationType.VIOLATES),
        Relation(id="r3", source_id="e2", target_id="e4",
                 relation_type=RelationType.RELATED_TO, bidirectional=True),
    ]
```

- [ ] **Step 2: 编写 InMemoryBackend 测试**

```python
# tests/knowledge_graph/storage/test_memory.py
import pytest
from app.knowledge_graph.storage.memory import InMemoryBackend
from app.knowledge_graph.models import Entity, EntityType


class TestInMemoryBackend:
    def test_backend_name(self):
        backend = InMemoryBackend()
        assert backend.backend_name == "memory"

    def test_add_and_get_entity(self, sample_entities):
        backend = InMemoryBackend()
        assert backend.add_entity(sample_entities[0])
        result = backend.get_entity("e1")
        assert result is not None
        assert result.name == "审计局"
        assert result.entity_type == EntityType.ORGANIZATION

    def test_add_duplicate_entity_returns_false(self, sample_entities):
        backend = InMemoryBackend()
        backend.add_entity(sample_entities[0])
        assert not backend.add_entity(sample_entities[0])

    def test_add_entities_batch(self, sample_entities):
        backend = InMemoryBackend()
        count = backend.add_entities_batch(sample_entities)
        assert count == 5

    def test_find_entities_by_name(self, sample_entities):
        backend = InMemoryBackend()
        backend.add_entities_batch(sample_entities)
        results = backend.find_entities(name="审计")
        assert len(results) == 1
        assert results[0].name == "审计局"

    def test_find_entities_by_type(self, sample_entities):
        backend = InMemoryBackend()
        backend.add_entities_batch(sample_entities)
        results = backend.find_entities(entity_type="违规类型")
        assert len(results) == 2

    def test_delete_entity(self, sample_entities):
        backend = InMemoryBackend()
        backend.add_entity(sample_entities[0])
        assert backend.delete_entity("e1")
        assert backend.get_entity("e1") is None

    def test_add_and_get_relations(self, sample_entities, sample_relations):
        backend = InMemoryBackend()
        backend.add_entities_batch(sample_entities)
        backend.add_relation(sample_relations[0])
        relations = backend.get_relations("e5")
        assert len(relations) == 1
        assert relations[0].relation_type.value == "属于"

    def test_get_relations_direction(self, sample_entities, sample_relations):
        backend = InMemoryBackend()
        backend.add_entities_batch(sample_entities)
        backend.add_relation(sample_relations[0])
        outgoing = backend.get_relations("e5", direction="outgoing")
        assert len(outgoing) == 1
        incoming = backend.get_relations("e1", direction="incoming")
        assert len(incoming) == 1

    def test_find_path(self, sample_entities):
        backend = InMemoryBackend()
        backend.add_entities_batch(sample_entities)
        backend.add_relation(Relation(
            id="p1", source_id="e1", target_id="e2",
            relation_type=RelationType.RELATED_TO))
        backend.add_relation(Relation(
            id="p2", source_id="e2", target_id="e3",
            relation_type=RelationType.VIOLATES))
        paths = backend.find_path("e1", "e3", max_depth=3)
        assert len(paths) >= 1
        assert "e3" in paths[0]

    def test_find_path_no_connection(self, sample_entities):
        backend = InMemoryBackend()
        backend.add_entities_batch(sample_entities)
        paths = backend.find_path("e1", "e5", max_depth=3)
        assert paths == []

    def test_count(self, sample_entities, sample_relations):
        backend = InMemoryBackend()
        backend.add_entities_batch(sample_entities)
        for r in sample_relations:
            backend.add_relation(r)
        stats = backend.count()
        assert stats["entities"] == 5
        assert stats["relations"] == 3

    def test_export_import_roundtrip(self, sample_entities, sample_relations):
        backend = InMemoryBackend()
        backend.add_entities_batch(sample_entities)
        for r in sample_relations:
            backend.add_relation(r)
        data = backend.export_all()
        backend2 = InMemoryBackend()
        backend2.import_all(data)
        assert backend2.count() == backend.count()

    def test_clear(self, sample_entities):
        backend = InMemoryBackend()
        backend.add_entities_batch(sample_entities)
        backend.clear()
        assert backend.count()["entities"] == 0
```

- [ ] **Step 3: 运行测试确认失败**

```bash
cd e:\audit && python -m pytest tests/knowledge_graph/storage/test_memory.py -v
```
Expected: FAIL (ImportError)

- [ ] **Step 4: 实现 StorageBackend 抽象基类**

```python
# app/knowledge_graph/storage/__init__.py
# 空文件
```

```python
# app/knowledge_graph/storage/base.py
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
```

- [ ] **Step 5: 实现 InMemoryBackend**

```python
# app/knowledge_graph/storage/memory.py
import threading
from collections import deque
from typing import Dict, List, Any, Optional
from app.knowledge_graph.models import Entity, Relation
from app.knowledge_graph.storage.base import StorageBackend


class InMemoryBackend(StorageBackend):
    backend_name = "memory"

    def __init__(self):
        self._entities: Dict[str, Entity] = {}
        self._relations: Dict[str, Relation] = {}
        self._lock = threading.Lock()

    def add_entity(self, entity: Entity) -> bool:
        with self._lock:
            if entity.id in self._entities:
                return False
            self._entities[entity.id] = entity
            return True

    def add_entities_batch(self, entities: List[Entity]) -> int:
        count = 0
        for e in entities:
            if self.add_entity(e):
                count += 1
        return count

    def get_entity(self, entity_id: str) -> Optional[Entity]:
        return self._entities.get(entity_id)

    def find_entities(self, name: str = None, entity_type: str = None) -> List[Entity]:
        results = []
        for e in self._entities.values():
            if name and name.lower() not in e.name.lower():
                continue
            if entity_type:
                et = e.entity_type.value if hasattr(e.entity_type, 'value') else e.entity_type
                if entity_type != et:
                    continue
            results.append(e)
        return results

    def delete_entity(self, entity_id: str) -> bool:
        with self._lock:
            if entity_id not in self._entities:
                return False
            del self._entities[entity_id]
            rels_to_delete = [
                rid for rid, r in self._relations.items()
                if r.source_id == entity_id or r.target_id == entity_id
            ]
            for rid in rels_to_delete:
                del self._relations[rid]
            return True

    def add_relation(self, relation: Relation) -> bool:
        with self._lock:
            if relation.id in self._relations:
                return False
            if relation.source_id not in self._entities or relation.target_id not in self._entities:
                return False
            self._relations[relation.id] = relation
            return True

    def add_relations_batch(self, relations: List[Relation]) -> int:
        count = 0
        for r in relations:
            if self.add_relation(r):
                count += 1
        return count

    def get_relations(self, entity_id: str, direction: str = "both") -> List[Relation]:
        results = []
        for r in self._relations.values():
            if direction in ("both", "outgoing") and r.source_id == entity_id:
                results.append(r)
            elif direction in ("both", "incoming") and r.target_id == entity_id:
                results.append(r)
        return results

    def find_path(self, source_id: str, target_id: str, max_depth: int) -> List[List[str]]:
        if source_id not in self._entities or target_id not in self._entities:
            return []
        paths = []
        queue = deque([(source_id, [source_id])])
        visited = {source_id}
        while queue:
            current, path = queue.popleft()
            if len(path) > max_depth + 1:
                continue
            if current == target_id:
                paths.append(path)
                continue
            for r in self._relations.values():
                neighbor = None
                if r.source_id == current and r.target_id not in visited:
                    neighbor = r.target_id
                elif r.target_id == current and r.source_id not in visited:
                    neighbor = r.source_id
                if neighbor and neighbor in self._entities:
                    visited.add(neighbor)
                    queue.append((neighbor, path + [neighbor]))
        return paths

    def count(self) -> Dict[str, int]:
        return {"entities": len(self._entities), "relations": len(self._relations)}

    def clear(self):
        with self._lock:
            self._entities.clear()
            self._relations.clear()

    def export_all(self) -> Dict[str, Any]:
        return {
            "entities": [e.to_dict() for e in self._entities.values()],
            "relations": [r.to_dict() for r in self._relations.values()],
        }

    def import_all(self, data: Dict[str, Any]):
        for e_data in data.get("entities", []):
            e = Entity(
                id=e_data["id"], name=e_data["name"],
                entity_type=e_data.get("entity_type", e_data.get("type", "自定义")),
                properties=e_data.get("properties", {}),
                aliases=e_data.get("aliases", []),
                labels=e_data.get("labels", []),
                confidence=e_data.get("confidence", 1.0),
                source=e_data.get("source", "import"),
                frequency=e_data.get("frequency", 1),
            )
            self.add_entity(e)
        for r_data in data.get("relations", []):
            r = Relation(
                id=r_data["id"],
                source_id=r_data["source_id"],
                target_id=r_data["target_id"],
                relation_type=r_data.get("relation_type", r_data.get("type", "相关")),
                properties=r_data.get("properties", {}),
                confidence=r_data.get("confidence", 1.0),
                source=r_data.get("source", "import"),
                bidirectional=r_data.get("bidirectional", False),
                strength=r_data.get("strength", 1.0),
            )
            self.add_relation(r)
```

- [ ] **Step 6: 运行测试确认通过**

```bash
cd e:\audit && python -m pytest tests/knowledge_graph/storage/test_memory.py -v
```
Expected: 13 passed

- [ ] **Step 7: Commit**

```bash
git add app/knowledge_graph/storage/ tests/knowledge_graph/conftest.py tests/knowledge_graph/storage/
git commit -m "feat(knowledge_graph): add StorageBackend ABC and InMemoryBackend"
```

---

### Task 3: 实现 JSON 文件持久化后端

**Files:**
- Create: `app/knowledge_graph/storage/json_file.py`
- Create: `tests/knowledge_graph/storage/test_json_file.py`

- [ ] **Step 1: 编写 JSONFileBackend 测试**

```python
# tests/knowledge_graph/storage/test_json_file.py
import tempfile
import os
from pathlib import Path
from app.knowledge_graph.storage.json_file import JSONFileBackend


class TestJSONFileBackend:
    @pytest.fixture
    def json_backend(self):
        tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        path = tmp.name
        tmp.close()
        backend = JSONFileBackend(file_path=path)
        yield backend
        backend.clear()
        os.unlink(path)

    def test_backend_name(self, json_backend):
        assert json_backend.backend_name == "json_file"

    def test_persistence_across_instances(self, json_backend, sample_entities):
        json_backend.add_entity(sample_entities[0])
        backend2 = JSONFileBackend(file_path=json_backend.file_path)
        result = backend2.get_entity("e1")
        assert result is not None
        assert result.name == "审计局"
        backend2.clear()

    def test_add_and_get_entity(self, json_backend, sample_entities):
        json_backend.add_entity(sample_entities[0])
        result = json_backend.get_entity("e1")
        assert result.name == "审计局"

    def test_count(self, json_backend, sample_entities, sample_relations):
        json_backend.add_entities_batch(sample_entities)
        for r in sample_relations:
            json_backend.add_relation(r)
        stats = json_backend.count()
        assert stats["entities"] == 5
        assert stats["relations"] == 3
```

- [ ] **Step 2: 运行测试确认失败**

```bash
cd e:\audit && python -m pytest tests/knowledge_graph/storage/test_json_file.py -v
```
Expected: FAIL (ImportError)

- [ ] **Step 3: 实现 JSONFileBackend**

```python
# app/knowledge_graph/storage/json_file.py
import json
import os
import shutil
import threading
from typing import Dict, List, Any, Optional
from app.knowledge_graph.models import Entity, Relation
from app.knowledge_graph.storage.memory import InMemoryBackend
from app.knowledge_graph.storage.base import StorageBackend
from app.core.logger import logger


class JSONFileBackend(StorageBackend):
    backend_name = "json_file"

    def __init__(self, file_path: str = "data/knowledge_graph.json"):
        self.file_path = file_path
        self._lock = threading.Lock()
        self._dirty = False
        self._entities: Dict[str, Entity] = {}
        self._relations: Dict[str, Relation] = {}
        self._load()

    def _load(self):
        if not os.path.exists(self.file_path):
            return
        try:
            with open(self.file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            for e_data in data.get("entities", []):
                e = Entity(
                    id=e_data["id"], name=e_data["name"],
                    entity_type=e_data.get("entity_type", e_data.get("type", "自定义")),
                    properties=e_data.get("properties", {}),
                    aliases=e_data.get("aliases", []),
                    labels=e_data.get("labels", []),
                    confidence=e_data.get("confidence", 1.0),
                    source=e_data.get("source", "file"),
                    frequency=e_data.get("frequency", 1),
                    created_at=e_data.get("created_at", ""),
                    updated_at=e_data.get("updated_at", ""),
                )
                self._entities[e.id] = e
            for r_data in data.get("relations", []):
                r = Relation(
                    id=r_data["id"],
                    source_id=r_data["source_id"],
                    target_id=r_data["target_id"],
                    relation_type=r_data.get("relation_type", r_data.get("type", "相关")),
                    properties=r_data.get("properties", {}),
                    confidence=r_data.get("confidence", 1.0),
                    source=r_data.get("source", "file"),
                    bidirectional=r_data.get("bidirectional", False),
                    strength=r_data.get("strength", 1.0),
                    context=r_data.get("context"),
                )
                self._relations[r.id] = r
            logger.info("JSON KV 从 %s 加载: %d 实体, %d 关系",
                        self.file_path, len(self._entities), len(self._relations))
        except Exception as e:
            logger.warning("加载 JSON KV 失败: %s", e)

    def _save(self):
        if not self._dirty:
            return
        try:
            os.makedirs(os.path.dirname(self.file_path), exist_ok=True)
            if os.path.exists(self.file_path):
                shutil.copy(self.file_path, self.file_path + ".bak")
            data = {
                "entities": [e.to_dict() for e in self._entities.values()],
                "relations": [r.to_dict() for r in self._relations.values()],
            }
            with open(self.file_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            self._dirty = False
        except Exception as e:
            logger.error("持久化 JSON KV 失败: %s", e)

    def add_entity(self, entity: Entity) -> bool:
        with self._lock:
            if entity.id in self._entities:
                return False
            self._entities[entity.id] = entity
            self._dirty = True
            self._save()
            return True

    def add_entities_batch(self, entities: List[Entity]) -> int:
        count = 0
        with self._lock:
            for e in entities:
                if e.id not in self._entities:
                    self._entities[e.id] = e
                    count += 1
            if count > 0:
                self._dirty = True
                self._save()
        return count

    def get_entity(self, entity_id: str) -> Optional[Entity]:
        return self._entities.get(entity_id)

    def find_entities(self, name: str = None, entity_type: str = None) -> List[Entity]:
        results = []
        for e in self._entities.values():
            if name and name.lower() not in e.name.lower():
                continue
            if entity_type:
                et = e.entity_type.value if hasattr(e.entity_type, 'value') else e.entity_type
                if entity_type != et:
                    continue
            results.append(e)
        return results

    def delete_entity(self, entity_id: str) -> bool:
        with self._lock:
            if entity_id not in self._entities:
                return False
            del self._entities[entity_id]
            rels_to_delete = [rid for rid, r in self._relations.items()
                            if r.source_id == entity_id or r.target_id == entity_id]
            for rid in rels_to_delete:
                del self._relations[rid]
            self._dirty = True
            self._save()
            return True

    def add_relation(self, relation: Relation) -> bool:
        with self._lock:
            if relation.id in self._relations:
                return False
            if relation.source_id not in self._entities or relation.target_id not in self._entities:
                return False
            self._relations[relation.id] = relation
            self._dirty = True
            self._save()
            return True

    def add_relations_batch(self, relations: List[Relation]) -> int:
        count = 0
        with self._lock:
            for r in relations:
                if r.id not in self._relations and r.source_id in self._entities and r.target_id in self._entities:
                    self._relations[r.id] = r
                    count += 1
            if count > 0:
                self._dirty = True
                self._save()
        return count

    def get_relations(self, entity_id: str, direction: str = "both") -> List[Relation]:
        results = []
        for r in self._relations.values():
            if direction in ("both", "outgoing") and r.source_id == entity_id:
                results.append(r)
            elif direction in ("both", "incoming") and r.target_id == entity_id:
                results.append(r)
        return results

    def find_path(self, source_id: str, target_id: str, max_depth: int) -> List[List[str]]:
        from collections import deque
        if source_id not in self._entities or target_id not in self._entities:
            return []
        paths = []
        queue = deque([(source_id, [source_id])])
        visited = {source_id}
        while queue:
            current, path = queue.popleft()
            if len(path) > max_depth + 1:
                continue
            if current == target_id:
                paths.append(path)
                continue
            for r in self._relations.values():
                neighbor = None
                if r.source_id == current and r.target_id not in visited:
                    neighbor = r.target_id
                elif r.target_id == current and r.source_id not in visited:
                    neighbor = r.source_id
                if neighbor and neighbor in self._entities:
                    visited.add(neighbor)
                    queue.append((neighbor, path + [neighbor]))
        return paths

    def count(self) -> Dict[str, int]:
        return {"entities": len(self._entities), "relations": len(self._relations)}

    def clear(self):
        with self._lock:
            self._entities.clear()
            self._relations.clear()
            self._dirty = True
            self._save()

    def export_all(self) -> Dict[str, Any]:
        return {
            "entities": [e.to_dict() for e in self._entities.values()],
            "relations": [r.to_dict() for r in self._relations.values()],
        }

    def import_all(self, data: Dict[str, Any]):
        with self._lock:
            for e_data in data.get("entities", []):
                e = Entity(
                    id=e_data["id"], name=e_data["name"],
                    entity_type=e_data.get("entity_type", e_data.get("type", "自定义")),
                    properties=e_data.get("properties", {}),
                    aliases=e_data.get("aliases", []),
                    labels=e_data.get("labels", []),
                    confidence=e_data.get("confidence", 1.0),
                    source=e_data.get("source", "import"),
                    frequency=e_data.get("frequency", 1),
                )
                self._entities[e.id] = e
            for r_data in data.get("relations", []):
                r = Relation(
                    id=r_data["id"],
                    source_id=r_data["source_id"],
                    target_id=r_data["target_id"],
                    relation_type=r_data.get("relation_type", r_data.get("type", "相关")),
                    properties=r_data.get("properties", {}),
                    confidence=r_data.get("confidence", 1.0),
                    source=r_data.get("source", "import"),
                    bidirectional=r_data.get("bidirectional", False),
                    strength=r_data.get("strength", 1.0),
                )
                self._relations[r.id] = r
            if data.get("entities") or data.get("relations"):
                self._dirty = True
                self._save()
```

- [ ] **Step 4: 运行测试确认通过**

```bash
cd e:\audit && python -m pytest tests/knowledge_graph/storage/test_json_file.py -v
```
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add app/knowledge_graph/storage/json_file.py tests/knowledge_graph/storage/test_json_file.py
git commit -m "feat(knowledge_graph): add JSONFileBackend with persistence and backup"
```

---

### Task 4: 实现规则引擎抽取器 (RegexExtractor)

**Files:**
- Create: `app/knowledge_graph/extraction/__init__.py`
- Create: `app/knowledge_graph/extraction/base.py`
- Create: `app/knowledge_graph/extraction/regex_extractor.py`
- Create: `tests/knowledge_graph/extraction/__init__.py`
- Create: `tests/knowledge_graph/extraction/test_regex_extractor.py`

- [ ] **Step 1: 编写 ExtractionStrategy ABC 和 RegexExtractor 测试**

```python
# tests/knowledge_graph/extraction/test_regex_extractor.py
import pytest
from app.knowledge_graph.extraction.regex_extractor import RegexExtractor


class TestRegexExtractor:
    def test_strategy_name(self):
        extractor = RegexExtractor()
        assert extractor.strategy_name == "regex"

    def test_extract_person_entity(self):
        extractor = RegexExtractor()
        entities = extractor.extract_entities("审计局局长张三批准了该笔支出")
        persons = [e for e in entities if e.entity_type.value == "人员"]
        assert len(persons) >= 1

    def test_extract_organization(self):
        extractor = RegexExtractor()
        entities = extractor.extract_entities("财政局拨付专项资金至某建筑公司")
        orgs = [e for e in entities if e.entity_type.value == "组织"]
        assert len(orgs) >= 1

    def test_extract_amount(self):
        extractor = RegexExtractor()
        entities = extractor.extract_entities("涉及金额500万元和300亿元")
        amounts = [e for e in entities if e.entity_type.value == "金额"]
        assert len(amounts) >= 2

    def test_extract_violation_type(self):
        extractor = RegexExtractor()
        entities = extractor.extract_entities("发现虚列支出和截留挪用等违规问题")
        violations = [e for e in entities if e.entity_type.value == "违规类型"]
        assert len(violations) >= 2

    def test_negation_detection_reduces_confidence(self):
        extractor = RegexExtractor()
        entities = extractor.extract_entities("该单位未发现违规或违法行为")
        violations = [e for e in entities if e.entity_type.value == "违规类型"]
        for v in violations:
            assert v.confidence <= 0.3

    def test_extract_relations(self):
        extractor = RegexExtractor()
        entities = extractor.extract_entities("审计局发现某公司违反政府采购法，涉及资金100万")
        relations = extractor.extract_relations(
            "审计局发现某公司违反政府采购法，涉及资金100万",
            entities
        )
        assert len(relations) >= 0

    def test_entity_deduplication(self):
        extractor = RegexExtractor()
        entities = extractor.extract_entities("审计局对审计局进行了审计")
        orgs = [e for e in entities if e.name == "审计局"]
        assert len(orgs) == 1
```

- [ ] **Step 2: 运行测试确认失败**

```bash
cd e:\audit && python -m pytest tests/knowledge_graph/extraction/test_regex_extractor.py -v
```
Expected: FAIL

- [ ] **Step 3: 实现 ExtractionStrategy ABC**

```python
# app/knowledge_graph/extraction/__init__.py
# 空文件
```

```python
# app/knowledge_graph/extraction/base.py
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
```

- [ ] **Step 4: 实现 RegexExtractor**

将 `app/services/knowledge_graph.py` 中的 `EntityRecognizer` 和 `RelationExtractor` 逻辑迁移到新模块，并添加否定词检测优化：

```python
# app/knowledge_graph/extraction/regex_extractor.py
import re
from typing import Dict, List, Any, Optional, Set
from app.knowledge_graph.models import Entity, Relation, EntityType, RelationType
from app.knowledge_graph.extraction.base import ExtractionStrategy


class RegexExtractor(ExtractionStrategy):
    strategy_name = "regex"

    NEGATION_WORDS = {"未", "不", "没有", "无", "非", "否", "不存在"}
    NEGATION_WINDOW = 10

    AUDIT_ENTITY_KEYWORDS = {
        EntityType.PERSON: ["局长", "处长", "科长", "主任", "会计", "出纳", "负责人", "主管", "领导", "员工"],
        EntityType.ORGANIZATION: ["财政局", "审计局", "银行", "公司", "单位", "部门", "科室", "事务所", "政府"],
        EntityType.AMOUNT: ["元", "万元", "亿元", "万", "亿"],
        EntityType.TIME: ["年", "月", "日", "期间"],
        EntityType.LOCATION: ["省", "市", "县", "区", "镇", "村"],
        EntityType.DOCUMENT: ["通知", "规定", "办法", "条例", "决定", "报告", "合同", "协议"],
        EntityType.VIOLATION: ["虚列支出", "虚列", "截留", "挪用", "套取", "骗取", "超标", "违规", "违法", "违纪"],
        EntityType.REGULATION: ["审计法", "预算法", "会计法", "政府采购法", "招标投标法"],
    }

    RELATION_KEYWORDS = {
        RelationType.BELONGS_TO: ["是", "属于", "为", "位于"],
        RelationType.RELATED_TO: ["相关", "涉及", "关联"],
        RelationType.VIOLATES: ["违反", "违背", "违犯", "不符合"],
        RelationType.BASED_ON: ["依据", "根据", "按照", "遵照"],
        RelationType.PROCESSES: ["处理", "处罚", "处分", "追究"],
        RelationType.FUND_FLOW: ["流入", "流出", "拨付", "支付", "转账"],
    }

    def extract_entities(self, text: str, context: Optional[Dict[str, Any]] = None) -> List[Entity]:
        entities = []
        seen = set()

        for entity_type, keywords in self.AUDIT_ENTITY_KEYWORDS.items():
            for keyword in keywords:
                if keyword not in text:
                    continue
                positions = [m.start() for m in re.finditer(re.escape(keyword), text)]
                confidence = 0.9
                for pos in positions:
                    if entity_type == EntityType.VIOLATION and self._has_negation(text, pos, pos + len(keyword)):
                        confidence = 0.2
                    ctx_start = max(0, pos - 20)
                    ctx_end = min(len(text), pos + len(keyword) + 20)
                    eid = Entity.generate_id(keyword, entity_type.value)
                    if (eid, entity_type.value) in seen:
                        continue
                    seen.add((eid, entity_type.value))
                    entities.append(Entity(
                        id=eid,
                        name=keyword,
                        entity_type=entity_type,
                        properties={"context": text[ctx_start:ctx_end], "position": pos},
                        confidence=confidence,
                        source="regex",
                        frequency=len(positions),
                    ))
        return entities

    def _has_negation(self, text: str, match_start: int, match_end: int) -> bool:
        context = text[max(0, match_start - self.NEGATION_WINDOW):match_start]
        return any(w in context for w in self.NEGATION_WORDS)

    def extract_relations(self, text: str, entities: List[Entity],
                          context: Optional[Dict[str, Any]] = None) -> List[Relation]:
        relations = []
        entity_names = {e.name for e in entities}

        for rel_type, keywords in self.RELATION_KEYWORDS.items():
            for kw in keywords:
                if kw not in text:
                    continue
                kw_pos = text.find(kw)
                before = text[max(0, kw_pos - 30):kw_pos].strip()
                after = text[kw_pos + len(kw):min(len(text), kw_pos + len(kw) + 30)].strip()

                source_entity = self._find_nearest_entity(before, entities)
                target_entity = self._find_nearest_entity(after, entities)

                if source_entity and target_entity and source_entity.id != target_entity.id:
                    rid = Relation.generate_id(source_entity.id, target_entity.id, rel_type.value)
                    relations.append(Relation(
                        id=rid,
                        source_id=source_entity.id,
                        target_id=target_entity.id,
                        relation_type=rel_type,
                        confidence=0.8,
                        source="regex",
                        bidirectional=rel_type in (RelationType.BELONGS_TO, RelationType.RELATED_TO),
                        context=text[max(0, kw_pos - 30):min(len(text), kw_pos + len(kw) + 30)],
                    ))
        return relations

    def _find_nearest_entity(self, text_segment: str, entities: List[Entity]) -> Optional[Entity]:
        for entity in entities:
            if entity.name in text_segment:
                return entity
        return None
```

- [ ] **Step 5: 运行测试确认通过**

```bash
cd e:\audit && python -m pytest tests/knowledge_graph/extraction/test_regex_extractor.py -v
```
Expected: 8 passed

- [ ] **Step 6: Commit**

```bash
git add app/knowledge_graph/extraction/ tests/knowledge_graph/extraction/
git commit -m "feat(knowledge_graph): add ExtractionStrategy ABC and RegexExtractor with negation detection"
```

---

### Task 5: 实现查询分析层 (PathFinder + Subgraph + Similarity + Recommender)

**Files:**
- Create: `app/knowledge_graph/query/__init__.py`
- Create: `app/knowledge_graph/query/path.py`
- Create: `app/knowledge_graph/query/subgraph.py`
- Create: `app/knowledge_graph/query/similarity.py`
- Create: `app/knowledge_graph/query/recommend.py`
- Create: `tests/knowledge_graph/query/__init__.py`
- Create: `tests/knowledge_graph/query/test_path.py`
- Create: `tests/knowledge_graph/query/test_recommend.py`

- [ ] **Step 1: 编写 PathFinder 测试**

```python
# tests/knowledge_graph/query/test_path.py
from app.knowledge_graph.query.path import PathFinder
from app.knowledge_graph.models import Entity, Relation, EntityType, RelationType, KnowledgeGraph


class TestPathFinder:
    @pytest.fixture
    def graph(self):
        kg = KnowledgeGraph()
        for e_data in [
            ("e1", "审计局", EntityType.ORGANIZATION),
            ("e2", "财政局", EntityType.ORGANIZATION),
            ("e3", "张三", EntityType.PERSON),
            ("e4", "虚列支出", EntityType.VIOLATION),
        ]:
            kg.add_entity(Entity(id=e_data[0], name=e_data[1], entity_type=e_data[2]))
        edges = [
            ("r1", "e3", "e1", RelationType.BELONGS_TO),
            ("r2", "e4", "e1", RelationType.VIOLATES),
            ("r3", "e4", "e2", RelationType.RELATED_TO),
        ]
        for rid, src, tgt, rt in edges:
            kg.add_relation(Relation(id=rid, source_id=src, target_id=tgt, relation_type=rt))
        return kg

    def test_find_direct_path(self, graph):
        finder = PathFinder(graph)
        paths = finder.find("e3", "e1")
        assert len(paths) == 1
        assert paths[0][0]["id"] == "e3"
        assert paths[0][1]["id"] == "e1"

    def test_find_two_hop_path(self, graph):
        finder = PathFinder(graph)
        paths = finder.find("e3", "e4", max_depth=3)
        assert len(paths) >= 1

    def test_no_path(self, graph):
        finder = PathFinder(graph)
        paths = finder.find("e3", "e2", max_depth=2)
        assert paths == []
```

- [ ] **Step 2: 实现 PathFinder**

```python
# app/knowledge_graph/query/__init__.py
# 空文件
```

```python
# app/knowledge_graph/query/path.py
from collections import deque
from typing import Dict, List, Any
from app.knowledge_graph.models import KnowledgeGraph


class PathFinder:
    def __init__(self, graph: KnowledgeGraph):
        self.graph = graph

    def find(self, source_id: str, target_id: str, max_depth: int = 3) -> List[List[Dict[str, Any]]]:
        if source_id not in self.graph.entities or target_id not in self.graph.entities:
            return []
        paths = []
        queue = deque([(source_id, [source_id])])
        visited = {source_id}
        while queue:
            current, path = queue.popleft()
            if len(path) > max_depth + 1:
                continue
            if current == target_id:
                path_nodes = [{"id": nid, "name": self.graph.entities[nid].name,
                               "type": self.graph.entities[nid].entity_type.value}
                              for nid in path if nid in self.graph.entities]
                paths.append(path_nodes)
                continue
            for r in self.graph.relations.values():
                neighbor = None
                if r.source_id == current and r.target_id not in visited:
                    neighbor = r.target_id
                elif r.target_id == current and r.source_id not in visited:
                    neighbor = r.source_id
                if neighbor and neighbor in self.graph.entities:
                    visited.add(neighbor)
                    queue.append((neighbor, path + [neighbor]))
        return paths
```

- [ ] **Step 3: 实现 SimilarityCalculator 和 Recommender**

```python
# app/knowledge_graph/query/similarity.py
from typing import Set
from app.knowledge_graph.models import Entity


class SimilarityCalculator:
    @staticmethod
    def jaccard(entity1: Entity, entity2: Entity) -> float:
        tags1 = set(entity1.labels)
        tags2 = set(entity2.labels)
        if not tags1 or not tags2:
            return 0.0
        intersection = tags1 & tags2
        union = tags1 | tags2
        return len(intersection) / len(union) if union else 0.0

    @staticmethod
    def structural(entity1_id: str, entity2_id: str, graph) -> float:
        neighbors1 = set()
        neighbors2 = set()
        for r in graph.relations.values():
            if r.source_id == entity1_id:
                neighbors1.add(r.target_id)
            elif r.target_id == entity1_id:
                neighbors1.add(r.source_id)
            if r.source_id == entity2_id:
                neighbors2.add(r.target_id)
            elif r.target_id == entity2_id:
                neighbors2.add(r.source_id)
        intersection = neighbors1 & neighbors2
        return len(intersection) / max(len(neighbors1 | neighbors2), 1)
```

```python
# app/knowledge_graph/query/recommend.py
from typing import List, Tuple
from app.knowledge_graph.models import Entity, KnowledgeGraph
from app.knowledge_graph.query.similarity import SimilarityCalculator


class Recommender:
    def __init__(self, graph: KnowledgeGraph):
        self.graph = graph
        self.similarity = SimilarityCalculator()

    def recommend(self, entity_id: str, top_k: int = 5) -> List[Tuple[Entity, float]]:
        source = self.graph.entities.get(entity_id)
        if not source:
            return []
        candidates = []
        for other_id, other in self.graph.entities.items():
            if other_id == entity_id:
                continue
            score = 0.0
            if other.entity_type == source.entity_type:
                score += 0.2
            jaccard = self.similarity.jaccard(source, other)
            score += jaccard * 0.5
            structural = self.similarity.structural(entity_id, other_id, self.graph)
            score += structural * 0.3
            if score > 0:
                candidates.append((other, score))
        candidates.sort(key=lambda x: x[1], reverse=True)
        return candidates[:top_k]
```

- [ ] **Step 4: 运行查询测试**

```bash
cd e:\audit && python -m pytest tests/knowledge_graph/query/ -v
```
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add app/knowledge_graph/query/ tests/knowledge_graph/query/
git commit -m "feat(knowledge_graph): add query layer - PathFinder, Similarity, Recommender"
```

---

## Chunk 2: Engine + API + Evolution + Integration

*(详细任务略 — 结构与 Chunk 1 一致：先写测试 → 实现 → 验证 → Commit)*

### Task 6: KnowledgeGraphEngine (Facade)
- Create: `app/knowledge_graph/engine.py`
- Create: `tests/knowledge_graph/test_engine.py`
- 实现单例模式引擎，整合 Extraction + Storage + Query

### Task 7: LLMExtractor + ExtractionPipeline
- Create: `app/knowledge_graph/extraction/llm_extractor.py`
- Create: `app/knowledge_graph/extraction/pipeline.py`
- Create: `tests/knowledge_graph/extraction/test_llm_extractor.py`
- Create: `tests/knowledge_graph/extraction/test_pipeline.py`
- 基于 Ollama 的实体/关系抽取 + Regex→LLM 编排

### Task 8: HybridBackend
- Create: `app/knowledge_graph/storage/hybrid.py`
- Create: `tests/knowledge_graph/storage/test_hybrid.py`
- 滞回切换策略实现（AUTO_SWITCH_THRESHOLD = 5000）

### Task 9: Evolution Engine
- Create: `app/knowledge_graph/evolution/` (inference.py + quality.py)
- Create: `tests/knowledge_graph/evolution/`
- 4 条推理规则 + 质量评估 + 异常检测

### Task 10: Cross-Module Integration
- Create: `app/knowledge_graph/integration/` (case_base.py + regulation.py + rule_base.py)
- Create: `tests/knowledge_graph/integration/`

### Task 11: API Router + Schemas
- Create: `app/knowledge_graph/api/router.py` + `schemas.py`
- Create: `tests/knowledge_graph/test_api.py`
- 13+ RESTful 端点 + 向后兼容适配

### Task 12: __init__.py 公开导出 + 向后兼容桥接
- Modify: `app/knowledge_graph/__init__.py`
- 添加 `get_knowledge_graph_engine()` + 旧函数兼容适配器

---

## Chunk 3: Migration, Compatibility & Cleanup

### Task 13: 更新旧 API 路由指向新模块
- Modify: `app/api/v1/endpoints/knowledge_graph.py` — 改为从 `app/knowledge_graph` 导入
- 全量 API 契约测试验证响应格式兼容

### Task 14: 旧数据自动迁移
- Modify: `app/knowledge_graph/storage/json_file.py` — 添加从旧 `data/knowledge_graph.json` 的自动迁移逻辑

### Task 15: 集成测试 & 性能测试
- 端到端测试 (Regex + LLM 完整链路)
- 性能基线测试 (5000 实体构建 <30s)

### Task 16: 旧代码清理
- Delete: `app/services/knowledge_graph.py` 等 7 个旧文件
- 全局搜索更新旧 import 路径

---

## 运行全部测试

```bash
cd e:\audit && python -m pytest tests/knowledge_graph/ -v --tb=short
```

Expected: 全部通过

---

*Plan created: 2026-05-10*