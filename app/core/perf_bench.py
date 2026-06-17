"""R177: 综合性能压测 + 瓶颈分析。

提供:
  - 多维度基准测试(CPU/内存/IO/DB)
  - 火焰图数据(cProfile)
  - 瓶颈识别
  - 优化建议
"""
from __future__ import annotations

import asyncio
import cProfile
import io
import json
import pstats
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable


@dataclass
class BenchResult:
    """基准测试结果。"""

    name: str
    duration_sec: float
    operations: int
    ops_per_sec: float
    avg_latency_ms: float
    p50_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    min_latency_ms: float
    max_latency_ms: float
    memory_mb: float
    extra: dict[str, Any] = field(default_factory=dict)


class PerformanceBenchmark:
    """性能基准测试器。"""

    def __init__(self, *, warmup: int = 5) -> None:
        self.warmup = warmup
        self.results: list[BenchResult] = []
        self._profiler: cProfile.Profile | None = None

    @contextmanager
    def profile(self):
        """cProfile 上下文。"""
        self._profiler = cProfile.Profile()
        self._profiler.enable()
        try:
            yield self._profiler
        finally:
            self._profiler.disable()

    def run_sync(
        self,
        name: str,
        func: Callable[[], Any],
        *,
        iterations: int = 1000,
    ) -> BenchResult:
        """同步基准。"""
        # 预热
        for _ in range(self.warmup):
            func()
        latencies: list[float] = []
        # 内存采样
        import psutil
        process = psutil.Process()
        mem_before = process.memory_info().rss / 1024 / 1024
        t0 = time.perf_counter()
        for _ in range(iterations):
            s = time.perf_counter()
            func()
            latencies.append((time.perf_counter() - s) * 1000)
        total = time.perf_counter() - t0
        mem_after = process.memory_info().rss / 1024 / 1024
        latencies.sort()
        result = BenchResult(
            name=name,
            duration_sec=total,
            operations=iterations,
            ops_per_sec=iterations / total,
            avg_latency_ms=sum(latencies) / len(latencies),
            p50_latency_ms=latencies[int(len(latencies) * 0.5)],
            p95_latency_ms=latencies[int(len(latencies) * 0.95)],
            p99_latency_ms=latencies[int(len(latencies) * 0.99)],
            min_latency_ms=latencies[0],
            max_latency_ms=latencies[-1],
            memory_mb=mem_after - mem_before,
        )
        self.results.append(result)
        return result

    async def run_async(
        self,
        name: str,
        coro_factory: Callable[[], Any],
        *,
        iterations: int = 1000,
        concurrency: int = 10,
    ) -> BenchResult:
        """异步基准。"""
        # 预热
        for _ in range(self.warmup):
            await coro_factory()
        sem = asyncio.Semaphore(concurrency)
        latencies: list[float] = []
        async def run_one():
            async with sem:
                s = time.perf_counter()
                await coro_factory()
                latencies.append((time.perf_counter() - s) * 1000)
        import psutil
        process = psutil.Process()
        mem_before = process.memory_info().rss / 1024 / 1024
        t0 = time.perf_counter()
        await asyncio.gather(*[run_one() for _ in range(iterations)])
        total = time.perf_counter() - t0
        mem_after = process.memory_info().rss / 1024 / 1024
        latencies.sort()
        result = BenchResult(
            name=name,
            duration_sec=total,
            operations=iterations,
            ops_per_sec=iterations / total,
            avg_latency_ms=sum(latencies) / len(latencies),
            p50_latency_ms=latencies[int(len(latencies) * 0.5)],
            p95_latency_ms=latencies[int(len(latencies) * 0.95)],
            p99_latency_ms=latencies[int(len(latencies) * 0.99)],
            min_latency_ms=latencies[0],
            max_latency_ms=latencies[-1],
            memory_mb=mem_after - mem_before,
            extra={"concurrency": concurrency},
        )
        self.results.append(result)
        return result

    def profile_function(
        self,
        func: Callable,
        *args,
        iterations: int = 100,
        **kwargs,
    ) -> tuple[BenchResult, str]:
        """运行函数 + 生成 profile 报告。"""
        # 预热
        for _ in range(self.warmup):
            func(*args, **kwargs)
        # Profile
        with self.profile() as prof:
            t0 = time.perf_counter()
            for _ in range(iterations):
                func(*args, **kwargs)
            total = time.perf_counter() - t0
        # 解析
        s = io.StringIO()
        stats = pstats.Stats(prof, stream=s)
        stats.strip_dirs().sort_stats("cumulative").print_stats(30)
        report = s.getvalue()
        result = BenchResult(
            name=func.__name__,
            duration_sec=total,
            operations=iterations,
            ops_per_sec=iterations / total,
            avg_latency_ms=total * 1000 / iterations,
            p50_latency_ms=0.0,
            p95_latency_ms=0.0,
            p99_latency_ms=0.0,
            min_latency_ms=0.0,
            max_latency_ms=0.0,
            memory_mb=0.0,
        )
        self.results.append(result)
        return result, report

    def identify_bottlenecks(self) -> list[dict]:
        """识别瓶颈。"""
        bottlenecks = []
        for r in self.results:
            issues = []
            if r.p99_latency_ms > 200:
                issues.append(f"P99 延迟 {r.p99_latency_ms:.0f}ms 超过 200ms")
            if r.ops_per_sec < 50:
                issues.append(f"吞吐量 {r.ops_per_sec:.1f} ops/s 偏低")
            if r.memory_mb > 50:
                issues.append(f"内存增长 {r.memory_mb:.1f}MB 偏高")
            if issues:
                bottlenecks.append({
                    "test": r.name,
                    "issues": issues,
                    "recommendations": self._suggest_fixes(r, issues),
                })
        return bottlenecks

    def _suggest_fixes(self, r: BenchResult, issues: list[str]) -> list[str]:
        fixes = []
        if "P99 延迟" in str(issues):
            fixes.append("添加缓存(L1/L2)减少重复计算")
            fixes.append("优化热点 SQL(添加索引)")
            fixes.append("启用连接池预热")
        if "吞吐量" in str(issues):
            fixes.append("增加并发数(async + 协程)")
            fixes.append("批处理 / 流水线")
        if "内存" in str(issues):
            fixes.append("检查是否有内存泄漏")
            fixes.append("使用生成器替代列表")
            fixes.append("大对象使用弱引用")
        return fixes

    def export_report(self, path: str | Path) -> None:
        """导出报告。"""
        report = {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "results": [
                {
                    "name": r.name,
                    "duration_sec": r.duration_sec,
                    "operations": r.operations,
                    "ops_per_sec": r.ops_per_sec,
                    "avg_latency_ms": r.avg_latency_ms,
                    "p50_latency_ms": r.p50_latency_ms,
                    "p95_latency_ms": r.p95_latency_ms,
                    "p99_latency_ms": r.p99_latency_ms,
                    "min_latency_ms": r.min_latency_ms,
                    "max_latency_ms": r.max_latency_ms,
                    "memory_mb": r.memory_mb,
                    "extra": r.extra,
                }
                for r in self.results
            ],
            "bottlenecks": self.identify_bottlenecks(),
        }
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
