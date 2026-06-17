"""R196: A/B 测试框架。

特性:
  - 实验定义: 多组对比(Control / Treatment A / Treatment B)
  - 一致性哈希分桶: 同一用户总是落入同一组
  - 流量分配: 灵活比例配置
  - 指标采集: 事件埋点 + 转化漏斗
  - 统计显著性检验: Z-test 比例对比
"""
from __future__ import annotations

import hashlib
import math
import time
from collections import defaultdict
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

from app.core.logging import get_logger

logger = get_logger("audit.ab_test")


class ExperimentStatus(str, Enum):
    DRAFT = "draft"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    ABANDONED = "abandoned"


@dataclass
class Variant:
    """实验变体。"""

    name: str
    weight: float = 1.0  # 流量权重(相对值,自动归一化)
    description: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Experiment:
    """A/B 实验。"""

    name: str
    variants: list[Variant] = field(default_factory=list)
    status: ExperimentStatus = ExperimentStatus.DRAFT
    description: str = ""
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    ended_at: float | None = None
    # 指标累计
    exposures: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    conversions: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    revenue: dict[str, float] = field(default_factory=lambda: defaultdict(float))

    def assign_variant(self, user_id: str) -> str:
        """根据用户 ID 分配变体(稳定)。"""
        if not self.variants:
            return "control"
        # 哈希分桶
        h = hashlib.sha256(f"{self.name}:{user_id}".encode()).hexdigest()[:8]
        bucket = int(h, 16) % 10000
        # 归一化权重
        total = sum(v.weight for v in self.variants) or 1.0
        cumulative = 0.0
        for v in self.variants:
            cumulative += (v.weight / total) * 10000
            if bucket < cumulative:
                # 记录曝光
                self.exposures[v.name] += 1
                return v.name
        # 默认最后一个
        v = self.variants[-1]
        self.exposures[v.name] += 1
        return v.name

    def record_conversion(
        self, user_id: str, variant: str | None = None, revenue: float = 0.0,
    ) -> None:
        """记录转化事件。"""
        if variant is None:
            variant = self.assign_variant(user_id)
        self.conversions[variant] += 1
        if revenue > 0:
            self.revenue[variant] += revenue

    def variant_stats(self) -> dict[str, dict[str, float]]:
        """各变体统计。"""
        result = {}
        for v in self.variants:
            exp = self.exposures.get(v.name, 0)
            conv = self.conversions.get(v.name, 0)
            rev = self.revenue.get(v.name, 0.0)
            result[v.name] = {
                "exposures": exp,
                "conversions": conv,
                "revenue": rev,
                "conversion_rate": conv / exp if exp > 0 else 0.0,
                "rpe": rev / exp if exp > 0 else 0.0,  # revenue per exposure
            }
        return result


class ABTestManager:
    """A/B 测试管理器。"""

    def __init__(self) -> None:
        self._experiments: dict[str, Experiment] = {}
        self._stats = {
            "experiments_created": 0,
            "experiments_started": 0,
            "experiments_completed": 0,
        }

    def create(
        self,
        name: str,
        variants: list[dict] | None = None,
        *,
        description: str = "",
    ) -> Experiment:
        """创建实验。

        Args:
            name: 实验名
            variants: 变体列表 [{"name": "control", "weight": 1.0, "description": "..."}]
        """
        variant_objs = [
            Variant(
                name=v["name"],
                weight=v.get("weight", 1.0),
                description=v.get("description", ""),
                metadata=v.get("metadata", {}),
            )
            for v in (variants or [{"name": "control"}, {"name": "treatment"}])
        ]
        exp = Experiment(
            name=name,
            variants=variant_objs,
            description=description,
        )
        self._experiments[name] = exp
        self._stats["experiments_created"] += 1
        return exp

    def start(self, name: str) -> bool:
        exp = self._experiments.get(name)
        if not exp:
            return False
        exp.status = ExperimentStatus.RUNNING
        exp.started_at = time.time()
        self._stats["experiments_started"] += 1
        return True

    def pause(self, name: str) -> bool:
        exp = self._experiments.get(name)
        if not exp:
            return False
        exp.status = ExperimentStatus.PAUSED
        return True

    def complete(self, name: str) -> bool:
        exp = self._experiments.get(name)
        if not exp:
            return False
        exp.status = ExperimentStatus.COMPLETED
        exp.ended_at = time.time()
        self._stats["experiments_completed"] += 1
        return True

    def assign(self, name: str, user_id: str) -> str | None:
        """为用户分配变体。"""
        exp = self._experiments.get(name)
        if not exp or exp.status != ExperimentStatus.RUNNING:
            return None
        return exp.assign_variant(user_id)

    def record(self, name: str, user_id: str, revenue: float = 0.0) -> bool:
        """记录一次转化。"""
        exp = self._experiments.get(name)
        if not exp or exp.status != ExperimentStatus.RUNNING:
            return False
        exp.record_conversion(user_id, revenue=revenue)
        return True

    def get(self, name: str) -> Experiment | None:
        return self._experiments.get(name)

    def list(self) -> list[Experiment]:
        return list(self._experiments.values())

    def stats(self, name: str) -> dict[str, Any] | None:
        exp = self._experiments.get(name)
        if not exp:
            return None
        return {
            "name": exp.name,
            "status": exp.status.value,
            "variants": exp.variant_stats(),
            "started_at": exp.started_at,
            "ended_at": exp.ended_at,
        }

    def all_stats(self) -> dict[str, Any]:
        return {
            "global": self._stats,
            "experiments": {
                name: {
                    "status": exp.status.value,
                    "variants": exp.variant_stats(),
                }
                for name, exp in self._experiments.items()
            },
        }


# ─── 统计显著性检验 ───


def z_test_proportions(
    p1: float, n1: int,
    p2: float, n2: int,
) -> dict[str, float]:
    """两比例 Z 检验(用于 A/B 测试转化率对比)。

    Returns:
        {
            "z_score": float,
            "p_value": float,  # 双尾 p 值(简化估算)
            "significant": bool,  # p < 0.05
            "uplift": float,  # 相对提升 (p2-p1)/p1
            "diff": float,  # 绝对差
        }
    """
    if n1 <= 0 or n2 <= 0:
        return {"error": "样本量不足"}
    # 合并比例
    p_pool = (p1 * n1 + p2 * n2) / (n1 + n2)
    se = math.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n2))
    if se == 0:
        return {"error": "标准误为 0"}
    z = (p2 - p1) / se
    # 双尾 p 值(正态分布 CDF 近似)
    p_value = 2 * (1 - _normal_cdf(abs(z)))
    diff = p2 - p1
    uplift = (p2 - p1) / p1 if p1 > 0 else 0.0
    return {
        "z_score": z,
        "p_value": p_value,
        "significant": p_value < 0.05,
        "uplift": uplift,
        "diff": diff,
        "p1": p1,
        "p2": p2,
        "n1": n1,
        "n2": n2,
    }


def _normal_cdf(z: float) -> float:
    """标准正态分布累积分布函数(CDF)近似。"""
    # 使用 erf 近似
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


# 全局管理器
_manager: ABTestManager | None = None


def get_ab_test_manager() -> ABTestManager:
    global _manager
    if _manager is None:
        _manager = ABTestManager()
    return _manager


__all__ = [
    "ExperimentStatus",
    "Variant",
    "Experiment",
    "ABTestManager",
    "z_test_proportions",
    "get_ab_test_manager",
]
