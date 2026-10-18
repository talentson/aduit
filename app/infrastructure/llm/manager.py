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

# R31: imported lazily-safe (types.py and cache.py have no dependency back to manager)
from app.infrastructure.llm.cache import LLMCache
from app.infrastructure.llm.types import LLMResponse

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
        # R31: LLM response cache (lazily created, configurable via settings)
        self._cache: Any = None
        # 最近一次真正服务该请求的 provider 名（openai/ollama/mock/none）。
        # 没有它，上层只能凭"配置写了什么"标注结论来源，于是 mock 的 canned
        # 文本会被标成 llm（KNOWN_GAPS N16）。
        self.last_provider: str = "none"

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

    def provenance(self) -> dict:
        """本次结论的实际服务方，供上层写进 source/provenance 字段。

        与 status 的区别：status 描述"配置想用什么"，provenance 描述
        "上一次真正用了什么"。降级到 mock 只有后者能反映。
        """
        return {
            "llm_provider": self.last_provider,
            "used_mock": self.last_provider == "mock",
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

    def _get_cache(self) -> Any:
        """R31: lazily create the LLM response cache (singleton per manager).

        Returns None when caching is disabled via settings. Uses getattr with
        defaults so managers constructed with partial/mock settings still work.
        """
        if not getattr(self._settings, "llm_cache_enabled", True):
            return None
        if self._cache is None:
            ttl = float(getattr(self._settings, "llm_cache_ttl", 300))
            max_size = int(getattr(self._settings, "llm_cache_max_size", 256))
            self._cache = LLMCache(max_size=max_size, default_ttl=ttl, enabled=True)
        return self._cache

    async def _chat_with_fallback(
        self, call: str, messages: list[dict], **kwargs: Any
    ) -> str:
        """主调用 → 失败 → fallback。

        R48: 错误分类驱动 fallback 决策:
          - 认证错误 (401/403): 立即降级到 mock (fallback provider 大概率同问题)
          - 永久错误 (400/404): 立即 fallback 到下一个 provider
          - 瞬时错误 (timeout/429/503): provider 层已重试耗尽, fallback 到下一个 provider
        """
        provider = self.ensure_provider()
        try:
            method = getattr(provider, call)
            result = await method(messages, **kwargs)
            self.last_provider = getattr(provider, "provider_name", "unknown")
            # 成功:重置失败计数
            with self._lock:
                if self._primary_failures > 0:
                    logger.info("primary LLM 恢复,重置失败计数")
                    self._primary_failures = 0
            return result
        except Exception as e:
            with self._lock:
                self._primary_failures += 1
            try:
                self._last_failure = asyncio.get_event_loop().time()
            except RuntimeError:
                import time
                self._last_failure = time.time()
            # R41/R48: classify error to drive fallback decision
            error_type = self._classify_error(e)
            # 检测认证错误(401/403),基于异常类型而非字符串匹配
            is_auth_error = self._is_auth_error(e)
            if is_auth_error and self._should_fallback_to_mock_on_auth_error():
                logger.warning(
                    "R48: primary LLM auth error (permanent), falling back to mock (failures=%d): %s",
                    self._primary_failures, e,
                )
                from app.infrastructure.llm.mock import MockProvider
                mock = MockProvider()
                method = getattr(mock, call)
                # 认证错误直接落到 mock：必须如实记 mock，否则上层会把
                # canned 文本当作模型结论（KNOWN_GAPS N16）。
                self.last_provider = getattr(mock, "provider_name", "mock")
                return await method(messages, **kwargs)
            # R48: permanent errors fall back immediately (no retry - provider already tried)
            # R48: transient errors also fall back (retries exhausted in provider layer)
            logger.warning(
                "R48: primary LLM failed (type=%s, failures=%d): %s; trying fallback",
                error_type, self._primary_failures, e,
            )
            fb = self.ensure_fallback()
            if fb is None:
                logger.error("无 fallback 可用,抛出原异常")
                raise
            method = getattr(fb, call)
            result = await method(messages, **kwargs)
            self.last_provider = getattr(fb, "provider_name", "fallback")
            return result

    @staticmethod
    def _classify_error(exc: Exception) -> str:
        """R41: Classify an LLM error as 'transient', 'permanent', or 'unknown'.

        Delegates to the provider-level classifier when available so the
        manager and provider stay consistent.
        """
        try:
            from app.infrastructure.llm.provider import _classify_llm_error
            return _classify_llm_error(exc)
        except Exception:
            # Fallback: simple heuristic based on exception type/message
            msg = str(exc).lower()
            if "timeout" in msg or "超时" in msg:
                return "transient"
            if "auth" in msg or "认证" in msg or "401" in msg or "403" in msg:
                return "permanent"
            return "unknown"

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
        """流式主调用 → 失败 → fallback。

        R45: 流式错误恢复策略:
          - 若主 provider 已输出过 chunk 后才失败,不再 fallback,避免重复/冲突输出
          - 仅在主 provider 首次输出前失败时才降级到 fallback
          - 瞬时错误在 provider 层已重试,到达此处说明重试已耗尽
        """
        provider = self.ensure_provider()
        yielded_any = False
        try:
            method = getattr(provider, call)
            async for chunk in method(messages, **kwargs):
                yielded_any = True
                yield chunk
            with self._lock:
                if self._primary_failures > 0:
                    logger.info("primary LLM 流式恢复,重置失败计数")
                    self._primary_failures = 0
        except Exception as e:
            with self._lock:
                self._primary_failures += 1
            try:
                self._last_failure = asyncio.get_event_loop().time()
            except RuntimeError:
                import time
                self._last_failure = time.time()
            # R41: classify error for observability
            error_type = self._classify_error(e)
            # R45: 主流已输出过 chunk,不再 fallback,避免重复/冲突输出
            if yielded_any:
                logger.warning(
                    "R45: primary LLM stream failed mid-stream (type=%s, already yielded), not falling back: %s",
                    error_type, e,
                )
                raise
            logger.warning(
                "R45: primary LLM stream failed (type=%s, no output yet), trying fallback: %s",
                error_type, e,
            )
            fb = self.ensure_fallback()
            if fb is None:
                raise
            method = getattr(fb, call)
            async for chunk in method(messages, **kwargs):
                yield chunk

    async def chat(
        self, messages: list[dict], temperature: float = 0.1, **kwargs: Any
    ) -> str:
        """调用 LLM 生成回复 — 自动 fallback。

        R31: 检查响应缓存 BEFORE 发起 API 调用,命中则直接返回缓存内容,
        避免重复请求相同 prompt(审计场景中同一法规/问题会被反复分析)。
        流式 chat_stream 不走缓存(逐 chunk 输出无法整体复用)。
        """
        if self._closed:
            raise RuntimeError("LLMManager 已关闭")
        # R31: cache lookup before any network call
        cache = self._get_cache()
        model = getattr(self._settings, "chat_model", "")
        max_tokens = getattr(self._settings, "llm_max_tokens", None)
        if cache is not None:
            cached = cache.get(messages, temperature, model, max_tokens)
            if cached is not None:
                logger.debug("LLM cache hit, skip API call (model=%s)", model)
                return cached.content
        # cache miss -> call provider (with fallback)
        result = await self._chat_with_fallback(
            "chat", messages, temperature=temperature, **kwargs
        )
        # R31: store successful response for future hits (only cache str results)
        if cache is not None and isinstance(result, str):
            try:
                response = LLMResponse(
                    content=result,
                    model=model,
                    provider=getattr(self._settings, "llm_provider", ""),
                )
                cache.set(messages, temperature, model, response, max_tokens=max_tokens)
            except Exception as e:
                logger.debug("LLM cache store skipped: %s", e)
        return result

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

    def warm_cache(self, entries: list[dict]) -> int:
        """R32: 预热 LLM 缓存 — 用已知的 (messages, temperature, response) 填充缓存。

        每个 entry 是 dict,支持字段:messages(list[dict])、temperature(float,
        默认 0.1)、response(str)、max_tokens(int, 默认 settings.llm_max_tokens)。
        返回成功写入的条目数。用于启动时预热常见审计查询,使首次请求也命中缓存。
        """
        cache = self._get_cache()
        if cache is None:
            return 0
        model = getattr(self._settings, "chat_model", "")
        default_max_tokens = getattr(self._settings, "llm_max_tokens", None)
        count = 0
        for e in entries:
            try:
                msgs = e.get("messages")
                resp_text = e.get("response")
                if not msgs or resp_text is None:
                    continue
                temp = float(e.get("temperature", 0.1))
                mt = e.get("max_tokens", default_max_tokens)
                response = LLMResponse(
                    content=resp_text,
                    model=model,
                    provider=getattr(self._settings, "llm_provider", ""),
                )
                cache.set(msgs, temp, model, response, max_tokens=mt)
                count += 1
            except Exception as ex:
                logger.debug("warm_cache skip entry: %s", ex)
        if count:
            logger.info("LLM cache warmed with %d entries", count)
        return count

    def cache_stats(self) -> dict:
        """R31: 返回 LLM 缓存统计(缓存禁用时返回 enabled=False)。"""
        cache = self._get_cache()
        if cache is None:
            return {"enabled": False}
        return cache.snapshot()

    async def embed(self, text: str) -> list[float]:
        """生成文本嵌入向量。"""
        if self._closed:
            raise RuntimeError("LLMManager 已关闭")
        provider = self.ensure_provider()
        return await provider.embed(text)

    async def aclose(self) -> None:
        """关闭底层 provider(释放 httpx 连接池等)。

        先在锁内收集待关闭的 provider 并清空引用,释放锁后再 await close,
        避免在 await 时持有同步锁(threading.Lock)导致死锁风险。
        """
        to_close: list[tuple[str, Any]] = []
        with self._lock:
            for name, attr in (("primary", "_primary"), ("fallback", "_fallback")):
                p = getattr(self, attr)
                if p is not None and hasattr(p, "aclose"):
                    to_close.append((name, p))
                setattr(self, attr, None)
            self._closed = True
        for name, p in to_close:
            try:
                await p.aclose()
            except Exception as e:
                logger.warning("关闭 LLM %s 失败: %s", name, e)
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
            # llm_auto_fallback_to_mock 已在 Settings.model_post_init 里按环境
            # 解析成 bool（生产默认 False），此处不再放默认值 True ——
            # 那会让"字段缺失"重新变成静默降到 mock。
            if settings.llm_auto_fallback_to_mock:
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
        return MockProvider()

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
        # R41-R50: pass new reliability settings (getattr defaults for partial settings)
        stream_timeout=getattr(settings, "llm_stream_timeout", None),
        max_retries=getattr(settings, "llm_retry_max_attempts", 3),
        retry_base_delay=getattr(settings, "llm_retry_base_delay", 1.0),
        retry_max_delay=getattr(settings, "llm_retry_max_delay", 8.0),
        circuit_failure_threshold=getattr(settings, "llm_circuit_failure_threshold", 5),
    )
