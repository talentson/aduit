import pytest
import tempfile
import os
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