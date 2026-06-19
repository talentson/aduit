"""审计抽样引擎 - MT-2。

支持审计抽样方法:
  - 随机抽样 (random)
  - 分层抽样 (stratified)
  - 货币单元抽样 (monetary unit)
  - 系统抽样 (systematic)
"""
from __future__ import annotations

import hashlib
import math
import random
import threading
from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class SamplingResult:
    """抽样结果。"""

    method: str
    sample_size: int
    population_size: int
    confidence_level: float
    items: list[Any] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "sample_size": self.sample_size,
            "population_size": self.population_size,
            "confidence_level": self.confidence_level,
            "items": self.items,
            "metadata": self.metadata,
        }


class SamplingEngine:
    """审计抽样引擎。

    提供四种审计常用抽样方法,每种方法返回带元数据的 SamplingResult。
    """

    def __init__(self, seed: int | None = None) -> None:
        self._rng = random.Random(seed)
        self._lock = threading.Lock()

    def random_sample(
        self,
        population: list[Any],
        sample_size: int,
        confidence_level: float = 0.95,
    ) -> SamplingResult:
        """随机抽样。

        Args:
            population: 总体数据列表
            sample_size: 样本量
            confidence_level: 置信水平 (0, 1]

        Returns:
            SamplingResult: 抽样结果
        """
        if not population:
            raise ValueError("总体不能为空")
        if sample_size <= 0:
            raise ValueError("样本量必须大于 0")
        if sample_size > len(population):
            raise ValueError("样本量不能大于总体数量")
        if not 0 < confidence_level <= 1:
            raise ValueError("置信水平必须在 (0, 1] 范围内")

        with self._lock:
            sampled = self._rng.sample(population, sample_size)

        return SamplingResult(
            method="random",
            sample_size=len(sampled),
            population_size=len(population),
            confidence_level=confidence_level,
            items=sampled,
            metadata={"seed": self._rng.randint(0, 2**32)},
        )

    def stratified_sample(
        self,
        population: list[dict[str, Any]],
        strata_field: str,
        sample_size: int,
        confidence_level: float = 0.95,
    ) -> SamplingResult:
        """分层抽样。

        按 strata_field 字段值将总体分层,每层按比例抽取样本。

        Args:
            population: 总体数据列表(字典列表)
            strata_field: 分层字段名
            sample_size: 样本量
            confidence_level: 置信水平 (0, 1]

        Returns:
            SamplingResult: 抽样结果
        """
        if not population:
            raise ValueError("总体不能为空")
        if sample_size <= 0:
            raise ValueError("样本量必须大于 0")
        if sample_size > len(population):
            raise ValueError("样本量不能大于总体数量")
        if not 0 < confidence_level <= 1:
            raise ValueError("置信水平必须在 (0, 1] 范围内")

        # 按字段值分层
        strata: dict[Any, list[dict[str, Any]]] = {}
        for item in population:
            if not isinstance(item, dict):
                raise ValueError("分层抽样要求总体元素为字典")
            if strata_field not in item:
                raise ValueError(f"元素缺少分层字段: {strata_field}")
            key = item[strata_field]
            strata.setdefault(key, []).append(item)

        # 按比例分配样本量
        total = len(population)
        sampled: list[dict[str, Any]] = []
        strata_info: dict[str, Any] = {}

        with self._lock:
            for stratum_key, stratum_items in strata.items():
                stratum_size = len(stratum_items)
                # 按比例计算该层应抽样本量(至少 1 个)
                n = max(1, round(sample_size * stratum_size / total))
                n = min(n, stratum_size)
                layer_sample = self._rng.sample(stratum_items, n)
                sampled.extend(layer_sample)
                strata_info[str(stratum_key)] = {
                    "total": stratum_size,
                    "sampled": n,
                }

        # 如果样本量超出,截断
        if len(sampled) > sample_size:
            sampled = sampled[:sample_size]

        return SamplingResult(
            method="stratified",
            sample_size=len(sampled),
            population_size=total,
            confidence_level=confidence_level,
            items=sampled,
            metadata={
                "strata_field": strata_field,
                "strata": strata_info,
                "num_strata": len(strata),
            },
        )

    def monetary_unit_sample(
        self,
        items: list[Any],
        values: list[float],
        sample_size: int,
        confidence_level: float = 0.95,
    ) -> SamplingResult:
        """货币单元抽样 (Monetary Unit Sampling, MUS)。

        以金额为权重进行概率比例抽样,金额越大的项目被抽中的概率越高。

        Args:
            items: 项目列表
            values: 对应金额列表(与 items 等长)
            sample_size: 样本量
            confidence_level: 置信水平 (0, 1]

        Returns:
            SamplingResult: 抽样结果
        """
        if not items:
            raise ValueError("项目列表不能为空")
        if len(items) != len(values):
            raise ValueError("项目列表与金额列表长度不一致")
        if sample_size <= 0:
            raise ValueError("样本量必须大于 0")
        if sample_size > len(items):
            raise ValueError("样本量不能大于项目数量")
        if not 0 < confidence_level <= 1:
            raise ValueError("置信水平必须在 (0, 1] 范围内")

        total_value = sum(values)
        if total_value <= 0:
            raise ValueError("总金额必须大于 0")

        # 计算抽样间隔
        sampling_interval = total_value / sample_size

        # 随机起点
        with self._lock:
            start = self._rng.uniform(0, sampling_interval)

        # 系统选择: 按累计金额选择
        sampled_indices: set[int] = set()
        cumulative = 0.0
        selection_point = start
        item_idx = 0

        while selection_point < total_value and item_idx < len(items):
            cumulative += values[item_idx]
            while cumulative >= selection_point and selection_point < total_value:
                sampled_indices.add(item_idx)
                selection_point += sampling_interval
            item_idx += 1

        # 如果样本量不足,补充随机抽样
        if len(sampled_indices) < sample_size:
            remaining = [i for i in range(len(items)) if i not in sampled_indices]
            with self._lock:
                extra = self._rng.sample(
                    remaining,
                    min(sample_size - len(sampled_indices), len(remaining)),
                )
            sampled_indices.update(extra)

        sampled_items = [items[i] for i in sorted(sampled_indices)]
        sampled_values = [values[i] for i in sorted(sampled_indices)]
        sampled_total = sum(sampled_values)

        return SamplingResult(
            method="monetary_unit",
            sample_size=len(sampled_items),
            population_size=len(items),
            confidence_level=confidence_level,
            items=sampled_items,
            metadata={
                "total_value": total_value,
                "sampling_interval": sampling_interval,
                "sampled_value_total": sampled_total,
                "coverage_ratio": sampled_total / total_value if total_value > 0 else 0,
            },
        )

    def systematic_sample(
        self,
        population: list[Any],
        interval: int,
        confidence_level: float = 0.95,
    ) -> SamplingResult:
        """系统抽样 (等距抽样)。

        从随机起点开始,按固定间隔抽取样本。

        Args:
            population: 总体数据列表
            interval: 抽样间隔
            confidence_level: 置信水平 (0, 1]

        Returns:
            SamplingResult: 抽样结果
        """
        if not population:
            raise ValueError("总体不能为空")
        if interval <= 0:
            raise ValueError("抽样间隔必须大于 0")
        if not 0 < confidence_level <= 1:
            raise ValueError("置信水平必须在 (0, 1] 范围内")

        n = len(population)
        # 随机起点
        with self._lock:
            start = self._rng.randint(0, min(interval - 1, n - 1))

        sampled: list[Any] = []
        idx = start
        while idx < n:
            sampled.append(population[idx])
            idx += interval

        return SamplingResult(
            method="systematic",
            sample_size=len(sampled),
            population_size=n,
            confidence_level=confidence_level,
            items=sampled,
            metadata={
                "interval": interval,
                "start": start,
            },
        )


# 可用抽样方法列表
AVAILABLE_METHODS: list[dict[str, str]] = [
    {"id": "random", "name": "随机抽样", "description": "从总体中随机抽取指定数量的样本"},
    {"id": "stratified", "name": "分层抽样", "description": "按指定字段分层,每层按比例抽取样本"},
    {"id": "monetary_unit", "name": "货币单元抽样", "description": "以金额为权重的概率比例抽样,金额越大被抽中概率越高"},
    {"id": "systematic", "name": "系统抽样", "description": "从随机起点开始,按固定间隔等距抽取样本"},
]


def build_sampling_engine(seed: int | None = None) -> SamplingEngine:
    """构造抽样引擎实例。"""
    return SamplingEngine(seed=seed)


__all__ = [
    "SamplingEngine",
    "SamplingResult",
    "AVAILABLE_METHODS",
    "build_sampling_engine",
]
