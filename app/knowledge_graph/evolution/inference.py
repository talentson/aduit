from typing import List
from app.knowledge_graph.models import Relation, RelationType, KnowledgeGraph

class RelationInferenceEngine:
    RULES = [
        {"name": "transitivity_is_a", "confidence_factor": 0.9},
        {"name": "symmetry_similar", "confidence_factor": 1.0},
        {"name": "composition_regulates", "confidence_factor": 0.7},
        {"name": "fund_flow_transitive", "confidence_factor": 0.75},
    ]

    def infer(self, graph: KnowledgeGraph) -> List[Relation]:
        new_relations = []
        for rule in self.RULES:
            results = self._apply_rule(graph, rule)
            new_relations.extend(results)
        return new_relations

    def _apply_rule(self, graph: KnowledgeGraph, rule: dict) -> List[Relation]:
        results = []
        name = rule["name"]
        factor = rule["confidence_factor"]
        if name == "transitivity_is_a":
            for r1 in graph.relations.values():
                for r2 in graph.relations.values():
                    if r1.relation_type != RelationType.IS_A or r2.relation_type != RelationType.IS_A:
                        continue
                    if r1.target_id == r2.source_id and r1.source_id != r2.target_id:
                        rid = Relation.generate_id(r1.source_id, r2.target_id, "是一种")
                        results.append(Relation(
                            id=rid + "_inferred",
                            source_id=r1.source_id, target_id=r2.target_id,
                            relation_type=RelationType.IS_A,
                            confidence=r1.confidence * r2.confidence * factor,
                            source="inference",
                        ))
        elif name == "symmetry_similar":
            for r in graph.relations.values():
                if r.relation_type != RelationType.SIMILAR_TO:
                    continue
                if r.bidirectional:
                    continue
                rid = Relation.generate_id(r.target_id, r.source_id, "相似")
                results.append(Relation(
                    id=rid + "_inferred",
                    source_id=r.target_id, target_id=r.source_id,
                    relation_type=RelationType.SIMILAR_TO,
                    confidence=r.confidence * factor,
                    source="inference", bidirectional=True,
                ))
        elif name == "composition_regulates":
            for r1 in graph.relations.values():
                for r2 in graph.relations.values():
                    if r1.relation_type != RelationType.VIOLATES or r2.relation_type != RelationType.BASED_ON:
                        continue
                    if r1.target_id == r2.source_id and r1.source_id != r2.target_id:
                        rid = Relation.generate_id(r1.source_id, r2.target_id, "违反")
                        results.append(Relation(
                            id=rid + "_inferred",
                            source_id=r1.source_id, target_id=r2.target_id,
                            relation_type=RelationType.VIOLATES,
                            confidence=r1.confidence * r2.confidence * factor,
                            source="inference",
                        ))
        elif name == "fund_flow_transitive":
            for r1 in graph.relations.values():
                for r2 in graph.relations.values():
                    if r1.relation_type != RelationType.FUND_FLOW or r2.relation_type != RelationType.FUND_FLOW:
                        continue
                    if r1.target_id == r2.source_id and r1.source_id != r2.target_id:
                        rid = Relation.generate_id(r1.source_id, r2.target_id, "资金流向")
                        results.append(Relation(
                            id=rid + "_inferred",
                            source_id=r1.source_id, target_id=r2.target_id,
                            relation_type=RelationType.FUND_FLOW,
                            confidence=r1.confidence * r2.confidence * factor,
                            source="inference",
                        ))
        return results