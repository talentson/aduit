import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.engine.quality.base import BaseChecker
from app.engine.quality.interfaces import QualityIssue


REGULATION_NUMBER_PATTERN = re.compile(
    r'[〔\(（]\d{4}[〕\)）]\d+号|'
    r'(?:第[\u4e00-\u9fa5]+届|'
    r'(?:国务院|财政部|审计署|发改委|住建部).*?第\d+号)'
)

ENCODING_ANOMALY_PATTERNS = [
    (re.compile(r'\ufffd+'), "检测到Unicode替换字符(\\ufffd)，可能存在编码转换异常"),
    (re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]'), "检测到控制字符，可能存在编码异常"),
    (re.compile(r'Ã{2,}|â{2,}'), "检测到UTF-8被误解释为Latin-1的乱码特征"),
]


class AccuracyChecker(BaseChecker):
    dimension = "accuracy"

    def __init__(self, llm_client=None, llm_sample_rate: float = 0.1):
        self._llm = llm_client
        self._llm_sample_rate = llm_sample_rate

    def check_single(self, entry: Dict[str, Any]) -> List[QualityIssue]:
        issues = []
        eid = entry.get("id", "unknown")
        content = entry.get("content", "")
        title = entry.get("title", "")

        issues.extend(self._check_encoding(eid, content))
        issues.extend(self._check_encoding(eid, title))

        reg_num = entry.get("regulation_number", "")
        if reg_num and not REGULATION_NUMBER_PATTERN.search(reg_num):
            issues.append(self._issue(eid, "regulation_number",
                f"法规编号格式异常: {reg_num}", "medium"))

        effective_date = entry.get("effective_date")
        issue_date = entry.get("issue_date")
        if effective_date and issue_date:
            try:
                eff = self._parse_date(effective_date)
                iss = self._parse_date(issue_date)
                if eff and iss and eff < iss:
                    issues.append(self._issue(eid, "effective_date",
                        f"生效日期({effective_date})早于发布日期({issue_date})", "high"))
            except (ValueError, TypeError):
                pass

        return issues

    def _check_encoding(self, eid: str, text: str) -> List[QualityIssue]:
        issues = []
        for pattern, desc in ENCODING_ANOMALY_PATTERNS:
            if pattern.search(text):
                issues.append(self._issue(eid, "content",
                    desc, "critical"))
                break
        return issues

    def _parse_date(self, value: Any) -> Optional[datetime]:
        if value is None:
            return None
        if isinstance(value, datetime):
            return value
        if isinstance(value, str):
            value = value.strip()
            for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%Y/%m/%d"):
                try:
                    return datetime.strptime(value, fmt)
                except ValueError:
                    continue
        return None