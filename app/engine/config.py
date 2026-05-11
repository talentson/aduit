import os
from pathlib import Path
from dataclasses import dataclass, field


@dataclass
class EngineConfig:
    SQLITE_DB_PATH: Path = field(
        default_factory=lambda: Path(
            os.environ.get("KNOWLEDGE_DB_PATH", "app/data/knowledge_store.db")
        )
    )
    FAISS_INDEX_PATH: Path = field(
        default_factory=lambda: Path(
            os.environ.get("FAISS_INDEX_PATH", "app/data/knowledge_vectors.faiss")
        )
    )
    ID_MAP_PATH: Path = field(
        default_factory=lambda: Path(
            os.environ.get("ID_MAP_PATH", "app/data/knowledge_id_map.json")
        )
    )
    TFIDF_CACHE_PATH: Path = field(
        default_factory=lambda: Path(
            os.environ.get("TFIDF_CACHE_PATH", "app/data/knowledge_tfidf.pkl")
        )
    )
    EMBEDDING_MODEL_NAME: str = field(
        default_factory=lambda: os.environ.get(
            "EMBEDDING_MODEL_NAME", "paraphrase-multilingual-MiniLM-L12-v2"
        )
    )
    HF_ENDPOINT: str = field(
        default_factory=lambda: os.environ.get(
            "HF_ENDPOINT", "https://hf-mirror.com"
        )
    )
    HF_MIRRORS: list = field(
        default_factory=lambda: os.environ.get(
            "HF_MIRRORS", "https://hf-mirror.com,https://huggingface.co"
        ).split(",")
    )
    EMBEDDING_DIM: int = field(
        default_factory=lambda: int(os.environ.get("EMBEDDING_DIM", "384"))
    )
    TOP_K_CANDIDATE_MULTIPLIER: int = field(
        default_factory=lambda: int(os.environ.get("TOP_K_CANDIDATE_MULTIPLIER", "3"))
    )
    DEFAULT_TOP_K: int = field(
        default_factory=lambda: int(os.environ.get("DEFAULT_TOP_K", "10"))
    )
    MAX_CONTENT_LENGTH: int = field(
        default_factory=lambda: int(os.environ.get("MAX_CONTENT_LENGTH", "50000"))
    )
    HEALTH_CHECK_INTERVAL: int = field(
        default_factory=lambda: int(os.environ.get("HEALTH_CHECK_INTERVAL", "60"))
    )
    SEMANTIC_WEIGHT_DEFAULT: float = field(
        default_factory=lambda: float(os.environ.get("SEMANTIC_WEIGHT_DEFAULT", "0.7"))
    )
    FAISS_NLIST: int = field(
        default_factory=lambda: int(os.environ.get("FAISS_NLIST", "100"))
    )
    FAISS_NPROBE: int = field(
        default_factory=lambda: int(os.environ.get("FAISS_NPROBE", "10"))
    )
    MIN_CONTENT_LENGTH: int = 20
    TFIDF_MAX_FEATURES: int = field(
        default_factory=lambda: int(os.environ.get("TFIDF_MAX_FEATURES", "5000"))
    )
    QUALITY_SCAN_INTERVAL: int = field(
        default_factory=lambda: int(os.environ.get("QUALITY_SCAN_INTERVAL", "86400"))
    )
    QUALITY_LLM_ENABLED: bool = field(
        default_factory=lambda: os.environ.get("QUALITY_LLM_ENABLED", "true").lower() == "true"
    )
    QUALITY_LLM_SAMPLE_RATE: float = field(
        default_factory=lambda: float(os.environ.get("QUALITY_LLM_SAMPLE_RATE", "0.1"))
    )
    QUALITY_AUTO_FIX_ENABLED: bool = field(
        default_factory=lambda: os.environ.get("QUALITY_AUTO_FIX_ENABLED", "true").lower() == "true"
    )
    QUALITY_MIN_CONTENT_LENGTH: int = field(
        default_factory=lambda: int(os.environ.get("QUALITY_MIN_CONTENT_LENGTH", "20"))
    )
    QUALITY_DUPLICATE_SIMILARITY: float = field(
        default_factory=lambda: float(os.environ.get("QUALITY_DUPLICATE_SIMILARITY", "0.85"))
    )
    QUALITY_REPORT_RETENTION: int = field(
        default_factory=lambda: int(os.environ.get("QUALITY_REPORT_RETENTION", "30"))
    )


engine_config = EngineConfig()
