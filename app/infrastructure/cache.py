"""In-memory LRU + TTL cache (R8).

特性:
  - LRU 淘汰(达到 max_size 触发)
  - 过期清理(后台 sweep + 惰性过期)
  - 指标采集:hit / miss / eviction / size
  - 协程安全(单实例 + asyncio.Lock)
  - 估算内存占用(getsizeof 深度估算)
"""
from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from typing import Any


def _deep_sizeof(obj: Any, seen: set | None = None) -> int:
    """粗略估算对象字节数(递归容器)。"""
    if seen is None:
        seen = set()
    oid = id(obj)
    if oid in seen:
        return 0
    seen.add(oid)
    size = 0
    try:
        size = __import__("sys").getsizeof(obj)
    except Exception:
        size = 64
    if isinstance(obj, dict):
        for k, v in obj.items():
            size += _deep_sizeof(k, seen) + _deep_sizeof(v, seen)
    elif isinstance(obj, (list, tuple, set, frozenset)):
        for it in obj:
            size += _deep_sizeof(it, seen)
    return size


class Cache:
    """Simple in-memory LRU + TTL cache (R8).

    Args:
        max_size:           LRU 容量(条目数);0 表示不限制
        default_ttl:        默认 TTL(秒);0 表示不过期
        sweep_interval:     后台清理周期(秒);0 禁用
    """

    def __init__(
        self,
        max_size: int = 1000,
        default_ttl: int = 300,
        sweep_interval: int = 60,
    ):
        self._store: OrderedDict[str, tuple[Any, float]] = OrderedDict()
        self._max_size = max_size
        self._default_ttl = default_ttl
        self._sweep_interval = sweep_interval
        self._lock = asyncio.Lock()
        # 指标
        self._hits: int = 0
        self._misses: int = 0
        self._evictions: int = 0
        self._expired: int = 0
        self._sets: int = 0
        self._sweeps: int = 0
        # 后台 sweep 任务
        self._sweep_task: asyncio.Task | None = None
        self._closed: bool = False

    # ─── 基础 CRUD ───

    async def get(self, key: str) -> Any | None:
        async with self._lock:
            item = self._store.get(key)
            if item is None:
                self._misses += 1
                return None
            value, expiry = item
            if expiry != 0 and time.time() >= expiry:
                del self._store[key]
                self._expired += 1
                self._misses += 1
                return None
            # LRU:移到最后表示最近使用
            self._store.move_to_end(key)
            self._hits += 1
            return value

    async def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        async with self._lock:
            if ttl is not None and ttl <= 0:
                return  # 跳过过期条目
            effective_ttl = self._default_ttl if ttl is None else ttl
            expiry = (time.time() + effective_ttl) if effective_ttl > 0 else 0
            self._store[key] = (value, expiry)
            self._store.move_to_end(key)
            self._sets += 1
            # LRU 淘汰
            if self._max_size > 0:
                while len(self._store) > self._max_size:
                    self._store.popitem(last=False)
                    self._evictions += 1

    async def delete(self, key: str) -> None:
        async with self._lock:
            self._store.pop(key, None)

    async def clear(self) -> None:
        async with self._lock:
            self._store.clear()
            self._evictions += 0  # 主动清空不计入 eviction

    # ─── 后台清理 ───

    async def _sweep_loop(self) -> None:
        """定期清理过期条目(默认 60s)。"""
        while not self._closed:
            try:
                await asyncio.sleep(self._sweep_interval)
                await self._sweep()
            except asyncio.CancelledError:
                break
            except Exception:
                # 静默失败,不影响业务
                pass

    async def _sweep(self) -> int:
        """单次过期清理,返回清理数。"""
        if self._closed:
            return 0
        async with self._lock:
            now = time.time()
            expired_keys = [k for k, (_, exp) in self._store.items() if exp != 0 and now >= exp]
            for k in expired_keys:
                self._store.pop(k, None)
                self._expired += 1
            self._sweeps += 1
            return len(expired_keys)

    async def start(self) -> None:
        """启动后台 sweep 任务(幂等)。"""
        if self._sweep_task is not None and not self._sweep_task.done():
            return
        if self._sweep_interval > 0:
            self._sweep_task = asyncio.create_task(self._sweep_loop(), name="cache-sweep")

    async def aclose(self) -> None:
        """关闭后台任务并清空。"""
        self._closed = True
        if self._sweep_task is not None:
            self._sweep_task.cancel()
            try:
                await self._sweep_task
            except (asyncio.CancelledError, Exception):
                pass
            self._sweep_task = None
        async with self._lock:
            self._store.clear()

    # ─── 健康检查 + 指标 ───

    async def health(self) -> dict:
        size = len(self._store)
        approx_bytes = _deep_sizeof(dict(self._store)) if size else 0
        return {
            "status": "healthy" if not self._closed else "unavailable",
            "items": size,
            "max_size": self._max_size,
            "approx_bytes": approx_bytes,
            "sweep_running": self._sweep_task is not None and not self._sweep_task.done(),
        }

    def stats(self) -> dict:
        total = self._hits + self._misses
        hit_rate = (self._hits / total) if total else 0.0
        return {
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": round(hit_rate, 4),
            "sets": self._sets,
            "evictions": self._evictions,
            "expired": self._expired,
            "sweeps": self._sweeps,
            "size": len(self._store),
            "max_size": self._max_size,
            "default_ttl": self._default_ttl,
        }

    def reset_metrics(self) -> None:
        """测试/管理用,重置累计指标(不清数据)。"""
        self._hits = 0
        self._misses = 0
        self._evictions = 0
        self._expired = 0
        self._sets = 0
        self._sweeps = 0


# ─── 全局单例 ───

_cache_instance: Cache | None = None


def get_cache() -> Cache:
    """获取全局缓存单例。"""
    global _cache_instance
    if _cache_instance is None:
        _cache_instance = Cache()
        register_cache(_cache_instance)  # R14: H-13 - register for coordinated invalidation
    return _cache_instance


def reset_cache() -> None:
    """重置全局缓存(测试用)。"""
    global _cache_instance
    _cache_instance = None


# R14: H-13 - Coordinated cache invalidation registry.
# Different cache instances (Cache, LLMCache, CachedEmbedder) may hold
# inconsistent state. This registry lets callers clear all caches at once
# to restore consistency after writes that span cache boundaries.
_registered_caches: list[Any] = []


def register_cache(cache: Any) -> None:
    """R14: H-13 - Register a cache instance for coordinated invalidation.

    Any cache object with a clear() method (sync or async) may register.
    Duplicate registrations of the same object are ignored.
    """
    if cache not in _registered_caches:
        _registered_caches.append(cache)


async def clear_all_caches() -> dict[str, int]:
    """R14: H-13 - Clear all registered caches to ensure consistency.

    Handles both sync and async clear() methods. Returns a dict mapping
    cache class name to 1 (cleared) or 0 (failed).
    """
    cleared: dict[str, int] = {}
    for cache in list(_registered_caches):
        name = type(cache).__name__
        try:
            clear_fn = getattr(cache, "clear", None)
            if clear_fn is None:
                continue
            result = clear_fn()
            if asyncio.iscoroutine(result):
                await result
            cleared[name] = 1
        except Exception:
            cleared[name] = 0
    return cleared


__all__ = ["Cache", "get_cache", "reset_cache", "register_cache", "clear_all_caches"]
