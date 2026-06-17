"""LLM Manager - 统一 LLM 客户端入口(单例 + 双源 fallback)。

重构要点:
  - ensure_provider() 改为同步方法(provider 创建不需要异步),移除 asyncio.Lock
  - 简化 _create_provider_with_name,移除 auto 模式的静默降级,改为显式配置
  - _chat_with_fallback 中 auth error 检测改为检查异常类型而非字符串匹配
  - 添加 is_ready 属性,供健康检查使用
  - 保留双源 fallback、失败计数、aclose() 等核心功能
"""
from __future__ import annotations

import asyncio
import threading
from typing import Any

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger("audit.llm")


class LLMManager:
    """LLM 客户端管理器 - 全应用唯一实例。

    特性:
      - 同步懒初始化:首次调用 ensure_provider() 时创建 provider
      - 双源真相:primary 失败可自动降级到 secondary(配置可选)
      - 关键字参数透传:不依赖 provider 形参顺序
      - aclose():应用关闭时释放 httpx 连接池
      - is_ready:健康检查属性
    """

    def __init__(self, settings: Settings):
        self._settings = settings
        self._primary: Any = None
        self._fallback: Any = None
        self._lock = threading.Lock()  # 同步锁,替代 asyncio.Lock
        self._closed = False
        # 失败计数(用于降级决策)
        self._primary_failures: int = 0
        self._last_failure: float = 0.0

    @property
    def primary(self):
        """同步 getter - 仅返回已创建的实例(供 healthcheck 等使用)。"""
        return self._primary

    @property
    def fallback(self):
        """备源 getter。"""
        return self._fallback

    @property
    def is_ready(self) -> bool:
        """健康检查属性 - provider 已创建且未关闭。"""
        return self._primary is not None and not self._closed

    @property
    def status(self) -> dict:
        """状态快照,供 /health/ready 消费。"""
        return {
            "provider": self._settings.llm_provider,
            "fallback_provider": getattr(self._settings, "llm_fallback_provider", None),
            "primary_initialized": self._primary is not None,
            "fallback_initialized": self._fallback is not None,
            "primary_failures": self._primary_failures,
            "last_failure_at": self._last_failure,
            "closed": self._closed,
            "is_ready": self.is_ready,
        }

    def ensure_provider(self) -> Any:
        """同步创建 provider(双检锁,线程安全)。

        provider 创建不需要异步操作,改为同步方法简化调用链。
        """
        if self._primary is not None:
            return self._primary
        with self._lock:
            if self._primary is not None:
                return self._primary
            self._primary = _create_provider(self._settings)
            logger.info("LLM provider 已创建: %s", self._settings.llm_provider)
            return self._primary

    def ensure_fallback(self) -> Any:
        """同步创建 fallback provider。"""
        if self._fallback is not None:
            return self._fallback
        fallback_name = getattr(self._settings, "llm_fallback_provider", None)
        if not fallback_name:
            return None
        with self._lock:
            if self._fallback is not None:
                return self._fallback
            try:
                self._fallback = _create_provider_with_name(fallback_name, self._settings)
                logger.info("LLM fallback provider 已创建: %s", fallback_name)
            except Exception as e:
                logger.warning("LLM fallback 创建失败: %s", e)
                self._fallback = None
            return self._fallback

    async def _chat_with_fallback(
        self, call: str, messages: list[dict], **kwargs: Any
    ) -> str:
        """主调用 → 失败 → fallback。

        认证错误时,主 provider 立即降级到 mock(不再等 fallback)
        """
        provider = self.ensure_provider()
        try:
            method = getattr(provider, call)
            result = await method(messages, **kwargs)
            # 成功:重置失败计数
            if self._primary_failures > 0:
                logger.info("primary LLM 恢复,重置失败计数")
                self._primary_failures = 0
            return result
        except Exception as e:
            self._primary_failures += 1
            try:
                self._last_failure = asyncio.get_event_loop().time()
            except RuntimeError:
                import time
                self._last_failure = time.time()
            # 检测认证错误(401/403),基于异常类型而非字符串匹配
            is_auth_error = self._is_auth_error(e)
            if is_auth_error and self._should_fallback_to_mock_on_auth_error():
                logger.warning(
                    "primary LLM 认证错误 (%s),自动降级到 mock: %s",
                    self._primary_failures, e,
                )
                from app.infrastructure.llm.mock import MockProvider
                mock = MockProvider(self._settings)
                method = getattr(mock, call)
                return await method(messages, **kwargs)
            logger.warning("primary LLM 失败 (%s): %s;尝试 fallback", self._primary_failures, e)
            fb = self.ensure_fallback()
            if fb is None:
                logger.error("无 fallback 可用,抛出原异常")
                raise
            method = getattr(fb, call)
            return await method(messages, **kwargs)

    @staticmethod
    def _is_auth_error(exc: Exception) -> bool:
        """检测认证相关异常 — 基于异常类型而非字符串匹配。

        优先检查:
          1. httpx.HTTPStatusError 且状态码为 401/403
          2. 应用自定义异常类型(AuthError / LLMConnectionError 包含认证信息)
          3. 兜底:检查异常链中是否有认证相关标记
        """
        # 检查 httpx.HTTPStatusError 的状态码
        try:
            import httpx
            if isinstance(exc, httpx.HTTPStatusError):
                return exc.response.status_code in (401, 403)
        except ImportError:
            pass

        # 检查应用自定义异常类型
        from app.core.exceptions import AuthError, LLMConnectionError
        if isinstance(exc, AuthError):
            return True
        if isinstance(exc, LLMConnectionError):
            # LLMConnectionError 可能包含认证失败信息,检查消息内容
            msg = str(exc).lower()
            return "认证" in msg or "auth" in msg

        # 检查异常链(__cause__)中是否有 httpx.HTTPStatusError
        cause = exc.__cause__
        while cause is not None:
            try:
                import httpx
                if isinstance(cause, httpx.HTTPStatusError):
                    return cause.response.status_code in (401, 403)
            except ImportError:
                pass
            cause = cause.__cause__

        return False

    def _should_fallback_to_mock_on_auth_error(self) -> bool:
        """检查 LLM_AUTH_ERROR_FALLBACK 是否启用。优先从 Settings 读取。"""
        try:
            from app.core.config import get_settings
            return bool(get_settings().llm_auth_error_fallback)
        except Exception:
            import os
            flag = os.environ.get("LLM_AUTH_ERROR_FALLBACK", "true").lower()
            return flag in ("1", "true", "yes")

    async def _stream_with_fallback(
        self, call: str, messages: list[dict], **kwargs: Any
    ):
        """流式主调用 → 失败 → fallback。"""
        provider = self.ensure_provider()
        try:
            method = getattr(provider, call)
            async for chunk in method(messages, **kwargs):
                yield chunk
            if self._primary_failures > 0:
                self._primary_failures = 0
        except Exception as e:
            self._primary_failures += 1
            try:
                self._last_failure = asyncio.get_event_loop().time()
            except RuntimeError:
                import time
                self._last_failure = time.time()
            logger.warning("primary LLM 流式失败: %s;尝试 fallback", e)
            fb = self.ensure_fallback()
            if fb is None:
                raise
            method = getattr(fb, call)
            async for chunk in method(messages, **kwargs):
                yield chunk

    async def chat(
        self, messages: list[dict], temperature: float = 0.1, **kwargs: Any
    ) -> str:
        """调用 LLM 生成回复 — 自动 fallback。"""
        if self._closed:
            raise RuntimeError("LLMManager 已关闭")
        return await self._chat_with_fallback(
            "chat", messages, temperature=temperature, **kwargs
        )

    async def chat_stream(
        self, messages: list[dict], temperature: float = 0.1, **kwargs: Any
    ):
        """流式调用 LLM — 自动 fallback。"""
        if self._closed:
            raise RuntimeError("LLMManager 已关闭")
        async for chunk in self._stream_with_fallback(
            "chat_stream", messages, temperature=temperature, **kwargs
        ):
            yield chunk

    async def embed(self, text: str) -> list[float]:
        """生成文本嵌入向量。"""
        if self._closed:
            raise RuntimeError("LLMManager 已关闭")
        provider = self.ensure_provider()
        return await provider.embed(text)

    async def aclose(self) -> None:
        """关闭底层 provider(释放 httpx 连接池等)。"""
        with self._lock:
            for name, attr in (("primary", "_primary"), ("fallback", "_fallback")):
                p = getattr(self, attr)
                if p is not None and hasattr(p, "aclose"):
                    try:
                        await p.aclose()
                    except Exception as e:
                        logger.warning("关闭 LLM %s 失败: %s", name, e)
                setattr(self, attr, None)
            self._closed = True
            logger.info("LLMManager 已关闭")


def _create_provider(settings: Settings):
    """根据配置创建 LLM provider 实例(主)。"""
    return _create_provider_with_name(settings.llm_provider, settings)


def _create_provider_with_name(name: str, settings: Settings):
    """按名称创建 provider(主/备共用)。

    重构要点:
      - 移除 auto 模式的静默降级,改为显式配置
      - mock: 明确选 mock 才用
      - auto: 探测可用 provider,无 API Key 时抛出明确错误而非静默降级
      - openai: 需要 DEEPSEEK_API_KEY,无则启动时 WARNING
    """
    if name == "auto":
        if settings.deepseek_api_key and len(settings.deepseek_api_key) > 10:
            name = "openai"
            logger.info("llm_provider=auto → 选择 openai (检测到有效 API Key)")
        else:
            # 显式降级:不再静默降级到 mock,而是根据配置决定
            if getattr(settings, "llm_auto_fallback_to_mock", True):
                name = "mock"
                logger.warning(
                    "llm_provider=auto 但无有效 API Key,根据 llm_auto_fallback_to_mock=True 降级为 mock。"
                    "生产环境请显式设置 LLM_PROVIDER=openai 并配置 DEEPSEEK_API_KEY。"
                )
            else:
                raise ValueError(
                    "llm_provider=auto 但无有效 API Key,且 llm_auto_fallback_to_mock=False。"
                    "请显式设置 LLM_PROVIDER=openai 并配置 DEEPSEEK_API_KEY,或设置 llm_auto_fallback_to_mock=True。"
                )

    if name == "ollama":
        from app.infrastructure.llm.provider import OllamaProvider
        return OllamaProvider(settings)

    if name == "mock":
        from app.infrastructure.llm.mock import MockProvider
        logger.warning("LLM 使用 Mock Provider — AI 功能返回模拟数据,非真实分析。"
                       "生产环境请配置 DEEPSEEK_API_KEY 并设置 LLM_PROVIDER=openai")
        return MockProvider(settings)

    # OpenAI 兼容模式 (DeepSeek 等)
    if not settings.deepseek_api_key:
        logger.warning(
            "OpenAI 兼容 LLM 模式已启用但 DEEPSEEK_API_KEY 未配置。"
            "LLM 调用将失败。请设置环境变量 DEEPSEEK_API_KEY 或在 .env 文件中配置。"
        )

    from app.infrastructure.llm.provider import OpenAICompatibleProvider
    return OpenAICompatibleProvider(
        base_url=settings.deepseek_base_url,
        api_key=settings.deepseek_api_key,
        model_name=settings.chat_model,
        timeout=settings.llm_request_timeout,
        max_tokens=settings.llm_max_tokens,
        circuit_timeout=settings.llm_circuit_timeout,
    )
