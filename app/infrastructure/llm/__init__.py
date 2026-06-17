"""LLM 基础设施 - 统一导出。

Round 29 增强:统一公共 API
  - 类型:Message, LLMResponse, Usage, ChatRequest
  - 策略:CircuitBreaker, RetryConfig, LLMCache, UsageTracker
  - 模板:AUDIT_DOCUMENT_ANALYZER, REGULATION_MATCHER, REPORT_GENERATOR
  - Provider:MockProvider
  - 路由:LLMRouter
  - 向后兼容:OpenAICompatibleProvider, OllamaProvider, LLMManager
"""
from app.infrastructure.llm.cache import CacheStats, LLMCache
from app.infrastructure.llm.circuit import (
    CircuitBreaker,
    CircuitConfig,
    CircuitState,
    CircuitStats,
)
from app.infrastructure.llm.manager import LLMManager
from app.infrastructure.llm.mock import MockProvider
from app.infrastructure.llm.prompts import (
    AUDIT_DOCUMENT_ANALYZER,
    CHAT_ASSISTANT,
    REGULATION_MATCHER,
    REPORT_GENERATOR,
    TEMPLATES,
    PromptTemplate,
    get_template,
    list_templates,
    register_template,
)
from app.infrastructure.llm.provider import OllamaProvider, OpenAICompatibleProvider
from app.infrastructure.llm.retry import (
    RetryConfig,
    compute_delay,
    retry_async,
    retry_sync,
)
from app.infrastructure.llm.router import LLMRouter, ProviderEntry
from app.infrastructure.llm.types import (
    ChatRequest,
    EmbeddingResponse,
    LLMResponse,
    Message,
    Role,
    Usage,
)
from app.infrastructure.llm.usage import (
    PRICING_USD_PER_1K,
    USD_TO_CNY,
    UsageTracker,
    get_usage_tracker,
    reset_usage_tracker,
)

__all__ = [
    # types
    "Role",
    "Message",
    "Usage",
    "LLMResponse",
    "EmbeddingResponse",
    "ChatRequest",
    # circuit
    "CircuitState",
    "CircuitConfig",
    "CircuitStats",
    "CircuitBreaker",
    # retry
    "RetryConfig",
    "compute_delay",
    "retry_async",
    "retry_sync",
    # cache
    "CacheStats",
    "LLMCache",
    # usage
    "PRICING_USD_PER_1K",
    "USD_TO_CNY",
    "UsageTracker",
    "get_usage_tracker",
    "reset_usage_tracker",
    # prompts
    "PromptTemplate",
    "AUDIT_DOCUMENT_ANALYZER",
    "REGULATION_MATCHER",
    "REPORT_GENERATOR",
    "CHAT_ASSISTANT",
    "TEMPLATES",
    "get_template",
    "register_template",
    "list_templates",
    # providers
    "MockProvider",
    "OpenAICompatibleProvider",
    "OllamaProvider",
    "LLMManager",
    # router
    "LLMRouter",
    "ProviderEntry",
]
