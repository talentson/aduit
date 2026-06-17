"""报告 LRU 缓存 - Round 48 增强。

比原 _TTLCache 更精细:
  - 真正的 LRU(按访问顺序)
  - 多级 TTL(基于内容敏感度)
  - 命中率统计
  - 批量失效
"""
from __future__ import annotations

import time
from collections import OrderedDict
from dataclasses import dataclass, field
from threading import Lock
from typing import Any


@dataclass
class CacheStats:
    """缓存统计。"""

    hits: int = 0
    misses: int = 0
    evictions: int = 0
    inserts: int = 0
    invalidations: int = 0

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return self.hits / total if total > 0 else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "hits": self.hits,
            "misses": self.misses,
            "evictions": self.evictions,
            "inserts": self.inserts,
            "invalidations": self.invalidations,
            "hit_rate": round(self.hit_rate, 4),
        }


class ReportLRUCache:
    """线程安全的 LRU + TTL 缓存。"""

    def __init__(self, max_size: int = 100, default_ttl: float = 300.0):
        self.max_size = max_size
        self.default_ttl = default_ttl
        self._store: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self._lock = Lock()
        self.stats = CacheStats()

    def get(self, key: str) -> Any | None:
        with self._lock:
            entry = self._store.get(key)
            if not entry:
                self.stats.misses += 1
                return None
            expiry, value = entry
            if expiry > 0 and time.time() > expiry:
                del self._store[key]
                self.stats.misses += 1
                return None
            # LRU:移动到末尾
            self._store.move_to_end(key)
            self.stats.hits += 1
            return value

    def set(self, key: str, value: Any, ttl: float | None = None) -> None:
        effective_ttl = ttl if ttl is not None else self.default_ttl
        expiry = (time.time() + effective_ttl) if effective_ttl > 0 else 0
        with self._lock:
            if key in self._store:
                self._store[key] = (expiry, value)
                self._store.move_to_end(key)
                return
            if len(self._store) >= self.max_size:
                self._store.popitem(last=False)
                self.stats.evictions += 1
            self._store[key] = (expiry, value)
            self.stats.inserts += 1

    def invalidate(self, key: str) -> bool:
        with self._lock:
            if key in self._store:
                del self._store[key]
                self.stats.invalidations += 1
                return True
            return False

    def invalidate_prefix(self, prefix: str) -> int:
        with self._lock:
            keys = [k for k in self._store if k.startswith(prefix)]
            for k in keys:
                del self._store[k]
            self.stats.invalidations += len(keys)
            return len(keys)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
        self.stats = CacheStats()

    def size(self) -> int:
        with self._lock:
            return len(self._store)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            d = self.stats.to_dict()
            d["size"] = len(self._store)
            d["max_size"] = self.max_size
            d["default_ttl"] = self.default_ttl
            return d


# ─── 全局报告缓存(进程级) ───
_global_cache: ReportLRUCache | None = None


def get_report_cache() -> ReportLRUCache:
    """获取全局报告缓存。"""
    global _global_cache
    if _global_cache is None:
        _global_cache = ReportLRUCache(max_size=100, default_ttl=300.0)
    return _global_cache


def reset_report_cache() -> None:
    """重置全局缓存(供测试)。"""
    global _global_cache
    _global_cache = None


__all__ = ["ReportLRUCache", "CacheStats", "get_report_cache", "reset_report_cache"]
