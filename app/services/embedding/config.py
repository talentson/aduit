from dataclasses import dataclass, field
from typing import Optional


@dataclass
class EmbeddingConfig:
    provider: str = "sentence_transformer"
    model_name: str = "BAAI/bge-small-zh-v1.5"
    cache_size: int = 10000
    batch_size: int = 32
    device: str = "cpu"
    ollama_host: Optional[str] = None
    ollama_model: Optional[str] = None
    openai_api_key: Optional[str] = None
    openai_base_url: Optional[str] = None
    openai_model: Optional[str] = None
    normalize: bool = True