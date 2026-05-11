from typing import Any, Dict, List

from app.engine.quality.interfaces import QualityChecker, QualityIssue


class BaseChecker(QualityChecker):
    dimension: str = "base"

    def check(self, entries: List[Dict[str, Any]]) -> List[QualityIssue]:
        issues = []
        for entry in entries:
            issues.extend(self.check_single(entry))
        return issues

    def _issue(self, entry_id: str, field: str, description: str,
               severity: str = "medium", suggestion: str = "",
               auto_fixable: bool = False) -> QualityIssue:
        return QualityIssue(
            dimension=self.dimension,
            severity=severity,
            entry_id=entry_id,
            field=field,
            description=description,
            suggestion=suggestion,
            auto_fixable=auto_fixable,
        )

    def _is_empty(self, value: Any) -> bool:
        if value is None:
            return True
        if isinstance(value, str):
            return not value.strip()
        if isinstance(value, (list, dict)):
            return len(value) == 0
        return False