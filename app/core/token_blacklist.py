"""令牌黑名单 (R92) — 支持 token 主动吊销/到期回收。

设计目标:
  - JWT 本身无状态,但需要支持主动登出、踢人、密码重置后吊销
  - 黑名单基于 jti,O(1) 查询
  - 自动清理过期条目,避免内存泄漏
  - 单进程内存模式(可对接 Redis)

用法:
    from app.core.token_blacklist import get_blacklist
    bl = get_blacklist()
    bl.add(jti, exp_ts, reason="logout")
    if bl.is_revoked(jti):
        raise AuthError("token has been revoked")
"""
from __future__ import annotations

import threading
import time
from collections import OrderedDict
from typing import Any


class TokenBlacklist:
    """基于 jti 的令牌黑名单。"""

    def __init__(self, max_size: int = 50_000) -> None:
        self._lock = threading.Lock()
        # OrderedDict 保证插入顺序,可按 LRU 淘汰
        self._revoked: "OrderedDict[str, dict[str, Any]]" = OrderedDict()
        self._max_size = max_size
        self._last_gc = 0.0
        self._gc_interval = 30.0
        self._total_revoked = 0
        self._total_hits = 0

    # ─── 写入 ───
    def add(
        self,
        jti: str,
        exp_ts: float | None = None,
        reason: str = "manual",
        actor_id: str | None = None,
    ) -> None:
        """添加 jti 到黑名单。"""
        if not jti:
            return
        with self._lock:
            # 重复添加只更新 reason
            if jti in self._revoked:
                entry = self._revoked[jti]
                entry["reason"] = reason
                entry["revoked_at"] = time.time()
            else:
                self._revoked[jti] = {
                    "jti": jti,
                    "exp_ts": float(exp_ts) if exp_ts else 0.0,
                    "reason": reason,
                    "revoked_at": time.time(),
                    "actor_id": actor_id,
                }
                self._total_revoked += 1
            # LRU: 最新操作放末尾
            self._revoked.move_to_end(jti)
            # 字典维度 LRU 淘汰
            while len(self._revoked) > self._max_size:
                self._revoked.popitem(last=False)

    # ─── 查询 ───
    def is_revoked(self, jti: str) -> bool:
        """检查 jti 是否被吊销。命中计数。"""
        if not jti:
            return False
        with self._lock:
            entry = self._revoked.get(jti)
            if entry is None:
                return False
            self._total_hits += 1
            # 主动访问 → 移到末尾
            self._revoked.move_to_end(jti)
            return True

    # ─── 清理 ───
    def _gc_expired(self, now: float) -> int:
        """清理已过期的条目,返回清理数量。"""
        removed = 0
        for jti in list(self._revoked.keys()):
            entry = self._revoked[jti]
            exp = entry.get("exp_ts", 0.0) or 0.0
            if exp and exp < now:
                self._revoked.pop(jti, None)
                removed += 1
        return removed

    def gc(self, force: bool = False) -> int:
        """周期性清理过期条目。force=True 无视间隔。"""
        now = time.time()
        if not force and (now - self._last_gc) < self._gc_interval:
            return 0
        with self._lock:
            self._last_gc = now
            return self._gc_expired(now)

    # ─── 统计 ───
    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "size": len(self._revoked),
                "max_size": self._max_size,
                "total_revoked": self._total_revoked,
                "total_hits": self._total_hits,
            }

    def clear(self) -> None:
        """清空(测试用)。"""
        with self._lock:
            self._revoked.clear()
            self._total_revoked = 0
            self._total_hits = 0


# ─── 全局单例 ───
_DEFAULT: "TokenBlacklist | None" = None
_DEFAULT_LOCK = threading.Lock()


def get_blacklist() -> TokenBlacklist:
    global _DEFAULT
    if _DEFAULT is None:
        with _DEFAULT_LOCK:
            if _DEFAULT is None:
                _DEFAULT = TokenBlacklist()
    return _DEFAULT


def reset_blacklist() -> None:
    """重置全局黑名单(测试用)。"""
    global _DEFAULT
    with _DEFAULT_LOCK:
        _DEFAULT = None


__all__ = ["TokenBlacklist", "get_blacklist", "reset_blacklist"]
