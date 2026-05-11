"""
LLM提供商滑动窗口健康统计
基于滑动窗口（5分钟）统计提供商成功率/延迟
低于阈值自动降权
"""

import threading
import time
from collections import deque
from typing import Dict, List, Optional, Tuple

from app.core.logger import logger


class ProviderHealthRecord:
    __slots__ = ("timestamp", "success", "latency")

    def __init__(self, timestamp: float, success: bool, latency: float):
        self.timestamp = timestamp
        self.success = success
        self.latency = latency


class ProviderHealthTracker:
    """滑动窗口提供商健康追踪器"""

    def __init__(
        self,
        window_seconds: int = 300,
        min_success_rate: float = 0.8,
        max_avg_latency: float = 10.0,
    ):
        self._window_seconds = window_seconds
        self._min_success_rate = min_success_rate
        self._max_avg_latency = max_avg_latency
        self._records: Dict[str, deque] = {}
        self._demoted: Dict[str, bool] = {}
        self._lock = threading.RLock()

    def _ensure_queue(self, provider: str):
        if provider not in self._records:
            self._records[provider] = deque()
            self._demoted[provider] = False

    def record(self, provider: str, success: bool, latency: float):
        with self._lock:
            self._ensure_queue(provider)
            self._records[provider].append(
                ProviderHealthRecord(time.time(), success, latency)
            )

    def _evict_old(self, provider: str, now: float):
        cutoff = now - self._window_seconds
        q = self._records.get(provider)
        if not q:
            return
        while q and q[0].timestamp < cutoff:
            q.popleft()

    def get_stats(self, provider: str) -> Dict:
        with self._lock:
            self._ensure_queue(provider)
            now = time.time()
            self._evict_old(provider, now)
            q = self._records[provider]

            if not q:
                return {
                    "provider": provider,
                    "total_calls": 0,
                    "success_rate": 1.0,
                    "avg_latency": 0.0,
                    "demoted": False,
                }

            total = len(q)
            successes = sum(1 for r in q if r.success)
            total_latency = sum(r.latency for r in q)

            success_rate = successes / total if total > 0 else 0.0
            avg_latency = total_latency / total if total > 0 else 0.0

            demoted = (
                success_rate < self._min_success_rate
                or avg_latency > self._max_avg_latency
            )
            self._demoted[provider] = demoted

            return {
                "provider": provider,
                "total_calls": total,
                "success_rate": round(success_rate, 3),
                "avg_latency": round(avg_latency, 3),
                "demoted": demoted,
            }

    def is_demoted(self, provider: str) -> bool:
        with self._lock:
            self._ensure_queue(provider)
            stats = self.get_stats(provider)
            return stats["demoted"]

    def get_healthy_providers(self, providers: List[str]) -> List[str]:
        healthy = []
        for p in providers:
            if not self.is_demoted(p):
                healthy.append(p)
        return healthy if healthy else providers


provider_health_tracker = ProviderHealthTracker()
