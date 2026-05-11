from typing import Any, Dict, List

from app.engine.quality.base import BaseChecker
from app.engine.quality.interfaces import QualityIssue


TRUNCATION_MARKERS = ["[截断]", "[未完整读取]", "[truncated]", "[OCR失败]", "[图片文件:", "[Word文件:", "[PDF文件:", "[Excel文件:", "[PowerPoint文件:"]


class CompletenessChecker(BaseChecker):
    dimension = "completeness"

    def __init__(self, min_content_length: int = 20):
        self._min_content_length = min_content_length

    def check_single(self, entry: Dict[str, Any]) -> List[QualityIssue]:
        issues = []
        eid = entry.get("id", "unknown")
        title = entry.get("title", "")
        content = entry.get("content", "")

        if self._is_empty(title):
            issues.append(self._issue(eid, "title", "标题为空或仅含空白字符", "critical"))

        if self._is_empty(content):
            issues.append(self._issue(eid, "content", "内容为空或仅含空白字符", "critical"))
        elif len(content.strip()) < self._min_content_length:
            issues.append(self._issue(eid, "content",
                f"内容过短（{len(content.strip())}字符 < {self._min_content_length}）", "medium"))

        if self._is_empty(entry.get("category", "")):
            issues.append(self._issue(eid, "category", "分类缺失", "high"))

        keywords = entry.get("keywords", [])
        if isinstance(keywords, str):
            keywords = []
        if len(keywords) == 0:
            issues.append(self._issue(eid, "keywords", "关键词缺失",
                suggestion="可从内容中自动提取关键词", auto_fixable=True))

        tags = entry.get("tags", [])
        if isinstance(tags, str):
            tags = []
        if len(tags) == 0:
            issues.append(self._issue(eid, "tags", "标签缺失", "low"))

        for marker in TRUNCATION_MARKERS:
            if content.strip().startswith(marker) or content.strip().endswith(marker):
                issues.append(self._issue(eid, "content", f"内容存在截断标记: {marker}", "high"))
                break

        return issues