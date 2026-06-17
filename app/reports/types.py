"""报告数据类型 - Round 42 增强。

统一的报告数据模型,与具体渲染格式解耦。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any


class Severity(str, Enum):
    """严重等级。"""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class RiskLevel(str, Enum):
    """项目整体风险等级。"""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    MINIMAL = "minimal"


@dataclass
class Finding:
    """单个审计发现/证据条目。"""

    id: str
    issue: str
    regulation_basis: str = ""
    amount: float = 0.0
    severity: Severity = Severity.MEDIUM
    status: str = "pending"
    created_at: str = ""
    category: str = ""
    source: str = ""
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "issue": self.issue,
            "regulation_basis": self.regulation_basis,
            "amount": self.amount,
            "severity": self.severity.value,
            "status": self.status,
            "created_at": self.created_at,
            "category": self.category,
            "source": self.source,
        }


@dataclass
class ReportSection:
    """报告章节。"""

    title: str
    content: str = ""
    level: int = 1  # 1-6 (Markdown heading level)
    findings: list[Finding] = field(default_factory=list)
    subsections: list["ReportSection"] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    def add_subsection(self, section: "ReportSection") -> None:
        self.subsections.append(section)

    def add_finding(self, finding: Finding) -> None:
        self.findings.append(finding)

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "content": self.content,
            "level": self.level,
            "findings": [f.to_dict() for f in self.findings],
            "subsections": [s.to_dict() for s in self.subsections],
            "metadata": self.metadata,
        }


@dataclass
class Report:
    """完整报告。"""

    title: str
    project_id: str = ""
    project_name: str = ""
    audited_unit: str = ""
    audit_period: str = ""
    audit_type: str = "standard"
    sections: list[ReportSection] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    risk_level: RiskLevel = RiskLevel.LOW
    total_amount: float = 0.0
    summary: str = ""
    recommendations: list[str] = field(default_factory=list)
    generated_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    metadata: dict = field(default_factory=dict)

    def add_section(self, section: ReportSection) -> None:
        self.sections.append(section)

    def add_finding(self, finding: Finding) -> None:
        self.findings.append(finding)

    def findings_by_severity(self) -> dict[str, list[Finding]]:
        """按严重等级分组。"""
        result: dict[str, list[Finding]] = {s.value: [] for s in Severity}
        for f in self.findings:
            result[f.severity.value].append(f)
        return result

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "project_id": self.project_id,
            "project_name": self.project_name,
            "audited_unit": self.audited_unit,
            "audit_period": self.audit_period,
            "audit_type": self.audit_type,
            "sections": [s.to_dict() for s in self.sections],
            "findings": [f.to_dict() for f in self.findings],
            "risk_level": self.risk_level.value,
            "total_amount": self.total_amount,
            "summary": self.summary,
            "recommendations": self.recommendations,
            "generated_at": self.generated_at,
            "metadata": self.metadata,
        }


# ─── 类型转换工具 ───
def finding_from_evidence(evidence: Any) -> Finding:
    """从 ORM 证据对象构造 Finding。"""
    issue = getattr(evidence, "issue", "")
    regulation = getattr(evidence, "regulation_basis", "") or ""
    amount = float(getattr(evidence, "amount", 0) or 0)
    status = getattr(evidence, "status", "pending") or "pending"
    created_at = getattr(evidence, "created_at", None)
    if created_at and hasattr(created_at, "isoformat"):
        created_at_str = created_at.isoformat()
    else:
        created_at_str = str(created_at) if created_at else ""
    # 严重度推断
    severity = Severity.MEDIUM
    if amount > 500_000:
        severity = Severity.HIGH
    elif amount > 100_000:
        severity = Severity.MEDIUM
    elif amount > 0:
        severity = Severity.LOW
    else:
        severity = Severity.INFO  # 无金额 = 仅信息参考
    if status in ("rejected",):
        severity = Severity.INFO

    return Finding(
        id=str(getattr(evidence, "id", "")),
        issue=str(issue),
        regulation_basis=regulation,
        amount=amount,
        severity=severity,
        status=status,
        created_at=created_at_str,
    )


__all__ = [
    "Severity",
    "RiskLevel",
    "Finding",
    "ReportSection",
    "Report",
    "finding_from_evidence",
]
