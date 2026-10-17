"""Embedding 抽象层 - Round 33 + 知识库升级增强。

特性:
  - LRU 缓存(进程内)
  - 批量 embedding 接口
  - 与 LLM provider 解耦
  - 失败 fallback 到零向量
  - SentenceTransformerEmbedder: 本地语义嵌入模型
  - HashEmbedding: 降级哈希嵌入
"""
from __future__ import annotations

import hashlib
import logging
import math
from collections import OrderedDict
from threading import Lock
from typing import Any, Protocol

logger = logging.getLogger(__name__)


class Embedder(Protocol):
    """Embedding 协议 - 任意实现者只需提供 embed/embed_batch。"""

    async def embed(self, text: str) -> list[float]: ...
    async def embed_batch(self, texts: list[str]) -> list[list[float]]: ...
    @property
    def dimension(self) -> int: ...


class CachedEmbedder:
    """带 LRU 缓存的 Embedding 包装器。

    R14: M-3 - All access to the internal _cache dict is guarded by
    threading.Lock to prevent race conditions in concurrent access.
    """

    def __init__(self, embedder: Embedder, max_size: int = 1024, default_dimension: int = 384):
        self._embedder = embedder
        self._max_size = max_size
        self._default_dimension = default_dimension
        self._cache: OrderedDict[str, list[float]] = OrderedDict()
        self._lock = Lock()  # R14: M-3 - thread-safe access to internal dict
        self.hits = 0
        self.misses = 0
        # R14: H-13 - register for coordinated cache invalidation
        try:
            from app.infrastructure.cache import register_cache
            register_cache(self)
        except Exception:
            pass

    def _key(self, text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]

    async def embed(self, text: str) -> list[float]:
        key = self._key(text)
        # R14: M-3 - all dict access guarded by self._lock
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                self.hits += 1
                return self._cache[key]
        # 不在锁内 await - 避免长时间持有
        try:
            vec = await self._embedder.embed(text)
        except Exception as e:
            logger.warning("Embedding生成失败，使用零向量降级: %s", e, exc_info=True)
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
        # R14: M-3 - all dict access guarded by self._lock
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
            except Exception as e:
                logger.warning("批量Embedding生成失败，尝试逐个生成: %s", e, exc_info=True)
                # 失败 → 逐个 fallback
                computed = []
                for i, t in to_compute:
                    try:
                        computed.append(await self._embedder.embed(t))
                    except Exception as e2:
                        logger.warning("单条Embedding生成失败(index=%d)，使用零向量降级: %s", i, e2)
                        computed.append([0.0] * self._default_dimension)
            with self._lock:
                for (i, t), vec in zip(to_compute, computed, strict=False):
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
        # R14: M-3 - all dict access guarded by self._lock
        with self._lock:
            return {
                "size": len(self._cache),
                "max_size": self._max_size,
                "hits": self.hits,
                "misses": self.misses,
            }

    def clear(self) -> None:
        # R14: M-3 - all dict access guarded by self._lock
        with self._lock:
            self._cache.clear()
        self.hits = 0
        self.misses = 0


class HashEmbedding:
    """基于 SHA256 哈希的伪嵌入 - 降级方案,无语义但保证维度一致。"""

    def __init__(self, dim: int = 384):
        self._dim = dim

    async def embed(self, text: str) -> list[float]:
        return self._hash_vector(text)

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [self._hash_vector(t) for t in texts]

    def _hash_vector(self, text: str) -> list[float]:
        h = hashlib.sha256(text.encode("utf-8")).digest()
        vec: list[float] = []
        for i in range(self._dim):
            byte_val = h[i % len(h)]
            bit_pos = (i // len(h)) % 8
            bit = (byte_val >> bit_pos) & 1
            vec.append(1.0 if bit else -1.0)
        norm = math.sqrt(sum(x * x for x in vec))
        if norm > 0:
            vec = [x / norm for x in vec]
        return vec

    @property
    def dimension(self) -> int:
        return self._dim


class SentenceTransformerEmbedder:
    """基于 sentence-transformers 的本地语义嵌入。

    使用 paraphrase-multilingual-MiniLM-L12-v2 模型(384维,多语言支持)。
    首次使用时自动加载模型,失败时抛出异常供上层降级。
    """

    def __init__(self, model_name: str = "paraphrase-multilingual-MiniLM-L12-v2"):
        self._model_name = model_name
        self._model: Any = None
        self._load_lock = Lock()
        self._dim = 384
        self._load_attempted = False

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        if self._load_attempted:
            raise RuntimeError("模型已尝试加载且失败,跳过重试")
        with self._load_lock:
            if self._model is not None:
                return
            self._load_attempted = True
            try:
                import os
                os.environ.setdefault("HF_HUB_OFFLINE", "1")
                os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
                os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

                from sentence_transformers import SentenceTransformer
                self._model = SentenceTransformer(
                    self._model_name,
                    device="cpu",
                    trust_remote_code=False,
                )
                self._dim = self._model.get_sentence_embedding_dimension() or 384
                logger.info("SentenceTransformer 模型加载成功: %s (dim=%d)", self._model_name, self._dim)
            except ImportError:
                logger.warning("sentence-transformers 未安装,语义嵌入不可用,请 pip install sentence-transformers")
                raise
            except Exception as e:
                err_msg = str(e)
                if "connect" in err_msg.lower() or "timeout" in err_msg.lower() or "max retries" in err_msg.lower() or "offline" in err_msg.lower():
                    logger.info("SentenceTransformer 模型不可用(网络/离线),降级到HashEmbedding")
                else:
                    logger.warning("SentenceTransformer 模型加载失败: %s", e)
                raise

    async def embed(self, text: str) -> list[float]:
        self._ensure_loaded()
        import asyncio
        loop = asyncio.get_event_loop()
        vec = await loop.run_in_executor(None, lambda: self._model.encode([text], normalize_embeddings=True)[0])
        return vec.tolist() if hasattr(vec, "tolist") else list(vec)

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        self._ensure_loaded()
        import asyncio
        loop = asyncio.get_event_loop()
        vecs = await loop.run_in_executor(None, lambda: self._model.encode(texts, normalize_embeddings=True))
        return [v.tolist() if hasattr(v, "tolist") else list(v) for v in vecs]

    @property
    def dimension(self) -> int:
        return self._dim

    @property
    def is_available(self) -> bool:
        try:
            self._ensure_loaded()
            return self._model is not None
        except Exception:
            return False


def create_embedder(model_name: str | None = None) -> tuple[Any, bool]:
    """创建嵌入器,优先使用SentenceTransformer,失败降级HashEmbedding。

    Returns:
        (embedder, is_semantic): embedder实例和是否为语义嵌入
    """
    if model_name:
        try:
            st = SentenceTransformerEmbedder(model_name)
            st._ensure_loaded()
            return st, True
        except Exception as e:
            logger.warning("语义嵌入模型不可用(%s),使用哈希嵌入降级: %s", model_name, e)
    try:
        st = SentenceTransformerEmbedder()
        st._ensure_loaded()
        return st, True
    except Exception:
        pass
    return HashEmbedding(384), False


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """计算余弦相似度。"""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = 0.0
    na = 0.0
    nb = 0.0
    for x, y in zip(a, b, strict=False):
        dot += x * y
        na += x * x
        nb += y * y
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (math.sqrt(na) * math.sqrt(nb))


__all__ = [
    "Embedder",
    "CachedEmbedder",
    "HashEmbedding",
    "SentenceTransformerEmbedder",
    "create_embedder",
    "cosine_similarity",
]
