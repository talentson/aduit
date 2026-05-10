from typing import List, Optional
from app.services.embedding.base import EmbeddingProvider


class OpenAIProvider(EmbeddingProvider):
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: str = "text-embedding-ada-002",
    ):
        self._api_key = api_key
        self._base_url = base_url
        self._model_name = model
        self._client = None

    def _ensure_client(self):
        if self._client is None:
            from openai import AsyncOpenAI
            kwargs = {}
            if self._api_key:
                kwargs["api_key"] = self._api_key
            if self._base_url:
                kwargs["base_url"] = self._base_url
            self._client = AsyncOpenAI(**kwargs)

    @property
    def dimension(self) -> int:
        dims = {"text-embedding-ada-002": 1536, "text-embedding-3-small": 1536, "text-embedding-3-large": 3072}
        return dims.get(self._model_name, 1536)

    @property
    def model_name(self) -> str:
        return self._model_name

    async def embed(self, texts: List[str]) -> List[List[float]]:
        self._ensure_client()
        resp = await self._client.embeddings.create(input=texts, model=self._model_name)
        return [item.embedding for item in resp.data]

    async def embed_query(self, query: str) -> List[float]:
        embeddings = await self.embed([query])
        return embeddings[0]