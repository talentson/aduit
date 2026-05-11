from typing import Any, Dict

from app.engine.quality.interfaces import Fixer, QualityIssue


class RelationFixer(Fixer):
    fixer_name = "relation"

    def __init__(self, store):
        self._store = store

    def can_fix(self, issue: QualityIssue) -> bool:
        return issue.dimension == "relation" and issue.auto_fixable

    def fix(self, issue: QualityIssue) -> Dict[str, Any]:
        return self._clean_relations()

    def dry_run(self, issue: QualityIssue) -> Dict[str, Any]:
        return {"success": True, "preview": "将清理孤儿引用、自引用和重复关系"}

    def _clean_relations(self) -> Dict[str, Any]:
        relations = self._store.get_all_relations()
        active_entries = {e["id"] for e in self._store.get_active_entries()}
        deleted = 0
        seen = set()

        for rel in relations:
            rel_id = rel.get("id", 0)
            source = rel.get("source_id", "")
            target = rel.get("target_id", "")

            should_delete = False
            if source == target:
                should_delete = True
            elif source and source not in active_entries:
                should_delete = True
            elif target and target not in active_entries:
                should_delete = True
            else:
                key = (source, target, rel.get("relation_type", ""))
                if key in seen:
                    should_delete = True
                seen.add(key)

            if should_delete:
                self._store.delete_relation(rel_id)
                deleted += 1

        return {"success": True, "deleted_relations": deleted}