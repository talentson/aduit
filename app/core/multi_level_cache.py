"""R173: 多级缓存层(L1 内存 + L2 Redis) + 智能失效。

特性:
  - L1: 进程内 LRU(微秒级)
  - L2: Redis(毫秒级)
  - 写穿透/失效广播
  - TTL + 主动失效
  - 统计(命中率/平均耗时)
"""
from __future__ import annotations

import asyncio
import json
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

try:
    import redis.asyncio as aioredis
    HAS_REDIS = True
except ImportError:
    HAS_REDIS = False


@dataclass
class CacheEntry:
    """缓存条目。"""

    value: Any
    expires_at: float
    created_at: float = field(default_factory=time.time)
    hits: int = 0
    tags: set[str] = field(default_factory=set)


@dataclass
class CacheStats:
    """缓存统计。"""

    l1_hits: int = 0
    l1_misses: int = 0
    l2_hits: int = 0
    l2_misses: int = 0
    l3_hits: int = 0
    l3_misses: int = 0
    sets: int = 0
    invalidations: int = 0
    errors: int = 0

    @property
    def hit_rate(self) -> float:
        total = self.l1_hits + self.l1_misses
        if not total:
            return 0.0
        return self.l1_hits / total


class MultiLevelCache:
    """多级缓存(L1 + L2 + 可选 L3)。"""

    def __init__(
        self,
        *,
        l1_max_size: int = 1000,
        l1_ttl_sec: float = 60.0,
        l2_url: str = "",
        l2_ttl_sec: float = 300.0,
        l3_url: str = "",
        l3_ttl_sec: float = 3600.0,
    ) -> None:
        self.l1_max_size = l1_max_size
        self.l1_ttl_sec = l1_ttl_sec
        self.l2_ttl_sec = l2_ttl_sec
        self.l3_ttl_sec = l3_ttl_sec
        # L1 内存 LRU
        self._l1: OrderedDict[str, CacheEntry] = OrderedDict()
        self._lock = asyncio.Lock()
        self._stats = CacheStats()
        # L2 Redis
        self._l2: aioredis.Redis | None = None
        if l2_url and HAS_REDIS:
            try:
                self._l2 = aioredis.from_url(l2_url, decode_responses=True)
            except Exception:
                self._l2 = None
        # L3(预留,例如外部 CDN/共享内存)
        self._l3: aioredis.Redis | None = None
        if l3_url and HAS_REDIS and l3_url != l2_url:
            try:
                self._l3 = aioredis.from_url(l3_url, decode_responses=True)
            except Exception:
                self._l3 = None
        # 标签索引(用于批量失效)
        self._tag_index: dict[str, set[str]] = {}

    async def get(self, key: str) -> Any | None:
        """多级查找。"""
        now = time.time()
        # L1
        async with self._lock:
            entry = self._l1.get(key)
            if entry is not None and entry.expires_at > now:
                entry.hits += 1
                self._l1.move_to_end(key)
                self._stats.l1_hits += 1
                return entry.value
            if entry is not None:
                del self._l1[key]
            self._stats.l1_misses += 1
        # L2
        if self._l2 is not None:
            try:
                raw = await self._l2.get(key)
                if raw is not None:
                    self._stats.l2_hits += 1
                    value = json.loads(raw)
                    # 回填 L1
                    await self._set_l1(key, value, self.l1_ttl_sec)
                    return value
                self._stats.l2_misses += 1
            except Exception:
                self._stats.errors += 1
        # L3
        if self._l3 is not None:
            try:
                raw = await self._l3.get(key)
                if raw is not None:
                    self._stats.l3_hits += 1
                    value = json.loads(raw)
                    await self._set_l1(key, value, self.l1_ttl_sec)
                    if self._l2 is not None:
                        await self._l2.set(
                            key, json.dumps(value, ensure_ascii=False),
                            ex=int(self.l2_ttl_sec),
                        )
                    return value
                self._stats.l3_misses += 1
            except Exception:
                self._stats.errors += 1
        return None

    async def set(
        self,
        key: str,
        value: Any,
        *,
        ttl: float | None = None,
        tags: list[str] | None = None,
    ) -> None:
        """写入所有级别。"""
        ttl = ttl or self.l1_ttl_sec
        await self._set_l1(key, value, ttl, tags or [])
        if self._l2 is not None:
            try:
                await self._l2.set(
                    key, json.dumps(value, ensure_ascii=False, default=str),
                    ex=int(self.l2_ttl_sec),
                )
            except Exception:
                self._stats.errors += 1
        if self._l3 is not None:
            try:
                await self._l3.set(
                    key, json.dumps(value, ensure_ascii=False, default=str),
                    ex=int(self.l3_ttl_sec),
                )
            except Exception:
                self._stats.errors += 1
        self._stats.sets += 1

    async def _set_l1(
        self, key: str, value: Any, ttl: float, tags: list[str] = None,
    ) -> None:
        async with self._lock:
            self._l1[key] = CacheEntry(
                value=value, expires_at=time.time() + ttl,
                tags=set(tags or []),
            )
            self._l1.move_to_end(key)
            while len(self._l1) > self.l1_max_size:
                self._l1.popitem(last=False)
            # 标签索引
            for tag in tags or []:
                self._tag_index.setdefault(tag, set()).add(key)

    async def delete(self, key: str) -> None:
        """删除单 key。"""
        async with self._lock:
            entry = self._l1.pop(key, None)
            if entry:
                for tag in entry.tags:
                    if tag in self._tag_index:
                        self._tag_index[tag].discard(key)
        if self._l2 is not None:
            try:
                await self._l2.delete(key)
            except Exception:
                pass
        if self._l3 is not None:
            try:
                await self._l3.delete(key)
            except Exception:
                pass
        self._stats.invalidations += 1

    async def invalidate_tag(self, tag: str) -> int:
        """按 tag 批量失效。"""
        async with self._lock:
            keys = list(self._tag_index.get(tag, set()))
            for k in keys:
                self._l1.pop(k, None)
            self._tag_index.pop(tag, None)
        if self._l2 is not None:
            try:
                if keys:
                    await self._l2.delete(*keys)
            except Exception:
                pass
        if self._l3 is not None:
            try:
                if keys:
                    await self._l3.delete(*keys)
            except Exception:
                pass
        self._stats.invalidations += len(keys)
        return len(keys)

    async def clear(self) -> None:
        """清空所有级别。"""
        async with self._lock:
            self._l1.clear()
            self._tag_index.clear()
        if self._l2 is not None:
            try:
                await self._l2.flushdb()
            except Exception:
                pass
        if self._l3 is not None:
            try:
                await self._l3.flushdb()
            except Exception:
                pass

    async def get_or_set(
        self,
        key: str,
        loader: Callable[[], Awaitable[Any]],
        *,
        ttl: float | None = None,
        tags: list[str] | None = None,
    ) -> Any:
        """缓存穿透保护:获取或计算。"""
        value = await self.get(key)
        if value is not None:
            return value
        value = await loader()
        await self.set(key, value, ttl=ttl, tags=tags)
        return value

    def stats(self) -> dict[str, Any]:
        total_lookups = (
            self._stats.l1_hits + self._stats.l1_misses
        )
        return {
            "l1_size": len(self._l1),
            "l1_max_size": self.l1_max_size,
            "l1_hits": self._stats.l1_hits,
            "l1_misses": self._stats.l1_misses,
            "l1_hit_rate": (
                self._stats.l1_hits / total_lookups if total_lookups else 0
            ),
            "l2_hits": self._stats.l2_hits,
            "l2_misses": self._stats.l2_misses,
            "l3_hits": self._stats.l3_hits,
            "l3_misses": self._stats.l3_misses,
            "sets": self._stats.sets,
            "invalidations": self._stats.invalidations,
            "errors": self._stats.errors,
            "l2_enabled": self._l2 is not None,
            "l3_enabled": self._l3 is not None,
        }

    async def close(self) -> None:
        if self._l2 is not None:
            try:
                await self._l2.aclose()
            except Exception:
                pass
        if self._l3 is not None:
            try:
                await self._l3.aclose()
            except Exception:
                pass
