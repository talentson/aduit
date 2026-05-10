from typing import List
from app.services.extraction.base import Entity


class EntityMerger:
    def __init__(self, overlap_threshold: float = 0.5):
        self._overlap_threshold = overlap_threshold

    def merge(self, entities: List[Entity]) -> List[Entity]:
        if not entities:
            return []
        deduped = self._deduplicate_by_position(entities)
        sorted_entities = sorted(deduped, key=lambda e: (e.start, -e.confidence))
        return sorted_entities

    def _deduplicate_by_position(self, entities: List[Entity]) -> List[Entity]:
        groups = {}
        for entity in entities:
            key = f"{entity.start}-{entity.end}"
            if key not in groups or entity.confidence > groups[key].confidence:
                groups[key] = entity
        return list(groups.values())

    def _overlap(self, a: Entity, b: Entity) -> float:
        if a.end <= b.start or b.end <= a.start:
            return 0.0
        overlap_len = min(a.end, b.end) - max(a.start, b.start)
        total_len = max(a.end, b.end) - min(a.start, b.start)
        return overlap_len / total_len if total_len > 0 else 0.0