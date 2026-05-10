from typing import List
import numpy as np
from app.services.embedding.base import EmbeddingProvider


class OllamaProvider(EmbeddingProvider):
    def __init__(self, host: str = "http://localhost:11434", model: str = "qwen3:8b"):
        self._host = host.rstrip("/")
        self._model_name = model

    @property
    def dimension(self) -> int:
        return 4096

    @property
    def model_name(self) -> str:
        return self._model_name

    async def embed(self, texts: List[str]) -> List[List[float]]:
        import httpx
        embeddings = []
        async with httpx.AsyncClient(timeout=120) as client:
            for text in texts:
                resp = await client.post(
                    f"{self._host}/api/embeddings",
                    json={"model": self._model_name, "prompt": text},
                )
                resp.raise_for_status()
                embeddings.append(resp.json()["embedding"])
        return embeddings

    async def embed_query(self, query: str) -> List[float]:
        embeddings = await self.embed([query])
        return embeddings[0]