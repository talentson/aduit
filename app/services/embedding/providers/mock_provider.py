import hashlib
from typing import List
from app.services.embedding.base import EmbeddingProvider


class MockProvider(EmbeddingProvider):
    def __init__(self, dimension: int = 384):
        self._dimension = dimension

    @property
    def dimension(self) -> int:
        return self._dimension

    @property
    def model_name(self) -> str:
        return "mock"

    async def embed(self, texts: List[str]) -> List[List[float]]:
        return [self._text_to_vector(t) for t in texts]

    async def embed_query(self, query: str) -> List[float]:
        return self._text_to_vector(query)

    def _text_to_vector(self, text: str) -> List[float]:
        h = hashlib.sha256(text.encode()).digest()
        vec = []
        for i in range(self._dimension):
            val = h[i % len(h)] / 255.0
            vec.append(val * 2 - 1)
        norm = sum(v * v for v in vec) ** 0.5
        return [v / norm for v in vec] if norm > 0 else vec