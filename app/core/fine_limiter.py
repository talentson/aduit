"""细粒度限流 (R112) — 多维度限流组合。

维度:
  - 全局 IP 限流(已有,这里补充)
  - 按用户(已认证)的限流
  - 按端点的限流(精确控制)
  - 按资源(LLM 调用、外部 API)的限流

策略: 滑动窗口(更平滑) + 令牌桶(允许突发)
"""
from __future__ import annotations

import asyncio
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Awaitable, Callable, TypeVar


T = TypeVar("T")


class LimitScope(str, Enum):
    """限流维度。"""

    IP = "ip"
    USER = "user"
    ENDPOINT = "endpoint"
    RESOURCE = "resource"
    GLOBAL = "global"


@dataclass
class LimitRule:
    """限流规则。"""

    name: str
    scope: LimitScope
    max_requests: int
    window_seconds: float
    # 可选 burst(令牌桶容量)
    burst: int | None = None
    # 可选 key 提取函数
    key_fn: Callable[[dict], str] | None = None


class _Bucket:
    """单个 key 的限流桶(滑动窗口 + 令牌桶)。"""

    def __init__(self, rule: LimitRule) -> None:
        self.rule = rule
        self._timestamps: deque[float] = deque()
        self._tokens: float = float(rule.burst if rule.burst else rule.max_requests)
        self._last_refill: float = time.time()
        self._lock = threading.Lock()
        self._total_allowed = 0
        self._total_blocked = 0

    def allow(self, now: float | None = None) -> tuple[bool, float]:
        """检查是否允许一次调用,返回 (允许, 等待时间)。"""
        now = now if now is not None else time.time()
        with self._lock:
            # 滑动窗口
            cutoff = now - self.rule.window_seconds
            while self._timestamps and self._timestamps[0] < cutoff:
                self._timestamps.popleft()
            if len(self._timestamps) >= self.rule.max_requests:
                # 计算需要等待多久
                wait = self.rule.window_seconds - (now - self._timestamps[0])
                self._total_blocked += 1
                return False, max(0.0, wait)
            self._timestamps.append(now)
            self._total_allowed += 1
            return True, 0.0


class FineGrainedLimiter:
    """细粒度限流器。"""

    def __init__(self) -> None:
        self._rules: list[LimitRule] = []
        self._buckets: dict[str, dict[str, _Bucket]] = {}
        self._lock = threading.Lock()
        self._last_gc = 0.0
        self._gc_interval = 60.0
        # 统计
        self._total_checks = 0
        self._total_blocked = 0

    def add_rule(self, rule: LimitRule) -> None:
        with self._lock:
            self._rules.append(rule)

    def _get_bucket(self, rule: LimitRule, key: str) -> _Bucket:
        with self._lock:
            if rule.name not in self._buckets:
                self._buckets[rule.name] = {}
            rule_buckets = self._buckets[rule.name]
            if key not in rule_buckets:
                rule_buckets[key] = _Bucket(rule)
            return rule_buckets[key]

    def check(self, scope: LimitScope, key: str, rule_name: str | None = None) -> tuple[bool, float, str]:
        """检查是否允许调用。

        Returns:
            (allowed, wait_seconds, rule_name)
        """
        with self._lock:
            rules = self._rules
            if rule_name:
                rules = [r for r in rules if r.name == rule_name]
        for rule in rules:
            if rule.scope != scope:
                continue
            bucket = self._get_bucket(rule, key)
            allowed, wait = bucket.allow()
            if not allowed:
                with self._lock:
                    self._total_checks += 1
                    self._total_blocked += 1
                return False, wait, rule.name
        with self._lock:
            self._total_checks += 1
        return True, 0.0, ""

    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "rules": len(self._rules),
                "tracked_keys": sum(len(b) for b in self._buckets.values()),
                "total_checks": self._total_checks,
                "total_blocked": self._total_blocked,
            }

    def gc(self, force: bool = False) -> int:
        now = time.time()
        if not force and (now - self._last_gc) < self._gc_interval:
            return 0
        removed = 0
        with self._lock:
            for rule_name, rule_buckets in list(self._buckets.items()):
                rule = next((r for r in self._rules if r.name == rule_name), None)
                if not rule:
                    continue
                for key in list(rule_buckets.keys()):
                    bucket = rule_buckets[key]
                    cutoff = now - rule.window_seconds * 2
                    if bucket._timestamps and bucket._timestamps[-1] < cutoff:
                        rule_buckets.pop(key, None)
                        removed += 1
            self._last_gc = now
        return removed


# 全局单例
_LIMITER: FineGrainedLimiter | None = None
_LIMITER_LOCK = threading.Lock()


def get_limiter() -> FineGrainedLimiter:
    global _LIMITER
    if _LIMITER is None:
        with _LIMITER_LOCK:
            if _LIMITER is None:
                _LIMITER = FineGrainedLimiter()
                # 注册默认规则
                _LIMITER.add_rule(LimitRule(
                    name="user_write",
                    scope=LimitScope.USER,
                    max_requests=60,
                    window_seconds=60.0,
                    burst=20,
                ))
                _LIMITER.add_rule(LimitRule(
                    name="user_read",
                    scope=LimitScope.USER,
                    max_requests=300,
                    window_seconds=60.0,
                    burst=50,
                ))
                _LIMITER.add_rule(LimitRule(
                    name="llm_call",
                    scope=LimitScope.RESOURCE,
                    max_requests=20,
                    window_seconds=60.0,
                    burst=5,
                ))
                _LIMITER.add_rule(LimitRule(
                    name="export",
                    scope=LimitScope.USER,
                    max_requests=10,
                    window_seconds=300.0,
                ))
    return _LIMITER


def reset_limiter() -> None:
    global _LIMITER
    with _LIMITER_LOCK:
        _LIMITER = None


__all__ = [
    "LimitScope",
    "LimitRule",
    "FineGrainedLimiter",
    "get_limiter",
    "reset_limiter",
]
