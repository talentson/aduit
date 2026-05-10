from typing import List, Optional
import numpy as np
from app.services.embedding.base import EmbeddingProvider, EmbeddingCache
from app.services.embedding.registry import embedding_registry
from app.core.logger import logger


class EmbeddingService:
    def __init__(self, provider: EmbeddingProvider, cache_size: int = 10000):
        self._provider = provider
        self._cache = EmbeddingCache(max_size=cache_size)

    @property
    def dimension(self) -> int:
        return self._provider.dimension

    @property
    def model_name(self) -> str:
        return self._provider.model_name

    async def embed_documents(self, texts: List[str]) -> np.ndarray:
        uncached = []
        uncached_indices = []
        vectors = [None] * len(texts)
        for i, text in enumerate(texts):
            cached = self._cache.get(text)
            if cached is not None:
                vectors[i] = cached
            else:
                uncached.append(text)
                uncached_indices.append(i)
        if uncached:
            results = await self._provider.embed(uncached)
            for i, idx in enumerate(uncached_indices):
                vectors[idx] = results[i]
                self._cache.set(uncached[i], results[i])
        return np.array(vectors, dtype=np.float32)

    async def embed_query(self, query: str) -> np.ndarray:
        cached = self._cache.get(query)
        if cached is not None:
            return np.array(cached, dtype=np.float32)
        vec = await self._provider.embed_query(query)
        self._cache.set(query, vec)
        return np.array(vec, dtype=np.float32)

    async def similarity(self, a: np.ndarray, b: np.ndarray) -> float:
        return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-8))

    async def batch_similarity(self, query: np.ndarray, documents: np.ndarray) -> np.ndarray:
        query_norm = query / (np.linalg.norm(query) + 1e-8)
        docs_norm = documents / (np.linalg.norm(documents, axis=1, keepdims=True) + 1e-8)
        return np.dot(docs_norm, query_norm)

    def clear_cache(self):
        self._cache.clear()

    @classmethod
    def from_config(cls, provider_name: str = "sentence_transformer", **kwargs):
        provider = embedding_registry.get(provider_name)
        return cls(provider, cache_size=kwargs.get("cache_size", 10000))


default_embedding_service: Optional[EmbeddingService] = None


async def get_embedding_service() -> EmbeddingService:
    global default_embedding_service
    if default_embedding_service is None:
        from app.services.embedding.config import EmbeddingConfig
        config = EmbeddingConfig()
        try:
            provider = embedding_registry.get(config.provider)
        except KeyError:
            from app.services.embedding.providers.mock_provider import MockProvider
            provider = MockProvider(384)
        default_embedding_service = EmbeddingService(provider, cache_size=config.cache_size)
        logger.info(f"EmbeddingService initialized: {provider.model_name}, dim={provider.dimension}")
    return default_embedding_service