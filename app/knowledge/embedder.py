"""Embedding 抽象层 - Round 33 增强。

特性:
  - LRU 缓存(进程内)
  - 批量 embedding 接口
  - 与 LLM provider 解耦
  - 失败 fallback 到零向量
"""
from __future__ import annotations

import hashlib
from collections import OrderedDict
from threading import Lock
from typing import Any, Protocol


class Embedder(Protocol):
    """Embedding 协议 - 任意实现者只需提供 embed/embed_batch。"""

    async def embed(self, text: str) -> list[float]: ...
    async def embed_batch(self, texts: list[str]) -> list[list[float]]: ...
    @property
    def dimension(self) -> int: ...


class CachedEmbedder:
    """带 LRU 缓存的 Embedding 包装器。"""

    def __init__(self, embedder: Embedder, max_size: int = 1024, default_dimension: int = 384):
        self._embedder = embedder
        self._max_size = max_size
        self._default_dimension = default_dimension
        self._cache: OrderedDict[str, list[float]] = OrderedDict()
        self._lock = Lock()
        self.hits = 0
        self.misses = 0

    def _key(self, text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]

    async def embed(self, text: str) -> list[float]:
        key = self._key(text)
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                self.hits += 1
                return self._cache[key]
        # 不在锁内 await - 避免长时间持有
        try:
            vec = await self._embedder.embed(text)
        except Exception:
            vec = [0.0] * self._default_dimension
        with self._lock:
            if key not in self._cache:
                if len(self._cache) >= self._max_size:
                    self._cache.popitem(last=False)
                self._cache[key] = vec
            self.misses += 1
        return vec

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        results: list[list[float]] = []
        # 先命中缓存的部分
        to_compute: list[tuple[int, str]] = []
        with self._lock:
            for i, t in enumerate(texts):
                key = self._key(t)
                if key in self._cache:
                    self._cache.move_to_end(key)
                    results.append(self._cache[key])
                    self.hits += 1
                else:
                    results.append([])  # 占位
                    to_compute.append((i, t))
        # 计算缺失部分
        if to_compute:
            try:
                computed = await self._embedder.embed_batch([t for _, t in to_compute])
            except Exception:
                # 失败 → 逐个 fallback
                computed = []
                for _, t in to_compute:
                    try:
                        computed.append(await self._embedder.embed(t))
                    except Exception:
                        computed.append([0.0] * self._default_dimension)
            with self._lock:
                for (i, t), vec in zip(to_compute, computed):
                    results[i] = vec
                    key = self._key(t)
                    if key not in self._cache:
                        if len(self._cache) >= self._max_size:
                            self._cache.popitem(last=False)
                        self._cache[key] = vec
                    self.misses += 1
        return results

    @property
    def dimension(self) -> int:
        return getattr(self._embedder, "dimension", self._default_dimension)

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "size": len(self._cache),
                "max_size": self._max_size,
                "hits": self.hits,
                "misses": self.misses,
            }

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()
        self.hits = 0
        self.misses = 0


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """计算余弦相似度。"""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = 0.0
    na = 0.0
    nb = 0.0
    for x, y in zip(a, b):
        dot += x * y
        na += x * x
        nb += y * y
    if na == 0.0 or nb == 0.0:
        return 0.0
    import math
    return dot / (math.sqrt(na) * math.sqrt(nb))


__all__ = ["Embedder", "CachedEmbedder", "cosine_similarity"]
