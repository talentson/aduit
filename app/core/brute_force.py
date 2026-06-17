"""暴力破解防护 (R93) — 登录/注册等敏感端点的失败计数与自动锁定。

特性:
  - 按 key(用户名/IP)分桶
  - 滑动窗口统计
  - 自动解锁(锁定期)
  - LRU 淘汰防止高基数攻击
  - 命中审计日志

用法:
    guard = BruteForceGuard()
    if guard.is_locked("user:admin", scope="login"):
        raise ForbiddenError("账户已被临时锁定")
    ...
    if login_failed:
        guard.record_failure("user:admin", scope="login")
"""
from __future__ import annotations

import threading
import time
from collections import OrderedDict, deque
from typing import Any


class BruteForceGuard:
    """暴力破解防护。"""

    def __init__(
        self,
        max_failures: int = 5,
        window_seconds: int = 60,
        lockout_seconds: int = 300,
        max_keys: int = 20_000,
    ) -> None:
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self.lockout_seconds = lockout_seconds
        self.max_keys = max_keys
        self._lock = threading.Lock()
        # key -> (failures, locked_until, last_failure)
        self._buckets: "OrderedDict[str, dict[str, Any]]" = OrderedDict()
        self._last_gc = 0.0
        self._gc_interval = 30.0
        # 统计
        self._total_failures = 0
        self._total_lockouts = 0
        self._total_unlocks = 0

    def _key(self, identity: str, scope: str) -> str:
        return f"{scope}:{identity}"

    def is_locked(self, identity: str, scope: str = "login") -> bool:
        """检查是否处于锁定状态。"""
        if not identity:
            return False
        k = self._key(identity, scope)
        now = time.time()
        with self._lock:
            bucket = self._buckets.get(k)
            if not bucket:
                return False
            locked_until = bucket.get("locked_until", 0.0) or 0.0
            if locked_until > now:
                # 还在锁定期
                self._buckets.move_to_end(k)
                return True
            # 已过锁定期 → 自动解锁
            if locked_until and locked_until <= now:
                bucket["locked_until"] = 0.0
                bucket["failures"] = 0
                bucket["unlocked_at"] = now
                self._total_unlocks += 1
            self._buckets.move_to_end(k)
            return False

    def lockout_remaining(self, identity: str, scope: str = "login") -> float:
        """返回剩余锁定秒数(未锁定时返回 0)。"""
        k = self._key(identity, scope)
        now = time.time()
        with self._lock:
            bucket = self._buckets.get(k)
            if not bucket:
                return 0.0
            locked_until = bucket.get("locked_until", 0.0) or 0.0
            if locked_until > now:
                return locked_until - now
            return 0.0

    def record_failure(
        self, identity: str, scope: str = "login", now: float | None = None
    ) -> dict[str, Any]:
        """记录一次失败,达到阈值则锁定。

        Returns:
            {"failures": int, "locked": bool, "locked_until": float}
        """
        if not identity:
            return {"failures": 0, "locked": False, "locked_until": 0.0}
        k = self._key(identity, scope)
        t = now if now is not None else time.time()
        with self._lock:
            bucket = self._buckets.get(k)
            if bucket is None:
                bucket = {
                    "failures": 0,
                    "failures_window": deque(maxlen=64),
                    "locked_until": 0.0,
                    "last_failure": 0.0,
                    "created_at": t,
                }
                self._buckets[k] = bucket
            else:
                self._buckets.move_to_end(k)

            # 滑动窗口:清理窗口外的失败时间戳
            window = bucket["failures_window"]
            cutoff = t - self.window_seconds
            while window and window[0] < cutoff:
                window.popleft()

            window.append(t)
            bucket["failures"] = len(window)
            bucket["last_failure"] = t
            self._total_failures += 1

            locked = False
            locked_until = 0.0
            if bucket["failures"] >= self.max_failures:
                locked_until = t + self.lockout_seconds
                bucket["locked_until"] = locked_until
                self._total_lockouts += 1
                locked = True

            # LRU 淘汰
            while len(self._buckets) > self.max_keys:
                self._buckets.popitem(last=False)

            return {
                "failures": bucket["failures"],
                "locked": locked,
                "locked_until": locked_until,
            }

    def record_success(self, identity: str, scope: str = "login") -> None:
        """记录一次成功,清空失败计数。"""
        k = self._key(identity, scope)
        with self._lock:
            bucket = self._buckets.get(k)
            if not bucket:
                return
            bucket["failures"] = 0
            bucket["failures_window"].clear()
            bucket["locked_until"] = 0.0
            self._buckets.move_to_end(k)

    def unlock(self, identity: str, scope: str = "login") -> None:
        """强制解锁(管理员操作)。"""
        k = self._key(identity, scope)
        with self._lock:
            bucket = self._buckets.get(k)
            if not bucket:
                return
            bucket["failures"] = 0
            bucket["failures_window"].clear()
            bucket["locked_until"] = 0.0
            self._total_unlocks += 1

    def _gc_expired(self, now: float) -> int:
        """清理长期未活跃的桶。"""
        ttl = self.lockout_seconds * 2
        cutoff = now - ttl
        removed = 0
        for k in list(self._buckets.keys()):
            bucket = self._buckets[k]
            last = bucket.get("last_failure", 0.0) or bucket.get("created_at", 0.0)
            locked_until = bucket.get("locked_until", 0.0) or 0.0
            # 既未在锁定期又长期无活动 → 清理
            if locked_until <= now and last < cutoff:
                self._buckets.pop(k, None)
                removed += 1
        return removed

    def gc(self, force: bool = False) -> int:
        now = time.time()
        if not force and (now - self._last_gc) < self._gc_interval:
            return 0
        with self._lock:
            self._last_gc = now
            return self._gc_expired(now)

    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "buckets": len(self._buckets),
                "max_keys": self.max_keys,
                "total_failures": self._total_failures,
                "total_lockouts": self._total_lockouts,
                "total_unlocks": self._total_unlocks,
                "config": {
                    "max_failures": self.max_failures,
                    "window_seconds": self.window_seconds,
                    "lockout_seconds": self.lockout_seconds,
                },
            }

    def clear(self) -> None:
        with self._lock:
            self._buckets.clear()
            self._total_failures = 0
            self._total_lockouts = 0
            self._total_unlocks = 0


# ─── 全局单例 ───
_DEFAULT: "BruteForceGuard | None" = None
_DEFAULT_LOCK = threading.Lock()


def get_guard() -> BruteForceGuard:
    global _DEFAULT
    if _DEFAULT is None:
        with _DEFAULT_LOCK:
            if _DEFAULT is None:
                _DEFAULT = BruteForceGuard()
    return _DEFAULT


def reset_guard() -> None:
    global _DEFAULT
    with _DEFAULT_LOCK:
        _DEFAULT = None


__all__ = ["BruteForceGuard", "get_guard", "reset_guard"]
