"""性能剖析 - Round 97。"""
from __future__ import annotations

import contextlib
import functools
import statistics
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any, TypeVar


F = TypeVar("F", bound=Callable[..., Any])


@dataclass(slots=True)
class TimingSample:
    """单次耗时样本。"""
    name: str
    duration_ms: float
    timestamp: float
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "duration_ms": self.duration_ms,
            "timestamp": self.timestamp,
            **self.metadata,
        }


@dataclass(slots=True)
class TimingStats:
    """聚合统计。"""
    name: str
    count: int
    total_ms: float
    mean_ms: float
    p50_ms: float
    p90_ms: float
    p99_ms: float
    max_ms: float
    min_ms: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "count": self.count,
            "total_ms": self.total_ms,
            "mean_ms": self.mean_ms,
            "p50_ms": self.p50_ms,
            "p90_ms": self.p90_ms,
            "p99_ms": self.p99_ms,
            "max_ms": self.max_ms,
            "min_ms": self.min_ms,
        }


class PerformanceMonitor:
    """线程安全的性能监控器。

    - 记录每个标签的耗时样本(默认保留最近 1024 个)
    - 提供分位/均值/总数统计
    - 支持结构化 metadata
    """

    def __init__(self, max_samples: int = 1024) -> None:
        self._max = max_samples
        self._samples: dict[str, deque[float]] = defaultdict(
            lambda: deque(maxlen=self._max)
        )
        self._lock = threading.Lock()

    def record(self, name: str, duration_ms: float, metadata: dict[str, Any] | None = None) -> None:
        with self._lock:
            self._samples[name].append(duration_ms)

    def stats(self, name: str) -> TimingStats | None:
        with self._lock:
            data = list(self._samples.get(name, []))
        if not data:
            return None
        data_sorted = sorted(data)
        n = len(data_sorted)

        def pct(p: float) -> float:
            idx = min(n - 1, int(p * n))
            return data_sorted[idx]

        return TimingStats(
            name=name,
            count=n,
            total_ms=sum(data_sorted),
            mean_ms=statistics.fmean(data_sorted),
            p50_ms=pct(0.50),
            p90_ms=pct(0.90),
            p99_ms=pct(0.99),
            max_ms=max(data_sorted),
            min_ms=min(data_sorted),
        )

    def all_stats(self) -> dict[str, TimingStats]:
        out: dict[str, TimingStats] = {}
        for name in list(self._samples.keys()):
            s = self.stats(name)
            if s is not None:
                out[name] = s
        return out

    def reset(self, name: str | None = None) -> None:
        with self._lock:
            if name is None:
                self._samples.clear()
            else:
                self._samples.pop(name, None)

    def record_call(self, name: str | None = None) -> Callable[[F], F]:
        """装饰器:自动记录函数调用耗时。"""
        def decorator(func: F) -> F:
            tag = name or f"{func.__module__}.{func.__qualname__}"

            @functools.wraps(func)
            def wrapper(*args: Any, **kwargs: Any) -> Any:
                start = time.perf_counter()
                try:
                    return func(*args, **kwargs)
                finally:
                    elapsed = (time.perf_counter() - start) * 1000.0
                    self.record(tag, elapsed)

            return wrapper  # type: ignore[return-value]

        return decorator


class TimingContext:
    """with 语句性能记录。"""

    def __init__(self, monitor: PerformanceMonitor, name: str, metadata: dict[str, Any] | None = None) -> None:
        self._monitor = monitor
        self._name = name
        self._metadata = metadata or {}
        self._start: float = 0.0

    def __enter__(self) -> "TimingContext":
        self._start = time.perf_counter()
        return self

    def __exit__(self, *exc: Any) -> None:
        elapsed = (time.perf_counter() - self._start) * 1000.0
        self._monitor.record(self._name, elapsed, self._metadata)


def measure_time(name: str, monitor: PerformanceMonitor | None = None) -> TimingContext:
    """with measure_time("...") as t: ..."""
    mon = monitor or _DEFAULT_MONITOR
    return TimingContext(mon, name)


# 全局默认监控器
_DEFAULT_MONITOR = PerformanceMonitor()


def default_monitor() -> PerformanceMonitor:
    return _DEFAULT_MONITOR


__all__ = [
    "TimingSample",
    "TimingStats",
    "PerformanceMonitor",
    "TimingContext",
    "measure_time",
    "default_monitor",
]
