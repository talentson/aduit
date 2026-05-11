import json
import os
import shutil
import threading
from typing import Dict, List, Any, Optional
from app.knowledge_graph.models import Entity, Relation
from app.knowledge_graph.storage.base import StorageBackend


class JSONFileBackend(StorageBackend):
    backend_name = "json_file"

    def __init__(self, file_path: str = "data/knowledge_graph.json"):
        self.file_path = file_path
        self._lock = threading.Lock()
        self._dirty = False
        self._entities: Dict[str, Entity] = {}
        self._relations: Dict[str, Relation] = {}
        self._load()

    def _try_load_legacy(self) -> Optional[Dict[str, Any]]:
        if not os.path.exists(self.file_path):
            legacy_paths = ["data/knowledge_graph.json", "data/unified_knowledge_graph.json"]
            for lp in legacy_paths:
                if os.path.exists(lp):
                    return self._load_file(lp)
            return None
        return self._load_file(self.file_path)

    def _load_file(self, path: str) -> Optional[Dict[str, Any]]:
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            entities = data.get("entities", data.get("nodes", []))
            relations = data.get("relations", data.get("edges", []))
            return {"entities": entities, "relations": relations}
        except Exception:
            return None

    def _load(self):
        data = self._try_load_legacy()
        if data is None:
            return
        try:
            for e_data in data.get("entities", []):
                e = Entity(
                    id=e_data["id"], name=e_data["name"],
                    entity_type=e_data.get("entity_type", e_data.get("type", "自定义")),
                    properties=e_data.get("properties", {}),
                    aliases=e_data.get("aliases", []),
                    labels=e_data.get("labels", []),
                    confidence=e_data.get("confidence", 1.0),
                    source=e_data.get("source", "file"),
                    frequency=e_data.get("frequency", 1),
                    created_at=e_data.get("created_at", ""),
                    updated_at=e_data.get("updated_at", ""),
                )
                self._entities[e.id] = e
            for r_data in data.get("relations", []):
                r = Relation(
                    id=r_data["id"],
                    source_id=r_data["source_id"],
                    target_id=r_data["target_id"],
                    relation_type=r_data.get("relation_type", r_data.get("type", "相关")),
                    properties=r_data.get("properties", {}),
                    confidence=r_data.get("confidence", 1.0),
                    source=r_data.get("source", "file"),
                    bidirectional=r_data.get("bidirectional", False),
                    strength=r_data.get("strength", 1.0),
                    context=r_data.get("context"),
                )
                self._relations[r.id] = r
        except Exception:
            pass

    def _save(self):
        if not self._dirty:
            return
        try:
            os.makedirs(os.path.dirname(self.file_path), exist_ok=True)
            if os.path.exists(self.file_path):
                shutil.copy(self.file_path, self.file_path + ".bak")
            data = {
                "entities": [e.to_dict() for e in self._entities.values()],
                "relations": [r.to_dict() for r in self._relations.values()],
            }
            with open(self.file_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            self._dirty = False
        except Exception:
            pass

    def add_entity(self, entity: Entity) -> bool:
        with self._lock:
            if entity.id in self._entities:
                return False
            self._entities[entity.id] = entity
            self._dirty = True
            self._save()
            return True

    def add_entities_batch(self, entities: List[Entity]) -> int:
        count = 0
        with self._lock:
            for e in entities:
                if e.id not in self._entities:
                    self._entities[e.id] = e
                    count += 1
            if count > 0:
                self._dirty = True
                self._save()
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
            rels_to_delete = [rid for rid, r in self._relations.items()
                            if r.source_id == entity_id or r.target_id == entity_id]
            for rid in rels_to_delete:
                del self._relations[rid]
            self._dirty = True
            self._save()
            return True

    def add_relation(self, relation: Relation) -> bool:
        with self._lock:
            if relation.id in self._relations:
                return False
            if relation.source_id not in self._entities or relation.target_id not in self._entities:
                return False
            self._relations[relation.id] = relation
            self._dirty = True
            self._save()
            return True

    def add_relations_batch(self, relations: List[Relation]) -> int:
        count = 0
        with self._lock:
            for r in relations:
                if r.id not in self._relations and r.source_id in self._entities and r.target_id in self._entities:
                    self._relations[r.id] = r
                    count += 1
            if count > 0:
                self._dirty = True
                self._save()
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
        from collections import deque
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
            self._dirty = True
            self._save()

    def export_all(self) -> Dict[str, Any]:
        return {
            "entities": [e.to_dict() for e in self._entities.values()],
            "relations": [r.to_dict() for r in self._relations.values()],
        }

    def import_all(self, data: Dict[str, Any]):
        with self._lock:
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
                self._entities[e.id] = e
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
                self._relations[r.id] = r
            if data.get("entities") or data.get("relations"):
                self._dirty = True
                self._save()