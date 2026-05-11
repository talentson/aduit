import pytest
from app.knowledge_graph.engine import get_knowledge_graph_engine, KnowledgeGraphEngine
from app.knowledge_graph.models import Entity, EntityType


class TestKnowledgeGraphEngine:
    def test_singleton(self):
        e1 = get_knowledge_graph_engine()
        e2 = get_knowledge_graph_engine()
        assert e1 is e2

    def test_add_and_get_entity(self):
        engine = get_knowledge_graph_engine()
        entity = Entity(id="test_e1", name="测试组织", entity_type=EntityType.ORGANIZATION)
        engine.add_entity(entity)
        result = engine.get_entity("test_e1")
        assert result is not None
        assert result.name == "测试组织"

    def test_find_entities(self):
        engine = get_knowledge_graph_engine()
        entities = engine.find_entities(name="测试")
        assert len(entities) >= 1

    def test_stats(self):
        engine = get_knowledge_graph_engine()
        stats = engine.get_stats()
        assert "entity_count" in stats
        assert "relation_count" in stats