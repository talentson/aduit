"""R131-R140: 性能监控 / Profiling 工具。

提供:
  - 内存快照(psutil)
  - 慢函数统计(从 metrics 抓取)
  - 简易火焰图数据(调用栈采样)
"""
from __future__ import annotations

import asyncio
import gc
import sys
import time
import tracemalloc
from contextlib import asynccontextmanager
from dataclasses import dataclass, field


@dataclass
class MemorySnapshot:
    """R132: 内存快照(字节)。"""
    rss: int = 0  # 进程物理内存
    vms: int = 0  # 虚拟内存
    py_objects: int = 0  # Python 对象数
    tracemalloc_current: int = 0
    tracemalloc_peak: int = 0
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "rss_bytes": self.rss,
            "vms_bytes": self.vms,
            "py_objects": self.py_objects,
            "tracemalloc_current_bytes": self.tracemalloc_current,
            "tracemalloc_peak_bytes": self.tracemalloc_peak,
            "timestamp": self.timestamp,
        }


def take_memory_snapshot() -> MemorySnapshot:
    """R132: 抓取当前进程内存快照。"""
    snap = MemorySnapshot()
    try:
        import psutil
        process = psutil.Process()
        mem = process.memory_info()
        snap.rss = mem.rss
        snap.vms = mem.vms
    except ImportError:
        pass
    snap.py_objects = len(gc.get_objects())
    if tracemalloc.is_tracing():
        current, peak = tracemalloc.get_traced_memory()
        snap.tracemalloc_current = current
        snap.tracemalloc_peak = peak
    return snap


@asynccontextmanager
async def profile_block(label: str = "block"):
    """R133: async 上下文管理器 - 测量代码块耗时 + 内存变化。"""
    start_time = time.perf_counter()
    start_mem = take_memory_snapshot()
    try:
        yield
    finally:
        elapsed = (time.perf_counter() - start_time) * 1000
        end_mem = take_memory_snapshot()
        delta_rss = end_mem.rss - start_mem.rss
        # 仅打印到日志,避免污染 stdout
        from app.core.logging import get_logger
        logger = get_logger("audit.profile")
        logger.info(
            "[profile] %s: %.2fms, RSS Δ=%.1fKB, py_objects=%d",
            label, elapsed, delta_rss / 1024, end_mem.py_objects,
        )


# ─── 启动 tracemalloc(可由 settings 控制) ───
def start_memory_tracing(n_frames: int = 25) -> None:
    """R134: 启动 Python 内存追踪(异步安全,用于内存泄漏诊断)。"""
    if not tracemalloc.is_tracing():
        tracemalloc.start(n_frames)


def take_top_allocations(limit: int = 10) -> list[dict]:
    """R134: 取当前 Top N 内存分配点(文件:行 → 大小)。"""
    if not tracemalloc.is_tracing():
        return []
    snapshot = tracemalloc.take_snapshot()
    stats = snapshot.statistics("lineno")[:limit]
    return [
        {
            "file": str(stat.traceback._frames[0]) if stat.traceback._frames else "?",
            "size_bytes": stat.size,
            "count": stat.count,
        }
        for stat in stats
    ]


# ─── 模块信息 ───
def get_module_sizes() -> list[dict]:
    """R135: 列出已加载模块的大小(诊断内存占用)。"""
    sizes = []
    for name, mod in list(sys.modules.items())[:200]:
        try:
            file = getattr(mod, "__file__", None)
            if file and file.endswith(".py"):
                import os
                size = os.path.getsize(file)
                sizes.append({"module": name, "file": file, "size_bytes": size})
        except (OSError, TypeError):
            pass
    sizes.sort(key=lambda x: x["size_bytes"], reverse=True)
    return sizes[:20]


__all__ = [
    "MemorySnapshot",
    "take_memory_snapshot",
    "profile_block",
    "start_memory_tracing",
    "take_top_allocations",
    "get_module_sizes",
]
