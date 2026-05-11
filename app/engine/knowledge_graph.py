import warnings
warnings.warn("app.engine.knowledge_graph is DEPRECATED, use app.knowledge_graph instead", DeprecationWarning, stacklevel=2)
from collections import deque
from typing import Any, Dict, List, Optional

from app.core.logger import logger
from app.engine.knowledge_store import KnowledgeStore


class KnowledgeGraph:
    def __init__(self, store: KnowledgeStore):
        self._store = store

    def build_graph(self) -> Dict[str, Any]:
        entries = self._store.get_active_entries()
        nodes = []
        for e in entries:
            nodes.append({
                "id": e["id"],
                "name": e.get("title", ""),
                "type": e.get("category", "unknown"),
                "properties": {
                    "category": e.get("category", ""),
                    "subcategory": e.get("subcategory", ""),
                    "tags": e.get("tags", []),
                },
                "labels": [e.get("category", "unknown")],
            })

        relations = self._store.get_all_relations()
        links = []
        for r in relations:
            links.append({
                "source": r.get("source_id", ""),
                "target": r.get("target_id", ""),
                "type": r.get("relation_type", "references"),
                "strength": r.get("strength", 1.0),
            })

        return {"nodes": nodes, "links": links}

    def get_related(
        self,
        entry_id: str,
        relation_types: Optional[List[str]] = None,
        depth: int = 1,
    ) -> List[Dict[str, Any]]:
        visited = {entry_id}
        queue = deque([(entry_id, 0)])
        results = []

        while queue:
            current_id, current_depth = queue.popleft()
            if current_depth >= depth:
                continue

            relations = self._store.get_relations(current_id, direction="both")
            for rel in relations:
                if relation_types and rel.get("relation_type") not in relation_types:
                    continue
                neighbor_id = (
                    rel["target_id"]
                    if rel["source_id"] == current_id
                    else rel["source_id"]
                )
                if neighbor_id in visited:
                    continue
                visited.add(neighbor_id)

                entry = self._store.get_entry(neighbor_id)
                if entry:
                    entry["_relation_type"] = rel.get("relation_type", "")
                    entry["_relation_strength"] = rel.get("strength", 1.0)
                    entry["_depth"] = current_depth + 1
                    results.append(entry)

                if current_depth + 1 < depth:
                    queue.append((neighbor_id, current_depth + 1))

        return results

    def recommend(self, entry_id: str, top_k: int = 5) -> List[Dict[str, Any]]:
        source_entry = self._store.get_entry(entry_id)
        if not source_entry:
            return []

        source_tags = set(source_entry.get("tags", []))
        source_category = source_entry.get("category", "")

        related = self.get_related(entry_id, depth=2)
        direct_ids = {r["id"] for r in related}
        direct_ids.add(entry_id)

        all_entries = self._store.get_active_entries()
        candidates = []
        for e in all_entries:
            if e["id"] in direct_ids:
                continue
            score = 0.0
            if e.get("category") == source_category:
                score += 0.3
            entry_tags = set(e.get("tags", []))
            common = source_tags & entry_tags
            if common:
                score += len(common) * 0.15
            if score > 0:
                candidates.append({**e, "_rec_score": score})

        candidates.sort(key=lambda x: x.get("_rec_score", 0), reverse=True)
        return candidates[:top_k]

    def find_path(
        self, source_id: str, target_id: str, max_depth: int = 4
    ) -> List[Dict[str, Any]]:
        if source_id == target_id:
            return [self._store.get_entry(source_id)]

        queue = deque([(source_id, [source_id])])
        visited = {source_id}

        while queue:
            current_id, path = queue.popleft()
            if len(path) > max_depth:
                continue

            relations = self._store.get_relations(current_id, direction="both")
            for rel in relations:
                neighbor_id = (
                    rel["target_id"]
                    if rel["source_id"] == current_id
                    else rel["source_id"]
                )
                if neighbor_id in visited:
                    continue
                new_path = path + [neighbor_id]
                if neighbor_id == target_id:
                    return [self._store.get_entry(pid) for pid in new_path]
                visited.add(neighbor_id)
                queue.append((neighbor_id, new_path))

        return []

    def suggest_relations(self, threshold: float = 0.6) -> List[Dict[str, Any]]:
        entries = self._store.get_active_entries()
        suggestions = []
        for i, e1 in enumerate(entries):
            tags1 = set(e1.get("tags", []))
            for e2 in entries[i + 1:]:
                if e1["id"] == e2["id"]:
                    continue
                tags2 = set(e2.get("tags", []))
                common = tags1 & tags2
                if not common:
                    continue
                total = tags1 | tags2
                jaccard = len(common) / len(total) if total else 0
                if jaccard >= threshold:
                    existing = self._store.get_relations(e1["id"], direction="both")
                    existing_pairs = {
                        (r.get("source_id"), r.get("target_id")) for r in existing
                    } | {
                        (r.get("target_id"), r.get("source_id")) for r in existing
                    }
                    if (e1["id"], e2["id"]) not in existing_pairs:
                        suggestions.append({
                            "source_id": e1["id"],
                            "target_id": e2["id"],
                            "source_title": e1.get("title", ""),
                            "target_title": e2.get("title", ""),
                            "suggested_type": "similar",
                            "confidence": jaccard,
                            "common_tags": list(common),
                        })
        suggestions.sort(key=lambda x: x.get("confidence", 0), reverse=True)
        return suggestions[:50]
