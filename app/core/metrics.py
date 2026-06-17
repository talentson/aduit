"""Prometheus-style metrics collector - 内存实现。

设计要点:
  - 进程级单例 `metrics`,无外部依赖(纯内存)
  - 线程安全(threading.Lock)
  - 暴露:http_requests_total / http_request_duration_ms / errors_total / slow_requests_total / process_uptime_seconds
  - 渲染为 Prometheus text format (version 0.0.4)
  - 内存控制:duration_samples 用 deque(maxlen=512) 自动淘汰

无需额外依赖,生产可平滑替换为 prometheus_client。
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from typing import Any

# 慢请求阈值(毫秒)
SLOW_REQUEST_THRESHOLD_MS = 1000.0

# duration_samples 队列长度(每个 (method,path) 最多保留 512 个样本)
DURATION_SAMPLE_MAX = 512


class MetricsCollector:
    """线程安全的指标收集器。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # 计数器
        self._requests_total: dict[tuple[str, str, int], int] = defaultdict(int)
        self._errors_total: dict[str, int] = defaultdict(int)
        self._slow_requests_total: int = 0
        # duration 样本(用于直方图统计)
        self._duration_samples: dict[tuple[str, str], deque] = defaultdict(
            lambda: deque(maxlen=DURATION_SAMPLE_MAX)
        )
        # 启动时间(用于 uptime)
        self._started_at: float = time.time()

    # ─── 写入 ───
    def record_request(
        self, method: str, path: str, status: int, duration_ms: float
    ) -> None:
        """记录一次 HTTP 请求。线程安全。"""
        # 路径标准化:把数字 ID 替换为 {id} 减少基数爆炸
        norm_path = self._normalize_path(path)
        with self._lock:
            self._requests_total[(method, norm_path, status)] += 1
            self._duration_samples[(method, norm_path)].append(duration_ms)
            if status >= 500:
                self._errors_total["5xx"] += 1
            elif status >= 400:
                self._errors_total["4xx"] += 1
            if duration_ms > SLOW_REQUEST_THRESHOLD_MS:
                self._slow_requests_total += 1

    # ─── 渲染 ───
    def render_prometheus(self) -> str:
        """渲染为 Prometheus text format (version 0.0.4)。"""
        with self._lock:
            lines: list[str] = []

            # http_requests_total
            lines.append("# HELP http_requests_total Total HTTP requests handled by the service.")
            lines.append("# TYPE http_requests_total counter")
            for (m, p, s), c in sorted(self._requests_total.items()):
                lines.append(
                    f'http_requests_total{{method="{m}",path="{p}",status="{s}"}} {c}'
                )

            # http_request_duration_ms (汇总 + 平均)
            lines.append("# HELP http_request_duration_ms HTTP request duration in milliseconds (avg per (method, path)).")
            lines.append("# TYPE http_request_duration_ms gauge")
            for (m, p), samples in sorted(self._duration_samples.items()):
                if not samples:
                    continue
                avg = sum(samples) / len(samples)
                lines.append(
                    f'http_request_duration_ms{{method="{m}",path="{p}"}} {avg:.2f}'
                )
                # P95 估计(用最后 512 个样本,简单百分比)
                if len(samples) >= 20:
                    sorted_samples = sorted(samples)
                    p95_idx = int(len(sorted_samples) * 0.95)
                    p95 = sorted_samples[min(p95_idx, len(sorted_samples) - 1)]
                    lines.append(
                        f'http_request_duration_ms_p95{{method="{m}",path="{p}"}} {p95:.2f}'
                    )

            # errors_total
            lines.append("# HELP errors_total Total error responses (by class).")
            lines.append("# TYPE errors_total counter")
            for cls, c in sorted(self._errors_total.items()):
                lines.append(f'errors_total{{class="{cls}"}} {c}')

            # slow_requests_total
            lines.append(
                f"# HELP slow_requests_total Total requests slower than {SLOW_REQUEST_THRESHOLD_MS}ms."
            )
            lines.append("# TYPE slow_requests_total counter")
            lines.append(f"slow_requests_total {self._slow_requests_total}")

            # process_uptime_seconds
            uptime = time.time() - self._started_at
            lines.append("# HELP process_uptime_seconds Service uptime in seconds.")
            lines.append("# TYPE process_uptime_seconds gauge")
            lines.append(f"process_uptime_seconds {uptime:.2f}")

            return "\n".join(lines) + "\n"

    # ─── 内部 ───
    @staticmethod
    def _normalize_path(path: str) -> str:
        """路径标准化:把 UUID 段替换为 {id},降低指标基数。"""
        if not path:
            return path
        # /items/<uuid> → /items/{id}
        import re

        return re.sub(
            r"/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}",
            "/{id}",
            path,
        )

    def reset(self) -> None:
        """清空所有指标(测试用)。"""
        with self._lock:
            self._requests_total.clear()
            self._errors_total.clear()
            self._slow_requests_total = 0
            self._duration_samples.clear()


# ─── 进程级单例 ───
metrics = MetricsCollector()


__all__ = ["MetricsCollector", "metrics", "SLOW_REQUEST_THRESHOLD_MS"]
