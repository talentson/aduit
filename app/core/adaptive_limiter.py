"""R142: 自适应限流。

根据实时延迟和错误率,动态调整限流阈值:
- 延迟升高 → 降限
- 错误率升高 → 降限
- 延迟低 + 错误少 → 升限(在 max_limit 之内)

用法:
    limiter = AdaptiveLimiter(base_limit=60)
    limiter.record_request_latency(latency_ms=200, status=200)
    decision = limiter.compute_new_limit()
    print(decision.new_limit)
"""
from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass


@dataclass
class LimitDecision:
    old_limit: int
    new_limit: int
    reason: str
    avg_latency_ms: float
    error_rate: float


class AdaptiveLimiter:
    """基于延迟 + 错误率的自适应限流器。"""

    def __init__(
        self,
        *,
        base_limit: int = 60,
        min_limit: int = 10,
        max_limit: int = 200,
        window_size: int = 50,
        high_latency_ms: float = 1000.0,
        low_latency_ms: float = 100.0,
        high_error_rate: float = 0.05,
        target_utilization: float = 0.7,
    ):
        self.base_limit = base_limit
        self.min_limit = min_limit
        self.max_limit = max_limit
        self.window_size = window_size
        self.high_latency_ms = high_latency_ms
        self.low_latency_ms = low_latency_ms
        self.high_error_rate = high_error_rate
        self.target_utilization = target_utilization

        self._lock = threading.Lock()
        self._latencies: deque[float] = deque(maxlen=window_size)
        self._status_codes: deque[int] = deque(maxlen=window_size)
        self._current_limit = base_limit
        self._last_adjust = 0.0
        self._min_adjust_interval = 5.0  # 至少 5s 调整一次

    def record_request_latency(self, *, latency_ms: float, status: int) -> None:
        with self._lock:
            self._latencies.append(latency_ms)
            self._status_codes.append(status)

    def compute_new_limit(self) -> LimitDecision:
        """根据当前窗口计算新的限流阈值。"""
        with self._lock:
            now = time.time()
            if now - self._last_adjust < self._min_adjust_interval:
                return LimitDecision(
                    old_limit=self._current_limit,
                    new_limit=self._current_limit,
                    reason="冷却期",
                    avg_latency_ms=0.0,
                    error_rate=0.0,
                )
            if not self._latencies:
                return LimitDecision(
                    old_limit=self._current_limit,
                    new_limit=self._current_limit,
                    reason="无数据",
                    avg_latency_ms=0.0,
                    error_rate=0.0,
                )
            avg_lat = sum(self._latencies) / len(self._latencies)
            errors = sum(1 for s in self._status_codes if s >= 500)
            err_rate = errors / len(self._status_codes) if self._status_codes else 0.0

            old_limit = self._current_limit
            new_limit = old_limit
            reason = "维持"

            # 降限
            if avg_lat > self.high_latency_ms:
                new_limit = max(self.min_limit, int(old_limit * 0.7))
                reason = f"高延迟 {avg_lat:.0f}ms"
            elif err_rate > self.high_error_rate:
                new_limit = max(self.min_limit, int(old_limit * 0.6))
                reason = f"高错误率 {err_rate*100:.1f}%"
            # 升限
            elif avg_lat < self.low_latency_ms and err_rate < 0.01:
                new_limit = min(self.max_limit, int(old_limit * 1.2))
                reason = f"低负载 {avg_lat:.0f}ms"

            new_limit = max(self.min_limit, min(self.max_limit, new_limit))
            self._current_limit = new_limit
            self._last_adjust = now

            return LimitDecision(
                old_limit=old_limit,
                new_limit=new_limit,
                reason=reason,
                avg_latency_ms=avg_lat,
                error_rate=err_rate,
            )


__all__ = ["AdaptiveLimiter", "LimitDecision"]
