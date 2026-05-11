import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List

from app.engine.quality.base import BaseChecker
from app.engine.quality.interfaces import QualityIssue


class TimelinessChecker(BaseChecker):
    dimension = "timeliness"

    def __init__(self, abolished_path: Path = Path("app/data/abolished_regulations.json"),
                 stale_days: int = 365):
        self._abolished_path = abolished_path
        self._stale_days = stale_days
        self._abolished = self._load_abolished()

    def _load_abolished(self) -> Dict[str, str]:
        if self._abolished_path.exists():
            with open(self._abolished_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return {item["title"]: item.get("replacement", "") for item in data}
        return {}

    def check_single(self, entry: Dict[str, Any]) -> List[QualityIssue]:
        issues = []
        eid = entry.get("id", "unknown")
        title = entry.get("title", "")
        category = entry.get("category", "")
        updated_at = entry.get("updated_at", "")
        version = entry.get("version", 1)
        created_at = entry.get("created_at", "")

        if category in ("法规条文", "法规") and title in self._abolished:
            issues.append(self._issue(eid, "status",
                f"法规已废止: {title}",
                "critical",
                suggestion=f"标记为废止状态" + (f"，替代法规: {self._abolished[title]}" if self._abolished[title] else ""),
                auto_fixable=True))

        if updated_at:
            try:
                dt = datetime.strptime(updated_at[:10], "%Y-%m-%d")
                if datetime.now() - dt > timedelta(days=self._stale_days):
                    issues.append(self._issue(eid, "updated_at",
                        f"内容超过{self._stale_days}天未更新", "medium"))
            except (ValueError, IndexError):
                pass

        if version <= 1 and updated_at != created_at and updated_at and created_at:
            issues.append(self._issue(eid, "version",
                "updated_at与created_at不同但version仍为1，可能存在未记录的版本变更", "low"))

        return issues