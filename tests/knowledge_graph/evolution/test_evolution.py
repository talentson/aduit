import pytest
from app.knowledge_graph.models import Entity, Relation, EntityType, RelationType, KnowledgeGraph
from app.knowledge_graph.evolution.inference import RelationInferenceEngine
from app.knowledge_graph.evolution.quality import QualityAssessor


class TestRelationInferenceEngine:
    def test_symmetry_similar(self):
        graph = KnowledgeGraph()
        graph.add_entity(Entity(id="a", name="A", entity_type=EntityType.CUSTOM))
        graph.add_entity(Entity(id="b", name="B", entity_type=EntityType.CUSTOM))
        graph.add_relation(Relation(id="r1", source_id="a", target_id="b",
                                    relation_type=RelationType.SIMILAR_TO))
        engine = RelationInferenceEngine()
        new_rels = engine.infer(graph)
        assert len(new_rels) >= 1

    def test_empty_graph(self):
        graph = KnowledgeGraph()
        engine = RelationInferenceEngine()
        new_rels = engine.infer(graph)
        assert new_rels == []


class TestQualityAssessor:
    def test_assess_empty_graph(self):
        graph = KnowledgeGraph()
        assessor = QualityAssessor()
        report = assessor.assess_graph(graph)
        assert report.entity_count == 0
        assert report.relation_count == 0

    def test_assess_with_connected_graph(self):
        graph = KnowledgeGraph()
        graph.add_entity(Entity(id="a", name="A", entity_type=EntityType.CUSTOM))
        graph.add_entity(Entity(id="b", name="B", entity_type=EntityType.CUSTOM))
        graph.add_relation(Relation(id="r1", source_id="a", target_id="b",
                                    relation_type=RelationType.RELATED_TO))
        assessor = QualityAssessor()
        report = assessor.assess_graph(graph)
        assert report.entity_count == 2
        assert report.relation_count == 1
        assert report.isolated_entities == 0

    def test_detect_anomalies(self):
        graph = KnowledgeGraph()
        graph.add_entity(Entity(id="a", name="A", entity_type=EntityType.CUSTOM))
        graph.add_relation(Relation(id="r1", source_id="a", target_id="a",
                                    relation_type=RelationType.RELATED_TO))
        assessor = QualityAssessor()
        anomalies = assessor.detect_anomalies(graph)
        assert len(anomalies) >= 1