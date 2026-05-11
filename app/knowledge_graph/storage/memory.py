import threading
from collections import deque
from typing import Dict, List, Any, Optional
from app.knowledge_graph.models import Entity, Relation
from app.knowledge_graph.storage.base import StorageBackend


class InMemoryBackend(StorageBackend):
    backend_name = "memory"

    def __init__(self):
        self._entities: Dict[str, Entity] = {}
        self._relations: Dict[str, Relation] = {}
        self._lock = threading.Lock()

    def add_entity(self, entity: Entity) -> bool:
        with self._lock:
            if entity.id in self._entities:
                return False
            self._entities[entity.id] = entity
            return True

    def add_entities_batch(self, entities: List[Entity]) -> int:
        count = 0
        for e in entities:
            if self.add_entity(e):
                count += 1
        return count

    def get_entity(self, entity_id: str) -> Optional[Entity]:
        return self._entities.get(entity_id)

    def find_entities(self, name: str = None, entity_type: str = None) -> List[Entity]:
        results = []
        for e in self._entities.values():
            if name and name.lower() not in e.name.lower():
                continue
            if entity_type:
                et = e.entity_type.value if hasattr(e.entity_type, 'value') else e.entity_type
                if entity_type != et:
                    continue
            results.append(e)
        return results

    def delete_entity(self, entity_id: str) -> bool:
        with self._lock:
            if entity_id not in self._entities:
                return False
            del self._entities[entity_id]
            rels_to_delete = [
                rid for rid, r in self._relations.items()
                if r.source_id == entity_id or r.target_id == entity_id
            ]
            for rid in rels_to_delete:
                del self._relations[rid]
            return True

    def add_relation(self, relation: Relation) -> bool:
        with self._lock:
            if relation.id in self._relations:
                return False
            if relation.source_id not in self._entities or relation.target_id not in self._entities:
                return False
            self._relations[relation.id] = relation
            return True

    def add_relations_batch(self, relations: List[Relation]) -> int:
        count = 0
        for r in relations:
            if self.add_relation(r):
                count += 1
        return count

    def get_relations(self, entity_id: str, direction: str = "both") -> List[Relation]:
        results = []
        for r in self._relations.values():
            if direction in ("both", "outgoing") and r.source_id == entity_id:
                results.append(r)
            elif direction in ("both", "incoming") and r.target_id == entity_id:
                results.append(r)
        return results

    def find_path(self, source_id: str, target_id: str, max_depth: int) -> List[List[str]]:
        if source_id not in self._entities or target_id not in self._entities:
            return []
        paths = []
        queue = deque([(source_id, [source_id])])
        visited = {source_id}
        while queue:
            current, path = queue.popleft()
            if len(path) > max_depth + 1:
                continue
            if current == target_id:
                paths.append(path)
                continue
            for r in self._relations.values():
                neighbor = None
                if r.source_id == current and r.target_id not in visited:
                    neighbor = r.target_id
                elif r.target_id == current and r.source_id not in visited:
                    neighbor = r.source_id
                if neighbor and neighbor in self._entities:
                    visited.add(neighbor)
                    queue.append((neighbor, path + [neighbor]))
        return paths

    def count(self) -> Dict[str, int]:
        return {"entities": len(self._entities), "relations": len(self._relations)}

    def clear(self):
        with self._lock:
            self._entities.clear()
            self._relations.clear()

    def export_all(self) -> Dict[str, Any]:
        return {
            "entities": [e.to_dict() for e in self._entities.values()],
            "relations": [r.to_dict() for r in self._relations.values()],
        }

    def import_all(self, data: Dict[str, Any]):
        for e_data in data.get("entities", []):
            e = Entity(
                id=e_data["id"], name=e_data["name"],
                entity_type=e_data.get("entity_type", e_data.get("type", "自定义")),
                properties=e_data.get("properties", {}),
                aliases=e_data.get("aliases", []),
                labels=e_data.get("labels", []),
                confidence=e_data.get("confidence", 1.0),
                source=e_data.get("source", "import"),
                frequency=e_data.get("frequency", 1),
            )
            self.add_entity(e)
        for r_data in data.get("relations", []):
            r = Relation(
                id=r_data["id"],
                source_id=r_data["source_id"],
                target_id=r_data["target_id"],
                relation_type=r_data.get("relation_type", r_data.get("type", "相关")),
                properties=r_data.get("properties", {}),
                confidence=r_data.get("confidence", 1.0),
                source=r_data.get("source", "import"),
                bidirectional=r_data.get("bidirectional", False),
                strength=r_data.get("strength", 1.0),
            )
            self.add_relation(r)