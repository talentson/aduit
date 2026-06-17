"""基准测试 - Round 98。"""
from __future__ import annotations

import asyncio
import gc
import statistics
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, TypeVar


F = TypeVar("F")


@dataclass(slots=True)
class BenchmarkResult:
    """基准测试结果。"""
    name: str
    iterations: int
    total_ms: float
    mean_ms: float
    median_ms: float
    p95_ms: float
    min_ms: float
    max_ms: float
    std_dev: float
    ops_per_sec: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "iterations": self.iterations,
            "total_ms": self.total_ms,
            "mean_ms": self.mean_ms,
            "median_ms": self.median_ms,
            "p95_ms": self.p95_ms,
            "min_ms": self.min_ms,
            "max_ms": self.max_ms,
            "std_dev": self.std_dev,
            "ops_per_sec": self.ops_per_sec,
        }


def _summarize(name: str, samples: list[float]) -> BenchmarkResult:
    samples_sorted = sorted(samples)
    n = len(samples_sorted)
    total = sum(samples_sorted)
    return BenchmarkResult(
        name=name,
        iterations=n,
        total_ms=total,
        mean_ms=total / n,
        median_ms=samples_sorted[n // 2],
        p95_ms=samples_sorted[min(n - 1, int(n * 0.95))],
        min_ms=samples_sorted[0],
        max_ms=samples_sorted[-1],
        std_dev=statistics.pstdev(samples_sorted) if n > 1 else 0.0,
        ops_per_sec=1000.0 / (total / n) if total > 0 else float("inf"),
    )


def run_benchmark(
    func: Callable[..., Any],
    *args: Any,
    iterations: int = 1000,
    warmup: int = 10,
    name: str | None = None,
    **kwargs: Any,
) -> BenchmarkResult:
    """同步基准测试。"""
    tag = name or getattr(func, "__name__", "func")
    # 热身
    for _ in range(warmup):
        func(*args, **kwargs)
    gc.collect()
    samples: list[float] = []
    for _ in range(iterations):
        start = time.perf_counter()
        func(*args, **kwargs)
        samples.append((time.perf_counter() - start) * 1000.0)
    return _summarize(tag, samples)


async def run_async_benchmark(
    func: Callable[..., Awaitable[Any]],
    *args: Any,
    iterations: int = 100,
    warmup: int = 5,
    name: str | None = None,
    **kwargs: Any,
) -> BenchmarkResult:
    """异步基准测试。"""
    tag = name or getattr(func, "__name__", "func")
    for _ in range(warmup):
        await func(*args, **kwargs)
    gc.collect()
    samples: list[float] = []
    for _ in range(iterations):
        start = time.perf_counter()
        await func(*args, **kwargs)
        samples.append((time.perf_counter() - start) * 1000.0)
    return _summarize(tag, samples)


def compare_runs(
    baseline: BenchmarkResult, *others: BenchmarkResult
) -> dict[str, dict[str, Any]]:
    """比较多次基准结果,返回加速比。"""
    out: dict[str, dict[str, Any]] = {}
    base_mean = baseline.mean_ms
    for other in others:
        ratio = (base_mean / other.mean_ms) if other.mean_ms else 0.0
        out[other.name] = {
            "speedup": ratio,
            "delta_pct": (ratio - 1.0) * 100,
            "mean_ms": other.mean_ms,
            "ops_per_sec": other.ops_per_sec,
        }
    return out


class Benchmark:
    """基准测试上下文管理器。"""

    def __init__(self, name: str) -> None:
        self.name = name
        self._start: float = 0.0
        self._elapsed: float = 0.0

    def __enter__(self) -> "Benchmark":
        self._start = time.perf_counter()
        return self

    def __exit__(self, *exc: Any) -> None:
        self._elapsed = (time.perf_counter() - self._start) * 1000.0

    @property
    def elapsed_ms(self) -> float:
        return self._elapsed


__all__ = [
    "BenchmarkResult",
    "run_benchmark",
    "run_async_benchmark",
    "compare_runs",
    "Benchmark",
]
