"""R143: 异常检测。

基于滑动窗口 + Z-Score 的异常检测。
- 数据点偏离均值 > z_threshold * std → 异常
- 严重级:WARNING / CRITICAL

用法:
    det = AnomalyDetector(window_size=20, z_threshold=2.5)
    for v in [10, 11, 12, 11, 10]:
        det.add_sample("latency_ms", v)
    a = det.detect("latency_ms", 200.0)  # → Anomaly(CRITICAL)
"""
from __future__ import annotations

import math
import threading
from collections import defaultdict, deque
from dataclasses import dataclass
from enum import StrEnum


class AnomalyLevel(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass
class Anomaly:
    metric: str
    value: float
    z_score: float
    level: AnomalyLevel
    mean: float
    std: float


class AnomalyDetector:
    """基于 Z-Score 的实时异常检测。"""

    def __init__(
        self,
        *,
        window_size: int = 50,
        z_threshold: float = 2.5,
        min_samples: int = 10,
    ):
        self.window_size = window_size
        self.z_threshold = z_threshold
        self.min_samples = min_samples
        self._lock = threading.Lock()
        self._windows: dict[str, deque[float]] = defaultdict(
            lambda: deque(maxlen=window_size)
        )

    def add_sample(self, metric: str, value: float) -> None:
        with self._lock:
            self._windows[metric].append(value)

    def detect(self, metric: str, value: float) -> Anomaly | None:
        with self._lock:
            window = list(self._windows[metric])
        if len(window) < self.min_samples:
            return None
        mean = sum(window) / len(window)
        variance = sum((x - mean) ** 2 for x in window) / len(window)
        std = math.sqrt(variance)
        if std < 1e-6:
            return None
        z = (value - mean) / std
        if abs(z) < self.z_threshold:
            return None
        level = AnomalyLevel.CRITICAL if abs(z) > self.z_threshold * 2 else AnomalyLevel.WARNING
        return Anomaly(
            metric=metric,
            value=value,
            z_score=z,
            level=level,
            mean=mean,
            std=std,
        )


__all__ = ["AnomalyDetector", "Anomaly", "AnomalyLevel"]
