"""LLM 响应缓存 - 减少重复请求,降低成本。

Round 24 增强:
  - 进程内 LRU 缓存
  - 基于请求内容哈希
  - 支持 TTL 与容量上限
  - 命中率统计
"""
from __future__ import annotations

import hashlib
import json
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from threading import Lock
from typing import Any

from app.infrastructure.llm.types import LLMResponse


def _make_key(messages: list[dict], temperature: float, model: str | None) -> str:
    """生成缓存键 - 基于消息内容 + 温度 + 模型。"""
    payload = {
        "messages": messages,
        "temperature": round(temperature, 3),
        "model": model or "",
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


@dataclass
class CacheStats:
    """缓存统计。"""

    hits: int = 0
    misses: int = 0
    evictions: int = 0
    inserts: int = 0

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
            "hit_rate": round(self.hit_rate, 4),
            "size": 0,  # 外部填充
        }


@dataclass
class _Entry:
    response: LLMResponse
    expires_at: float
    inserted_at: float = field(default_factory=time.time)


class LLMCache:
    """LLM 响应缓存(线程安全 LRU)。"""

    def __init__(self, max_size: int = 256, default_ttl: float = 300.0, enabled: bool = True):
        self.max_size = max_size
        self.default_ttl = default_ttl
        self.enabled = enabled
        self._store: OrderedDict[str, _Entry] = OrderedDict()
        self._lock = Lock()
        self.stats = CacheStats()

    def get(self, messages: list[dict], temperature: float, model: str | None) -> LLMResponse | None:
        if not self.enabled:
            return None
        key = _make_key(messages, temperature, model)
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                self.stats.misses += 1
                return None
            if entry.expires_at > 0 and time.time() > entry.expires_at:
                del self._store[key]
                self.stats.misses += 1
                return None
            # 命中,移动到末尾(LRU)
            self._store.move_to_end(key)
            self.stats.hits += 1
            # 返回的副本标记 cached=True
            cached = LLMResponse(
                content=entry.response.content,
                model=entry.response.model,
                provider=entry.response.provider,
                usage=entry.response.usage,
                finish_reason=entry.response.finish_reason,
                request_id=entry.response.request_id,
                duration_ms=entry.response.duration_ms,
                cached=True,
                raw=entry.response.raw,
            )
            return cached

    def set(
        self,
        messages: list[dict],
        temperature: float,
        model: str | None,
        response: LLMResponse,
        ttl: float | None = None,
    ) -> None:
        if not self.enabled:
            return
        key = _make_key(messages, temperature, model)
        effective_ttl = ttl if ttl is not None else self.default_ttl
        expires_at = (time.time() + effective_ttl) if effective_ttl > 0 else 0
        with self._lock:
            # 已存在则更新
            if key in self._store:
                self._store[key] = _Entry(response=response, expires_at=expires_at)
                self._store.move_to_end(key)
                return
            # 容量满 → 淘汰最久未使用
            if len(self._store) >= self.max_size:
                self._store.popitem(last=False)
                self.stats.evictions += 1
            self._store[key] = _Entry(response=response, expires_at=expires_at)
            self.stats.inserts += 1

    def invalidate(self, pattern: str | None = None) -> int:
        """失效缓存 - pattern 为前缀匹配(None 则全清)。"""
        with self._lock:
            if pattern is None:
                n = len(self._store)
                self._store.clear()
                return n
            keys = [k for k in self._store if k.startswith(pattern)]
            for k in keys:
                del self._store[k]
            return len(keys)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            d = self.stats.to_dict()
            d["size"] = len(self._store)
            d["max_size"] = self.max_size
            d["enabled"] = self.enabled
            return d

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
        self.stats = CacheStats()


__all__ = ["LLMCache", "CacheStats"]
