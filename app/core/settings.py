import os
from typing import List, Optional, Union

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    APP_NAME: str = "Audit AI System"
    APP_VERSION: str = "1.0.0"
    DEBUG_MODE: bool = False
    PORT: int = 4080

    # Server
    SERVER_HOST: str = "0.0.0.0"
    SERVER_PORT: int = 4080

    # Database
    DATABASE_URL: Optional[str] = None
    DATABASE_POOL_SIZE: int = 20
    DATABASE_MAX_OVERFLOW: int = 10
    DATABASE_POOL_RECYCLE: int = 3600
    DATABASE_POOL_TIMEOUT: int = 30
    DATABASE_POOL_PRE_PING: bool = True
    SQL_ECHO: bool = False
    ENV: str = "development"  # development / staging / production

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_database_url(cls, v: Optional[str]) -> Optional[str]:
        if v and os.getenv("ENV", "").lower() == "production" and v.startswith("sqlite"):
            raise ValueError("SQLite is not allowed in production. Use PostgreSQL instead.")
        return v

    # Security
    SECRET_KEY: str = "dev_secret_key_change_in_production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # CORS
    CORS_ORIGINS: Union[str, List[str]] = "http://localhost:8080,http://127.0.0.1:8080,http://localhost:4080,http://127.0.0.1:4080"

    # Middleware
    SECURITY_MIDDLEWARE_ENABLED: bool = True
    RATE_LIMIT_ENABLED: bool = True

    # SSL
    SSL_CERTFILE: str = "cert.pem"
    SSL_KEYFILE: str = "key.pem"

    # Celery
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/0"
    CELERY_WORKER_CONCURRENCY: int = 4

    # Cache
    CACHE_REDIS_URL: str = "redis://localhost:6379/1"
    CACHE_L1_MAX_SIZE: int = 1000
    CACHE_L1_TTL: int = 300
    CACHE_L2_TTL: int = 3600
    CACHE_KEY_PREFIX: str = "audit_cache"
    CACHE_ENABLED: bool = True

    # MFA
    MFA_ISSUER_NAME: str = "Audit AI System"

    # Ollama / LLM
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "qwen2.5:8b"

    @property
    def cors_origins_list(self) -> List[str]:
        if isinstance(self.CORS_ORIGINS, list):
            return self.CORS_ORIGINS
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def is_debug(self) -> bool:
        return self.DEBUG_MODE

    @property
    def effective_cors_origins(self) -> List[str]:
        origins = self.cors_origins_list
        if self.is_debug:
            return ["*"]
        return [o for o in origins if o != "*"]


settings = Settings()
