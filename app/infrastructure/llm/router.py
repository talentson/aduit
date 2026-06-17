"""多 provider 路由器 - 主备/优先级/降级链。

Round 28 增强:
  - 链式 provider 注册
  - 按优先级依次尝试
  - 熔断器自动跳过不健康 provider
  - 跨 provider 错误统计
  - 透明 fallback 链调用
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

from app.core.exceptions import LLMConnectionError
from app.core.logging import get_logger
from app.infrastructure.llm.circuit import CircuitBreaker, CircuitConfig
from app.infrastructure.llm.usage import get_usage_tracker

logger = get_logger("audit.llm.router")


@dataclass
class ProviderEntry:
    """provider 注册条目。"""

    name: str
    provider: Any  # 提供 chat/chat_stream/embed 的对象
    priority: int = 0  # 数字越小越优先
    enabled: bool = True
    breaker: CircuitBreaker = field(
        default_factory=lambda: CircuitBreaker(
            "provider",
            CircuitConfig(failure_threshold=3, timeout_seconds=20.0),
        )
    )
    success_count: int = 0
    failure_count: int = 0


class LLMRouter:
    """多 provider 路由器。

    用法:
        router = LLMRouter()
        router.register("primary", primary_provider, priority=0)
        router.register("fallback", fallback_provider, priority=10)

        text = await router.chat(messages)  # 自动按优先级+熔断选 provider
    """

    def __init__(self, default_timeout: float = 60.0):
        self._entries: list[ProviderEntry] = []
        self._default_timeout = default_timeout
        self._lock = asyncio.Lock()

    def register(
        self,
        name: str,
        provider: Any,
        priority: int = 0,
        enabled: bool = True,
        circuit_config: CircuitConfig | None = None,
    ) -> None:
        entry = ProviderEntry(
            name=name,
            provider=provider,
            priority=priority,
            enabled=enabled,
        )
        if circuit_config:
            entry.breaker = CircuitBreaker(name, circuit_config)
        self._entries.append(entry)
        self._entries.sort(key=lambda e: e.priority)
        logger.info("注册 LLM provider: name=%s priority=%d enabled=%s", name, priority, enabled)

    def disable(self, name: str) -> None:
        for e in self._entries:
            if e.name == name:
                e.enabled = False
                logger.warning("禁用 LLM provider: %s", name)
                return

    def enable(self, name: str) -> None:
        for e in self._entries:
            if e.name == name:
                e.enabled = True
                logger.info("启用 LLM provider: %s", name)
                return

    def list_providers(self) -> list[dict[str, Any]]:
        return [
            {
                "name": e.name,
                "priority": e.priority,
                "enabled": e.enabled,
                "breaker_state": e.breaker.stats.state.value,
                "success_count": e.success_count,
                "failure_count": e.failure_count,
            }
            for e in self._entries
        ]

    def _select(self) -> ProviderEntry | None:
        """选择第一个 enabled 且熔断器 CLOSED/HALF_OPEN 的 provider。"""
        for e in self._entries:
            if not e.enabled:
                continue
            if e.breaker.allow_request():
                return e
        return None

    async def chat(self, messages: list[dict[str, Any]], temperature: float = 0.1, **kwargs: Any) -> str:
        """链式调用 - 第一个 provider 失败则降级到下一个。"""
        if not self._entries:
            raise LLMConnectionError("router:no_provider_registered")

        last_exc: BaseException | None = None
        for entry in self._entries:
            if not entry.enabled or not entry.breaker.allow_request():
                continue
            start = time.time()
            try:
                result = await entry.provider.chat(messages, temperature=temperature, **kwargs)
                duration_ms = (time.time() - start) * 1000
                await entry.breaker.record_success()
                entry.success_count += 1
                # 记录使用
                try:
                    tracker = get_usage_tracker()
                    model = getattr(entry.provider, "model_name", "unknown")
                    tracker.record(
                        provider=entry.name,
                        model=model,
                        prompt_tokens=sum(len(str(m)) for m in messages) // 2,
                        completion_tokens=len(str(result)) // 2,
                        duration_ms=duration_ms,
                        error=False,
                    )
                except Exception:
                    pass
                return result
            except Exception as e:
                duration_ms = (time.time() - start) * 1000
                await entry.breaker.record_failure(e)
                entry.failure_count += 1
                last_exc = e
                logger.warning(
                    "provider %s 失败,降级到下一个: %s", entry.name, e
                )
                continue
        raise LLMConnectionError(f"router:all_providers_failed:{type(last_exc).__name__ if last_exc else 'unknown'}")

    async def chat_stream(
        self, messages: list[dict[str, Any]], temperature: float = 0.1, **kwargs: Any
    ) -> AsyncIterator[str]:
        """流式调用 - 仅尝试第一个可用 provider。"""
        entry = self._select()
        if entry is None:
            raise LLMConnectionError("router:no_provider_available")
        async for chunk in entry.provider.chat_stream(messages, temperature=temperature, **kwargs):
            yield chunk

    async def embed(self, text: str) -> list[float]:
        """Embedding 调用 - 同 chat 的降级策略。"""
        if not self._entries:
            raise LLMConnectionError("router:no_provider_registered")
        last_exc: BaseException | None = None
        for entry in self._entries:
            if not entry.enabled or not entry.breaker.allow_request():
                continue
            try:
                return await entry.provider.embed(text)
            except Exception as e:
                await entry.breaker.record_failure(e)
                last_exc = e
                continue
        raise LLMConnectionError("router:all_providers_embed_failed")

    def snapshot(self) -> dict[str, Any]:
        return {
            "providers": self.list_providers(),
            "default_timeout": self._default_timeout,
        }


__all__ = ["LLMRouter", "ProviderEntry"]
