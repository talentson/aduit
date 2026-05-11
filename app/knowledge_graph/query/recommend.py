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
            jaccard_score = self.similarity.jaccard(source, other)
            score += jaccard_score * 0.5
            structural_score = self.similarity.structural(entity_id, other_id, self.graph)
            score += structural_score * 0.3
            if score > 0:
                candidates.append((other, score))
        candidates.sort(key=lambda x: x[1], reverse=True)
        return candidates[:top_k]