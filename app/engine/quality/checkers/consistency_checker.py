from typing import Any, Dict, List

from app.engine.quality.base import BaseChecker
from app.engine.quality.interfaces import QualityIssue


class ConsistencyChecker(BaseChecker):
    dimension = "consistency"

    def __init__(self, llm_client=None):
        self._llm = llm_client

    def check(self, entries: List[Dict[str, Any]]) -> List[QualityIssue]:
        issues = []
        by_reg_num: Dict[str, List[Dict]] = {}
        for entry in entries:
            issues.extend(self.check_single(entry))
            reg_num = entry.get("regulation_number", "")
            if reg_num:
                by_reg_num.setdefault(reg_num, []).append(entry)

        for reg_num, group in by_reg_num.items():
            if len(group) >= 2:
                unique_contents = {e.get("content", "")[:200] for e in group}
                if len(unique_contents) > 1:
                    for e in group:
                        issues.append(self._issue(e.get("id", "unknown"), "content",
                            f"法规编号 {reg_num} 的条目之间存在内容差异，可能不一致", "high"))

        return issues

    def check_single(self, entry: Dict[str, Any]) -> List[QualityIssue]:
        issues = []
        eid = entry.get("id", "unknown")
        version = entry.get("version", 1)

        tags = entry.get("tags", [])
        keywords = entry.get("keywords", [])
        content = entry.get("content", "")
        if isinstance(tags, str):
            tags = []
        if isinstance(keywords, str):
            keywords = []

        content_lower = content.lower()
        for tag in tags:
            if isinstance(tag, str) and tag.lower() not in content_lower:
                issues.append(self._issue(eid, "tags",
                    f"标签 '{tag}' 在内容中未出现", "medium"))

        for kw in keywords:
            if isinstance(kw, str) and kw.lower() not in content_lower:
                issues.append(self._issue(eid, "keywords",
                    f"关键词 '{kw}' 在内容中未出现", "medium"))

        if version > 1:
            if entry.get("updated_at") == entry.get("created_at"):
                issues.append(self._issue(eid, "version",
                    f"版本号为{version}但updated_at等于created_at，版本记录可能不完整", "low"))

        return issues