import pytest
from app.knowledge_graph.storage.memory import InMemoryBackend
from app.knowledge_graph.models import Entity, Relation, EntityType, RelationType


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
        assert relations[0].relation_type == RelationType.BELONGS_TO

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