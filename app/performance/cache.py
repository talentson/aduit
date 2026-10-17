"""缓存原语 - Round 91。

提供 LRU、TTL 缓存及缓存键/装饰器等基础能力。
"""
from __future__ import annotations

import functools
import hashlib
import json
import threading
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from typing import Any, Generic, TypeVar

K = TypeVar("K")
V = TypeVar("V")


def make_key(*parts: Any, prefix: str = "") -> str:
    """构造稳定的缓存键。

    支持任意可序列化参数,使用 SHA-1 摘要确保长度可控。
    """
    if prefix:
        parts = (prefix, *parts)
    try:
        raw = json.dumps(parts, sort_keys=True, default=str, ensure_ascii=False)
    except TypeError:
        raw = repr(parts)
    digest = hashlib.sha1(raw.encode("utf-8"), usedforsecurity=False).hexdigest()
    return f"{prefix}:" * bool(prefix) + digest


class CacheBackend(Generic[K, V]):
    """缓存后端接口。"""

    def get(self, key: K) -> V | None: ...
    def set(self, key: K, value: V, ttl: float | None = None) -> None: ...
    def delete(self, key: K) -> bool: ...
    def clear(self) -> None: ...
    def stats(self) -> dict[str, Any]: ...


class LRUCache(CacheBackend[K, V]):
    """线程安全的 LRU 缓存。

    Args:
        max_size: 最大条目数
    """

    def __init__(self, max_size: int = 1024) -> None:
        if max_size <= 0:
            raise ValueError("max_size 必须为正数")
        self._max = max_size
        self._data: OrderedDict[K, V] = OrderedDict()
        self._lock = threading.RLock()
        self._hits = 0
        self._misses = 0
        self._evictions = 0

    def get(self, key: K) -> V | None:
        with self._lock:
            if key in self._data:
                self._data.move_to_end(key)
                self._hits += 1
                return self._data[key]
            self._misses += 1
            return None

    def set(self, key: K, value: V, ttl: float | None = None) -> None:
        with self._lock:
            self._data[key] = value
            self._data.move_to_end(key)
            while len(self._data) > self._max:
                self._data.popitem(last=False)
                self._evictions += 1

    def delete(self, key: K) -> bool:
        with self._lock:
            return self._data.pop(key, None) is not None

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self._hits = 0
            self._misses = 0
            self._evictions = 0

    def __len__(self) -> int:
        return len(self._data)

    def __contains__(self, key: K) -> bool:
        with self._lock:
            return key in self._data

    def stats(self) -> dict[str, Any]:
        with self._lock:
            total = self._hits + self._misses
            return {
                "size": len(self._data),
                "max_size": self._max,
                "hits": self._hits,
                "misses": self._misses,
                "evictions": self._evictions,
                "hit_rate": (self._hits / total) if total else 0.0,
            }


class TTLCache(CacheBackend[K, V]):
    """带过期时间的缓存。"""

    def __init__(self, max_size: int = 1024, default_ttl: float = 60.0) -> None:
        if max_size <= 0:
            raise ValueError("max_size 必须为正数")
        self._max = max_size
        self._default_ttl = default_ttl
        self._data: dict[K, tuple[V, float]] = {}
        self._lock = threading.RLock()
        self._hits = 0
        self._misses = 0
        self._evictions = 0
        self._expirations = 0

    def _now(self) -> float:
        return time.monotonic()

    def get(self, key: K) -> V | None:
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                self._misses += 1
                return None
            value, expire_at = entry
            if expire_at < self._now():
                self._data.pop(key, None)
                self._expirations += 1
                self._misses += 1
                return None
            self._hits += 1
            return value

    def set(self, key: K, value: V, ttl: float | None = None) -> None:
        with self._lock:
            expire_at = self._now() + (ttl if ttl is not None else self._default_ttl)
            self._data[key] = (value, expire_at)
            # 仅在超过容量时清理过期项
            if len(self._data) > self._max:
                self._evict_expired()
            while len(self._data) > self._max:
                # 删最早的
                oldest = next(iter(self._data))
                self._data.pop(oldest)
                self._evictions += 1

    def delete(self, key: K) -> bool:
        with self._lock:
            return self._data.pop(key, None) is not None

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self._hits = 0
            self._misses = 0
            self._evictions = 0
            self._expirations = 0

    def _evict_expired(self) -> None:
        now = self._now()
        expired = [k for k, (_, exp) in self._data.items() if exp < now]
        for k in expired:
            self._data.pop(k, None)
            self._expirations += 1

    def __len__(self) -> int:
        return len(self._data)

    def stats(self) -> dict[str, Any]:
        with self._lock:
            total = self._hits + self._misses
            return {
                "size": len(self._data),
                "max_size": self._max,
                "hits": self._hits,
                "misses": self._misses,
                "evictions": self._evictions,
                "expirations": self._expirations,
                "hit_rate": (self._hits / total) if total else 0.0,
            }


# ─── 装饰器 ───
def cached(
    cache: CacheBackend,
    prefix: str = "",
    ttl: float | None = None,
    key_fn: Callable[..., Any] | None = None,
) -> Callable[[Callable[..., V]], Callable[..., V]]:
    """同步函数缓存装饰器。"""

    def decorator(func: Callable[..., V]) -> Callable[..., V]:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> V:
            if key_fn:
                key = key_fn(*args, **kwargs)
            else:
                key = make_key(*args, *sorted(kwargs.items()), prefix=prefix)
            hit = cache.get(key)
            if hit is not None:
                return hit
            value = func(*args, **kwargs)
            cache.set(key, value, ttl=ttl)
            return value

        return wrapper

    return decorator


def memoize(max_size: int = 256) -> Callable[[Callable[..., V]], Callable[..., V]]:
    """LRU memoize 装饰器,无参数缓存。"""

    def decorator(func: Callable[..., V]) -> Callable[..., V]:
        cache: LRUCache = LRUCache(max_size=max_size)

        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> V:
            key = make_key(args, kwargs, prefix=func.__name__)
            hit = cache.get(key)
            if hit is not None:
                return hit
            value = func(*args, **kwargs)
            cache.set(key, value)
            return value

        wrapper.cache = cache  # type: ignore[attr-defined]
        return wrapper

    return decorator


# ─── 异步装饰器 ───
def async_cached(
    cache: CacheBackend,
    prefix: str = "",
    ttl: float | None = None,
) -> Callable[[Callable[..., Awaitable[V]]], Callable[..., Awaitable[V]]]:
    """异步函数缓存装饰器。"""

    def decorator(func: Callable[..., Awaitable[V]]) -> Callable[..., Awaitable[V]]:
        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> V:
            key = make_key(args, sorted(kwargs.items()), prefix=prefix or func.__name__)
            hit = cache.get(key)
            if hit is not None:
                return hit
            value = await func(*args, **kwargs)
            cache.set(key, value, ttl=ttl)
            return value

        return wrapper

    return decorator


__all__ = [
    "CacheBackend",
    "LRUCache",
    "TTLCache",
    "cached",
    "async_cached",
    "make_key",
    "memoize",
]
