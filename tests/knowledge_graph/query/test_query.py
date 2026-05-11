import pytest
from app.knowledge_graph.query.path import PathFinder
from app.knowledge_graph.query.recommend import Recommender
from app.knowledge_graph.query.similarity import SimilarityCalculator
from app.knowledge_graph.models import Entity, Relation, EntityType, RelationType, KnowledgeGraph


class TestPathFinder:
    @pytest.fixture
    def graph(self):
        kg = KnowledgeGraph()
        for eid, name, etype in [
            ("e1", "审计局", EntityType.ORGANIZATION),
            ("e2", "财政局", EntityType.ORGANIZATION),
            ("e3", "张三", EntityType.PERSON),
            ("e4", "虚列支出", EntityType.VIOLATION),
        ]:
            kg.add_entity(Entity(id=eid, name=name, entity_type=etype))
        for rid, src, tgt, rtype in [
            ("r1", "e3", "e1", RelationType.BELONGS_TO),
            ("r2", "e4", "e1", RelationType.VIOLATES),
            ("r3", "e4", "e2", RelationType.RELATED_TO),
        ]:
            kg.add_relation(Relation(id=rid, source_id=src, target_id=tgt, relation_type=rtype))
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


class TestSimilarity:
    def test_jaccard_identical(self):
        e1 = Entity(id="a", name="A", entity_type=EntityType.CUSTOM, labels=["x", "y"])
        e2 = Entity(id="b", name="B", entity_type=EntityType.CUSTOM, labels=["x", "y"])
        assert SimilarityCalculator.jaccard(e1, e2) == 1.0

    def test_jaccard_disjoint(self):
        e1 = Entity(id="a", name="A", entity_type=EntityType.CUSTOM, labels=["x"])
        e2 = Entity(id="b", name="B", entity_type=EntityType.CUSTOM, labels=["y"])
        assert SimilarityCalculator.jaccard(e1, e2) == 0.0

    def test_jaccard_empty_labels(self):
        e1 = Entity(id="a", name="A", entity_type=EntityType.CUSTOM)
        e2 = Entity(id="b", name="B", entity_type=EntityType.CUSTOM, labels=["x"])
        assert SimilarityCalculator.jaccard(e1, e2) == 0.0


class TestRecommender:
    @pytest.fixture
    def graph(self):
        kg = KnowledgeGraph()
        kg.add_entity(Entity(id="e1", name="虚列支出", entity_type=EntityType.VIOLATION,
                            labels=["违规", "财务"]))
        kg.add_entity(Entity(id="e2", name="截留挪用", entity_type=EntityType.VIOLATION,
                            labels=["违规", "财务"]))
        kg.add_entity(Entity(id="e3", name="套取资金", entity_type=EntityType.VIOLATION,
                            labels=["违规"]))
        kg.add_entity(Entity(id="e4", name="审计局", entity_type=EntityType.ORGANIZATION,
                            labels=["审计"]))
        return kg

    def test_recommend_returns_top_k(self, graph):
        recommender = Recommender(graph)
        results = recommender.recommend("e1", top_k=2)
        assert len(results) == 2
        entity, score = results[0]
        assert entity.name == "截留挪用"

    def test_recommend_unknown_entity(self, graph):
        recommender = Recommender(graph)
        results = recommender.recommend("nonexistent", top_k=3)
        assert results == []