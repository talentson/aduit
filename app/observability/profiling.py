"""性能剖析器 - Round 75。

提供:
  - 函数级调用统计
  - 装饰器 @profile
  - 性能瓶颈识别
"""
from __future__ import annotations

import functools
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ProfileStats:
    """单个函数的性能统计。"""

    name: str
    call_count: int = 0
    total_ms: float = 0.0
    min_ms: float = float("inf")
    max_ms: float = 0.0
    error_count: int = 0
    last_called: float = 0.0

    def avg_ms(self) -> float:
        if self.call_count == 0:
            return 0.0
        return self.total_ms / self.call_count

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "call_count": self.call_count,
            "total_ms": round(self.total_ms, 3),
            "avg_ms": round(self.avg_ms(), 3),
            "min_ms": round(self.min_ms, 3) if self.call_count else 0.0,
            "max_ms": round(self.max_ms, 3),
            "error_count": self.error_count,
            "last_called": self.last_called,
        }


@dataclass
class Profiler:
    """全局性能剖析器。"""

    _stats: dict[str, ProfileStats] = field(default_factory=lambda: defaultdict(lambda: ProfileStats(name="")))
    _lock: threading.Lock = field(default_factory=threading.Lock)
    slow_threshold_ms: float = 500.0  # > 此值视为慢

    def record(self, name: str, duration_ms: float, error: bool = False) -> None:
        with self._lock:
            s = self._stats[name]
            s.name = name
            s.call_count += 1
            s.total_ms += duration_ms
            s.min_ms = min(s.min_ms, duration_ms)
            s.max_ms = max(s.max_ms, duration_ms)
            if error:
                s.error_count += 1
            s.last_called = time.time()

    def get(self, name: str) -> ProfileStats | None:
        with self._lock:
            return self._stats.get(name)

    def top_by_count(self, limit: int = 10) -> list[ProfileStats]:
        with self._lock:
            items = sorted(self._stats.values(), key=lambda x: -x.call_count)[:limit]
            return list(items)

    def top_by_avg(self, limit: int = 10) -> list[ProfileStats]:
        with self._lock:
            items = sorted(self._stats.values(), key=lambda x: -x.avg_ms())[:limit]
            return list(items)

    def slow_calls(self, limit: int = 20) -> list[dict[str, Any]]:
        """最近慢调用列表(需要先 record 时附带是否慢标志)。"""
        with self._lock:
            return [
                {"name": s.name, "max_ms": s.max_ms, "avg_ms": s.avg_ms()}
                for s in self._stats.values()
                if s.max_ms >= self.slow_threshold_ms
            ][:limit]

    def stats(self) -> dict[str, Any]:
        with self._lock:
            total_calls = sum(s.call_count for s in self._stats.values())
            total_errors = sum(s.error_count for s in self._stats.values())
            return {
                "functions": len(self._stats),
                "total_calls": total_calls,
                "total_errors": total_errors,
                "error_rate": round(total_errors / total_calls, 3) if total_calls else 0,
            }

    def reset(self) -> None:
        with self._lock:
            self._stats.clear()


# 全局单例
_profiler: Profiler | None = None
_profiler_lock = threading.Lock()


def get_profiler() -> Profiler:
    global _profiler
    with _profiler_lock:
        if _profiler is None:
            _profiler = Profiler()
        return _profiler


def profile(name: str | None = None) -> Callable:
    """装饰器:对函数进行性能剖析。

    用法:
        @profile()
        def my_func(): ...

        @profile(name="custom_name")
        def another(): ...
    """
    def decorator(fn: Callable) -> Callable:
        func_name = name or f"{fn.__module__}.{fn.__qualname__}"
        prof = get_profiler()

        @functools.wraps(fn)
        async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
            start = time.perf_counter()
            err = False
            try:
                return await fn(*args, **kwargs)
            except Exception:
                err = True
                raise
            finally:
                dur = (time.perf_counter() - start) * 1000
                prof.record(func_name, dur, error=err)

        @functools.wraps(fn)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            start = time.perf_counter()
            err = False
            try:
                return fn(*args, **kwargs)
            except Exception:
                err = True
                raise
            finally:
                dur = (time.perf_counter() - start) * 1000
                prof.record(func_name, dur, error=err)

        if hasattr(fn, "__code__") and fn.__code__.co_flags & 0x100:  # CO_COROUTINE
            return async_wrapper
        return sync_wrapper

    return decorator


__all__ = ["ProfileStats", "Profiler", "get_profiler", "profile"]
