import re
from typing import Any, Dict

from app.engine.quality.interfaces import Fixer, QualityIssue


class DedupFixer(Fixer):
    fixer_name = "dedup"

    def __init__(self, store):
        self._store = store

    def can_fix(self, issue: QualityIssue) -> bool:
        return issue.dimension == "usability" and "近似重复" in issue.description

    def fix(self, issue: QualityIssue) -> Dict[str, Any]:
        target_id = None
        m = re.search(r"条目 (\S+) ", issue.description)
        if m:
            target_id = m.group(1)

        entry = self._store.get_entry(issue.entry_id)
        if not entry:
            return {"success": False, "error": "条目不存在"}

        meta = entry.get("metadata", {}) or {}
        meta["duplicate_of"] = target_id
        meta["duplicate_note"] = "自动检测近似重复"
        self._store.update_entry(issue.entry_id, {"metadata": meta})
        return {"success": True, "entry_id": issue.entry_id,
                "marked_duplicate_of": target_id}

    def dry_run(self, issue: QualityIssue) -> Dict[str, Any]:
        return {"success": True, "preview": "将在metadata中标记重复关系"}