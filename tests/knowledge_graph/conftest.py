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