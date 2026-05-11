from typing import Any, Dict

from app.engine.quality.interfaces import Fixer, QualityIssue


class TimelinessFixer(Fixer):
    fixer_name = "timeliness"

    def __init__(self, store):
        self._store = store

    def can_fix(self, issue: QualityIssue) -> bool:
        return issue.dimension == "timeliness" and issue.auto_fixable and "已废止" in issue.description

    def fix(self, issue: QualityIssue) -> Dict[str, Any]:
        entry = self._store.get_entry(issue.entry_id)
        if not entry:
            return {"success": False, "error": "条目不存在"}
        self._store.update_entry(issue.entry_id, {
            "metadata": {
                **(entry.get("metadata", {}) or {}),
                "status": "废止",
                "abolition_note": issue.description,
            }
        })
        return {"success": True, "entry_id": issue.entry_id}

    def dry_run(self, issue: QualityIssue) -> Dict[str, Any]:
        return {"success": True, "entry_id": issue.entry_id,
                "preview": f"将标记为废止状态"}