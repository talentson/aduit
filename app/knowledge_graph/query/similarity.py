from app.knowledge_graph.models import Entity, KnowledgeGraph


class SimilarityCalculator:
    @staticmethod
    def jaccard(entity1: Entity, entity2: Entity) -> float:
        tags1 = set(entity1.labels)
        tags2 = set(entity2.labels)
        if not tags1 or not tags2:
            return 0.0
        intersection = tags1 & tags2
        union = tags1 | tags2
        return len(intersection) / len(union) if union else 0.0

    @staticmethod
    def structural(entity1_id: str, entity2_id: str, graph: KnowledgeGraph) -> float:
        neighbors1 = set()
        neighbors2 = set()
        for r in graph.relations.values():
            if r.source_id == entity1_id:
                neighbors1.add(r.target_id)
            elif r.target_id == entity1_id:
                neighbors1.add(r.source_id)
            if r.source_id == entity2_id:
                neighbors2.add(r.target_id)
            elif r.target_id == entity2_id:
                neighbors2.add(r.source_id)
        intersection = neighbors1 & neighbors2
        total = len(neighbors1 | neighbors2)
        return len(intersection) / max(total, 1)