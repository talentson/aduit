"""Token 使用统计与计费 - 跨 provider 累计。

Round 26 增强:
  - 全局使用统计
  - 按 provider / model 拆分
  - 估算成本(USD / CNY)
  - 可注入到 metrics
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any


# 估算价格(USD per 1K tokens, 2024-Q4 公开价格,实际以厂商为准)
PRICING_USD_PER_1K: dict[str, dict[str, float]] = {
    "gpt-4": {"input": 0.03, "output": 0.06},
    "gpt-4-turbo": {"input": 0.01, "output": 0.03},
    "gpt-3.5-turbo": {"input": 0.0005, "output": 0.0015},
    "deepseek-chat": {"input": 0.0001, "output": 0.0002},
    "qwen-turbo": {"input": 0.0003, "output": 0.0006},
    "qwen-plus": {"input": 0.0008, "output": 0.002},
    "qwen-max": {"input": 0.02, "output": 0.06},
    "ollama": {"input": 0.0, "output": 0.0},  # 本地不计费
}

USD_TO_CNY = 7.2


@dataclass
class _Bucket:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    call_count: int = 0
    error_count: int = 0
    total_duration_ms: float = 0.0
    first_call_at: float = 0.0
    last_call_at: float = 0.0


class UsageTracker:
    """Token 使用追踪器(进程级线程安全)。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._buckets: dict[str, _Bucket] = defaultdict(_Bucket)
        self._global = _Bucket()

    def record(
        self,
        provider: str,
        model: str,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        duration_ms: float = 0.0,
        error: bool = False,
    ) -> None:
        """记录一次调用。"""
        key = f"{provider}/{model}"
        now = time.time()
        with self._lock:
            b = self._buckets[key]
            g = self._global
            b.prompt_tokens += prompt_tokens
            b.completion_tokens += completion_tokens
            b.total_tokens += prompt_tokens + completion_tokens
            b.call_count += 1
            b.error_count += 1 if error else 0
            b.total_duration_ms += duration_ms
            if b.first_call_at == 0:
                b.first_call_at = now
            b.last_call_at = now

            g.prompt_tokens += prompt_tokens
            g.completion_tokens += completion_tokens
            g.total_tokens += prompt_tokens + completion_tokens
            g.call_count += 1
            g.error_count += 1 if error else 0
            g.total_duration_ms += duration_ms
            if g.first_call_at == 0:
                g.first_call_at = now
            g.last_call_at = now

    def estimate_cost_usd(self, model: str, prompt_tokens: int, completion_tokens: int) -> float:
        """估算单次调用成本(USD)。"""
        pricing = PRICING_USD_PER_1K.get(model, {"input": 0.0, "output": 0.0})
        return (prompt_tokens / 1000.0) * pricing["input"] + (completion_tokens / 1000.0) * pricing["output"]

    def snapshot(self) -> dict[str, Any]:
        """导出当前所有统计。"""
        with self._lock:
            by_model: dict[str, Any] = {}
            for key, b in self._buckets.items():
                cost = self.estimate_cost_usd(
                    key.split("/", 1)[-1],
                    b.prompt_tokens,
                    b.completion_tokens,
                )
                by_model[key] = {
                    "prompt_tokens": b.prompt_tokens,
                    "completion_tokens": b.completion_tokens,
                    "total_tokens": b.total_tokens,
                    "call_count": b.call_count,
                    "error_count": b.error_count,
                    "avg_duration_ms": round(b.total_duration_ms / b.call_count, 2) if b.call_count else 0,
                    "estimated_cost_usd": round(cost, 4),
                    "estimated_cost_cny": round(cost * USD_TO_CNY, 4),
                    "first_call_at": b.first_call_at,
                    "last_call_at": b.last_call_at,
                }
            total_cost = sum(v["estimated_cost_usd"] for v in by_model.values())
            return {
                "global": {
                    "prompt_tokens": self._global.prompt_tokens,
                    "completion_tokens": self._global.completion_tokens,
                    "total_tokens": self._global.total_tokens,
                    "call_count": self._global.call_count,
                    "error_count": self._global.error_count,
                    "error_rate": round(self._global.error_count / self._global.call_count, 4) if self._global.call_count else 0,
                    "avg_duration_ms": round(self._global.total_duration_ms / self._global.call_count, 2) if self._global.call_count else 0,
                },
                "total_estimated_cost_usd": round(total_cost, 4),
                "total_estimated_cost_cny": round(total_cost * USD_TO_CNY, 4),
                "by_model": by_model,
            }

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
            self._global = _Bucket()


# ─── 模块级单例 ───
_tracker: UsageTracker | None = None


def get_usage_tracker() -> UsageTracker:
    """获取全局使用追踪器。"""
    global _tracker
    if _tracker is None:
        _tracker = UsageTracker()
    return _tracker


def reset_usage_tracker() -> None:
    """重置(仅供测试)。"""
    global _tracker
    _tracker = None


__all__ = [
    "UsageTracker",
    "PRICING_USD_PER_1K",
    "USD_TO_CNY",
    "get_usage_tracker",
    "reset_usage_tracker",
]
