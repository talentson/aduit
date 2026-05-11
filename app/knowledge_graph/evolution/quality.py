from dataclasses import dataclass
from typing import List
from app.knowledge_graph.models import KnowledgeGraph, Relation


@dataclass
class QualityReport:
    entity_count: int
    relation_count: int
    isolated_entities: int
    low_confidence_entities: int
    overall_score: float


class QualityAssessor:
    def assess_graph(self, graph: KnowledgeGraph) -> QualityReport:
        entity_count = len(graph.entities)
        relation_count = len(graph.relations)

        connected = set()
        for r in graph.relations.values():
            connected.add(r.source_id)
            connected.add(r.target_id)
        isolated = sum(1 for eid in graph.entities if eid not in connected)

        low_conf = sum(1 for e in graph.entities.values() if e.confidence < 0.5)

        coverage = 0.0 if entity_count == 0 else (entity_count - isolated) / entity_count
        conf_score = 1.0 if entity_count == 0 else 1.0 - (low_conf / entity_count)
        overall = (coverage + conf_score) / 2

        return QualityReport(
            entity_count=entity_count,
            relation_count=relation_count,
            isolated_entities=isolated,
            low_confidence_entities=low_conf,
            overall_score=overall,
        )

    def detect_anomalies(self, graph: KnowledgeGraph) -> List[str]:
        anomalies = []
        for r in graph.relations.values():
            if r.source_id == r.target_id:
                anomalies.append(f"自环关系: {r.id}")
        return anomalies