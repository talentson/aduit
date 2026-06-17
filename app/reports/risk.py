"""风险评估 - Round 45 增强。

基于发现数量、金额、严重度计算整体风险等级。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.reports.findings import FindingsSummary
from app.reports.types import RiskLevel, Severity


# 风险权重
_SEVERITY_WEIGHTS: dict[str, int] = {
    Severity.HIGH.value: 10,
    Severity.MEDIUM.value: 4,
    Severity.LOW.value: 1,
    Severity.INFO.value: 0,
}


@dataclass
class RiskScore:
    """风险评分详情。"""

    score: float = 0.0
    level: RiskLevel = RiskLevel.MINIMAL
    factors: list[str] = field(default_factory=list)
    breakdown: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "score": round(self.score, 2),
            "level": self.level.value,
            "factors": self.factors,
            "breakdown": {k: round(v, 2) for k, v in self.breakdown.items()},
        }


# 金额阈值
_AMOUNT_HIGH = 1_000_000
_AMOUNT_MEDIUM = 100_000
# 数量阈值
_COUNT_HIGH = 10
_COUNT_MEDIUM = 5


def _score_to_level(score: float) -> RiskLevel:
    if score >= 50:
        return RiskLevel.CRITICAL
    if score >= 30:
        return RiskLevel.HIGH
    if score >= 15:
        return RiskLevel.MEDIUM
    if score >= 5:
        return RiskLevel.LOW
    return RiskLevel.MINIMAL


def assess(summary: FindingsSummary) -> RiskScore:
    """根据发现汇总计算风险评分。"""
    factors: list[str] = []
    breakdown: dict[str, float] = {}

    # 1. 严重度权重
    severity_score = 0.0
    for sev, count in summary.by_severity.items():
        w = _SEVERITY_WEIGHTS.get(sev, 0)
        contribution = w * count
        severity_score += contribution
        if contribution > 0:
            breakdown[f"severity_{sev}"] = contribution
    factors.append(f"严重度贡献 {severity_score:.1f}")
    if severity_score > 0:
        breakdown["severity_total"] = severity_score

    # 2. 金额贡献
    amount_score = 0.0
    if summary.total_amount > _AMOUNT_HIGH:
        amount_score = 25.0
        factors.append(f"总金额 {summary.total_amount:,.0f} 元,超过 100 万")
    elif summary.total_amount > _AMOUNT_MEDIUM:
        amount_score = 10.0
        factors.append(f"总金额 {summary.total_amount:,.0f} 元,超过 10 万")
    elif summary.total_amount > 0:
        amount_score = 3.0
    breakdown["amount"] = amount_score

    # 3. 数量贡献
    count_score = 0.0
    if summary.total_count > _COUNT_HIGH:
        count_score = 15.0
        factors.append(f"发现问题 {summary.total_count} 项,数量较多")
    elif summary.total_count > _COUNT_MEDIUM:
        count_score = 7.0
        factors.append(f"发现问题 {summary.total_count} 项")
    elif summary.total_count > 0:
        count_score = 2.0
    breakdown["count"] = count_score

    # 4. 类别多样性
    category_score = 0.0
    if len(summary.by_category) >= 4:
        category_score = 5.0
        factors.append(f"涉及 {len(summary.by_category)} 个类别,问题面广")
    elif len(summary.by_category) >= 2:
        category_score = 2.0
    breakdown["category_diversity"] = category_score

    total = severity_score + amount_score + count_score + category_score
    level = _score_to_level(total)

    return RiskScore(
        score=total,
        level=level,
        factors=factors,
        breakdown=breakdown,
    )


__all__ = ["RiskScore", "assess"]
