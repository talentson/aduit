from abc import ABC, abstractmethod
from typing import List
import numpy as np


class EmbeddingProvider(ABC):
    @abstractmethod
    async def embed(self, texts: List[str]) -> List[List[float]]:
        ...

    @abstractmethod
    async def embed_query(self, query: str) -> List[float]:
        ...

    @property
    @abstractmethod
    def dimension(self) -> int:
        ...

    @property
    @abstractmethod
    def model_name(self) -> str:
        ...


class EmbeddingCache:
    def __init__(self, max_size: int = 10000):
        self._cache = {}
        self._max_size = max_size

    def get(self, key: str):
        return self._cache.get(key)

    def set(self, key: str, value: List[float]):
        if len(self._cache) >= self._max_size:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = value

    def has(self, key: str) -> bool:
        return key in self._cache

    def clear(self):
        self._cache.clear()