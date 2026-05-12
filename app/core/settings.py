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
    OLLAMA_MODEL: str = "qwen2.5:3b"

    # Fine-tuned model
    OLLAMA_FINETUNED_MODEL: str = "audit-qwen:3b"
    USE_FINETUNED_MODEL: bool = False

    # LLM fallback
    LLM_FALLBACK_PROVIDERS: str = ""
    LLM_PRIMARY_TIMEOUT: int = 60
    LLM_FALLBACK_TIMEOUT: int = 120

    # Ollama models
    OLLAMA_AUDITWEN_MODEL: str = "auditwen:latest"
    OLLAMA_LLAMA_MODEL: str = "llama3:8b"
    OLLAMA_PHI_MODEL: str = "phi3:mini"
    OLLAMA_GEMMA_MODEL: str = "gemma:7b"

    # External models
    OPENAI_MODEL: str = "gpt-4o"
    OPENAI_MINI_MODEL: str = "gpt-4o-mini"
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    DEEPSEEK_MODEL: str = "deepseek-chat"
    DEEPSEEK_CODER_MODEL: str = "deepseek-coder"
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com"
    MOONSHOT_MODEL: str = "moonshot-v1-8k"
    MOONSHOT_32K_MODEL: str = "moonshot-v1-32k"
    MOONSHOT_BASE_URL: str = "https://api.moonshot.cn/v1"
    BAIDU_MODEL: str = "ernie-bot"
    BAIDU_BASE_URL: str = "https://aip.baidubce.com"
    ALIBABA_MODEL: str = "qwen-turbo"
    ALIBABA_PLUS_MODEL: str = "qwen-plus"
    ALIBABA_BASE_URL: str = "https://dashscope.aliyuncs.com/api/v1"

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
