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