from typing import Any, Dict, List, Set

from app.engine.quality.base import BaseChecker
from app.engine.quality.interfaces import QualityIssue


VALID_RELATION_TYPES = {"references", "related_to", "supersedes", "derived_from", "conflicts_with", "supplements"}


class RelationChecker(BaseChecker):
    dimension = "relation"

    def __init__(self, store):
        self._store = store

    def check(self, entries: List[Dict[str, Any]]) -> List[QualityIssue]:
        issues = []
        relations = self._store.get_all_relations()
        active_ids: Set[str] = {e["id"] for e in entries if e.get("id")}

        seen = set()
        for rel in relations:
            rel_id = rel.get("id", 0)
            source = rel.get("source_id", "")
            target = rel.get("target_id", "")
            rtype = rel.get("relation_type", "")

            if source == target:
                issues.append(self._issue(source, "relation",
                    f"自引用关系 (relation_id={rel_id})", "medium",
                    auto_fixable=True))
                continue

            if source and source not in active_ids:
                issues.append(self._issue(source, "relation",
                    f"孤儿引用: source_id={source} 指向不存在条目", "critical",
                    suggestion=f"删除关系 {rel_id}", auto_fixable=True))

            if target and target not in active_ids:
                issues.append(self._issue(target, "relation",
                    f"孤儿引用: target_id={target} 指向不存在条目", "critical",
                    suggestion=f"删除关系 {rel_id}", auto_fixable=True))

            key = (source, target, rtype)
            if key in seen:
                issues.append(self._issue(source, "relation",
                    f"重复关系: ({source}, {target}, {rtype})", "low",
                    auto_fixable=True))
            seen.add(key)

            if rtype and rtype not in VALID_RELATION_TYPES:
                issues.append(self._issue(source, "relation",
                    f"无效关系类型: {rtype}", "medium"))

        return issues

    def check_single(self, entry: Dict[str, Any]) -> List[QualityIssue]:
        return []