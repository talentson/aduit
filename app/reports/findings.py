"""证据汇总与分类 - Round 44 增强。

从证据列表聚合并分类,生成可读性强的发现列表。
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from app.reports.types import Finding, Severity


@dataclass
class FindingsSummary:
    """发现汇总。"""

    total_count: int = 0
    total_amount: float = 0.0
    by_severity: dict[str, int] = field(default_factory=dict)
    by_status: dict[str, int] = field(default_factory=dict)
    by_category: dict[str, int] = field(default_factory=dict)
    top_amount_findings: list[Finding] = field(default_factory=list)
    by_regulation: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_count": self.total_count,
            "total_amount": round(self.total_amount, 2),
            "by_severity": self.by_severity,
            "by_status": self.by_status,
            "by_category": self.by_category,
            "top_amount_findings": [f.to_dict() for f in self.top_amount_findings],
            "by_regulation": self.by_regulation,
        }


# 关键词 → 类别映射
_CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "招标投标": ["招标", "投标", "围标", "串标", "化整为零", "规避招标"],
    "财务管理": ["白条", "小金库", "账外", "做假账", "虚列", "虚报"],
    "合同管理": ["合同", "阴阳合同", "条款", "违约"],
    "工程审计": ["工程", "施工", "监理", "造价", "结算", "分包"],
    "政府采购": ["采购", "政府采购", "供应商", "评标"],
    "民生资金": ["民生", "补贴", "低保", "扶贫", "助学金", "保障"],
    "投资审计": ["投资", "项目", "重复计费", "工程款"],
    "资产管理": ["资产", "固定资产", "账实", "闲置", "处置"],
    "三公经费": ["三公", "公款吃喝", "公车", "公务接待", "出国"],
}


def _categorize(issue: str) -> str:
    """根据问题描述自动分类。"""
    if not issue:
        return "其他"
    for cat, keywords in _CATEGORY_KEYWORDS.items():
        for kw in keywords:
            if kw in issue:
                return cat
    return "其他"


def summarize(findings: Iterable[Finding], top_n: int = 5) -> FindingsSummary:
    """生成发现汇总。"""
    findings_list = list(findings)
    by_sev: Counter = Counter()
    by_status: Counter = Counter()
    by_cat: Counter = Counter()
    by_reg: Counter = Counter()
    total_amount = 0.0

    for f in findings_list:
        by_sev[f.severity.value] += 1
        by_status[f.status] += 1
        cat = f.category or _categorize(f.issue)
        by_cat[cat] += 1
        if f.regulation_basis:
            # 提取法规名(粗略)
            reg = f.regulation_basis.split("《")[1].split("》")[0] if "《" in f.regulation_basis else f.regulation_basis[:20]
            by_reg[reg] += 1
        total_amount += f.amount

    # Top 金额
    top = sorted(findings_list, key=lambda x: x.amount, reverse=True)[:top_n]

    return FindingsSummary(
        total_count=len(findings_list),
        total_amount=total_amount,
        by_severity=dict(by_sev),
        by_status=dict(by_status),
        by_category=dict(by_cat),
        by_regulation=dict(by_reg),
        top_amount_findings=top,
    )


def group_by_category(findings: Iterable[Finding]) -> dict[str, list[Finding]]:
    """按类别分组。"""
    result: dict[str, list[Finding]] = defaultdict(list)
    for f in findings:
        cat = f.category or _categorize(f.issue)
        result[cat].append(f)
    return dict(result)


def group_by_severity(findings: Iterable[Finding]) -> dict[str, list[Finding]]:
    """按严重度分组。"""
    result: dict[str, list[Finding]] = defaultdict(list)
    for f in findings:
        result[f.severity.value].append(f)
    # 按严重度顺序
    order = [Severity.HIGH.value, Severity.MEDIUM.value, Severity.LOW.value, Severity.INFO.value]
    return {k: result[k] for k in order if k in result}


__all__ = [
    "FindingsSummary",
    "summarize",
    "group_by_category",
    "group_by_severity",
]
