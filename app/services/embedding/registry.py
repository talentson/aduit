from typing import Dict
from app.services.embedding.base import EmbeddingProvider
from app.core.logger import logger


class EmbeddingRegistry:
    def __init__(self):
        self._providers: Dict[str, EmbeddingProvider] = {}

    def register(self, name: str, provider: EmbeddingProvider) -> None:
        self._providers[name] = provider
        logger.info(f"Registered embedding provider: {name} (dim={provider.dimension})")

    def get(self, name: str) -> EmbeddingProvider:
        provider = self._providers.get(name)
        if not provider:
            raise KeyError(f"Embedding provider not found: {name}. Available: {list(self._providers.keys())}")
        return provider

    def list_providers(self):
        return list(self._providers.keys())


embedding_registry = EmbeddingRegistry()