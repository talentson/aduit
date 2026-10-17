"""LLM Provider implementations."""
from __future__ import annotations

import asyncio
import json
import random
import time
from typing import Any

import httpx

from app.core.config import Settings
from app.core.exceptions import LLMConnectionError
from app.core.logging import get_logger

logger = get_logger("audit.llm.provider")


# R41: Error classification - transient errors are retryable, permanent are not
_TRANSIENT_STATUS_CODES = frozenset({429, 502, 503, 504})
_PERMANENT_STATUS_CODES = frozenset({400, 401, 403, 404})


def _classify_llm_error(exc: Exception) -> str:
    """R41: Classify an exception as 'transient', 'permanent', or 'unknown'.

    Transient errors (timeout, 429, 503, network) are retryable.
    Permanent errors (401, 403, 400) should immediately fall back.
    """
    # httpx timeout -> transient
    if isinstance(exc, httpx.TimeoutException):
        return "transient"
    # httpx network errors -> transient
    if isinstance(exc, (httpx.ConnectError, httpx.ReadError, httpx.WriteError,
                        httpx.NetworkError, httpx.RemoteProtocolError)):
        return "transient"
    # httpx HTTP status errors -> classify by status code
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        if status in _TRANSIENT_STATUS_CODES:
            return "transient"
        if status in _PERMANENT_STATUS_CODES:
            return "permanent"
        return "unknown"
    # LLMConnectionError - inspect message and provider field for hints
    if isinstance(exc, LLMConnectionError):
        # R41: LLMConnectionError stores the provider/reason in details["provider"],
        # while str(exc) returns the generic message. Check both.
        msg = str(exc).lower()
        provider_field = ""
        try:
            provider_field = str(exc.details.get("provider", "")).lower()
        except Exception:
            pass
        combined = msg + " " + provider_field
        if "timeout" in combined or "超时" in combined:
            return "transient"
        if "auth" in combined or "认证" in combined or "401" in combined or "403" in combined:
            return "permanent"
        if "circuit_open" in combined:
            # R48: circuit open is not retryable here, fall back immediately
            return "permanent"
        return "unknown"
    return "unknown"


class OpenAICompatibleProvider:
    """OpenAI-compatible API provider (also works with DeepSeek, etc.)."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model_name: str,
        timeout: int = 60,
        max_tokens: int = 4096,
        circuit_timeout: int = 60,
        # R41-R50: new optional parameters for reliability improvements
        stream_timeout: int | None = None,
        max_retries: int = 3,
        retry_base_delay: float = 1.0,
        retry_max_delay: float = 8.0,
        circuit_failure_threshold: int = 5,
    ):
        self.api_url = base_url.rstrip("/") + "/chat/completions"
        self.model_name = model_name
        self.headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        if not api_key:
            logger.warning("API key not configured - LLM calls will fail")
        if not base_url:
            logger.warning("Base URL not configured - using default")
        # R46/R49: separate timeouts for streaming vs non-streaming
        self._timeout = timeout
        # R46: streaming gets a longer timeout (default 2x non-streaming)
        self._stream_timeout = stream_timeout if stream_timeout is not None else timeout * 2
        self.client = httpx.AsyncClient(timeout=timeout)
        self._lock = asyncio.Lock()
        # R43/R44: circuit breaker state machine (CLOSED -> OPEN -> HALF_OPEN -> CLOSED)
        self._circuit_state = "CLOSED"
        self._failure_count = 0
        self._last_failure_time = 0.0
        self.provider_name = "openai"
        self.max_tokens = max_tokens
        self.circuit_timeout = circuit_timeout
        # R42: retry configuration
        self.max_retries = max_retries
        self.retry_base_delay = retry_base_delay
        self.retry_max_delay = retry_max_delay
        # R44: failure threshold for opening circuit
        self.circuit_failure_threshold = circuit_failure_threshold

    # ─── R43/R44/R47: Circuit breaker state machine ───

    async def _check_circuit(self) -> None:
        """R43: Check circuit breaker before making a request.

        State transitions:
          CLOSED -> OPEN: when failure_count >= threshold
          OPEN -> HALF_OPEN: when circuit_timeout has elapsed
          HALF_OPEN: allow one test request through
        Raises LLMConnectionError if circuit is OPEN (not yet time to probe).
        """
        async with self._lock:
            now = time.time()
            if self._circuit_state == "OPEN":
                if now - self._last_failure_time >= self.circuit_timeout:
                    # R43: transition to HALF_OPEN to test recovery
                    self._circuit_state = "HALF_OPEN"
                    logger.info(
                        "R47: circuit OPEN -> HALF_OPEN (provider=%s)",
                        self.provider_name,
                    )
                else:
                    raise LLMConnectionError(
                        f"{self.provider_name}:circuit_open"
                    )

    async def _record_success(self) -> None:
        """R43/R44: Record a successful call, closing the circuit if needed."""
        async with self._lock:
            if self._circuit_state in ("OPEN", "HALF_OPEN"):
                logger.info(
                    "R47: circuit %s -> CLOSED (provider=%s)",
                    self._circuit_state,
                    self.provider_name,
                )
            self._circuit_state = "CLOSED"
            self._failure_count = 0

    async def _record_failure(self) -> None:
        """R43/R44: Record a failed call, possibly opening the circuit."""
        async with self._lock:
            self._failure_count += 1
            self._last_failure_time = time.time()
            if self._circuit_state == "HALF_OPEN":
                # R43: probe failed -> back to OPEN
                logger.warning(
                    "R47: circuit HALF_OPEN -> OPEN (provider=%s)",
                    self.provider_name,
                )
                self._circuit_state = "OPEN"
            elif self._circuit_state == "CLOSED" and \
                    self._failure_count >= self.circuit_failure_threshold:
                # R44: threshold reached -> open circuit
                logger.warning(
                    "R47: circuit CLOSED -> OPEN (provider=%s, failures=%d)",
                    self.provider_name,
                    self._failure_count,
                )
                self._circuit_state = "OPEN"

    # ─── R42/R50: Retry with exponential backoff ───

    async def _retry_with_backoff(
        self,
        operation: Any,
        operation_name: str,
    ) -> Any:
        """R42: Execute an operation with retry for transient errors.

        Uses exponential backoff: base_delay * 2^attempt, capped at max_delay.
        Adds jitter (up to 10%) to prevent thundering herd.
        R50: Uses asyncio.sleep to avoid blocking the event loop.
        Only retries transient errors; permanent errors raise immediately.
        """
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                return await operation()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                last_exc = e
                error_type = _classify_llm_error(e)
                # R41: only retry transient errors
                if error_type != "transient":
                    logger.debug(
                        "R42: %s not retryable (%s): %s",
                        operation_name, error_type, e,
                    )
                    raise
                if attempt >= self.max_retries:
                    logger.warning(
                        "R42: %s exhausted %d retries: %s",
                        operation_name, self.max_retries, e,
                    )
                    raise
                # R42: exponential backoff with jitter
                delay = min(
                    self.retry_base_delay * (2 ** attempt),
                    self.retry_max_delay,
                )
                jitter = random.uniform(0, delay * 0.1)
                total_delay = delay + jitter
                logger.info(
                    "R42: %s transient error, retry %d/%d after %.2fs: %s",
                    operation_name, attempt + 1, self.max_retries,
                    total_delay, e,
                )
                # R50: asyncio.sleep does not block the event loop
                await asyncio.sleep(total_delay)
        assert last_exc is not None
        raise last_exc

    async def chat(self, messages: list[dict], temperature: float = 0.1) -> str:
        # R43: check circuit breaker before any request
        await self._check_circuit()

        async def _do_request():
            response = await self.client.post(
                self.api_url,
                headers=self.headers,
                json={
                    "model": self.model_name,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": self.max_tokens,
                },
            )
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"]

        try:
            # R42: retry transient errors with exponential backoff
            result = await self._retry_with_backoff(_do_request, "chat")
            # R43/R44: success -> close circuit
            await self._record_success()
            return result
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 401:
                logger.error("LLM auth failed (check API key): %s", e)
                await self._record_failure()
                raise LLMConnectionError(f"{self.provider_name}:auth_failed")
            await self._record_failure()
            logger.error("LLM API error: %s", e)
            raise LLMConnectionError(self.provider_name)
        except httpx.TimeoutException:
            await self._record_failure()
            logger.error("LLM request timed out")
            raise LLMConnectionError(f"{self.provider_name}:timeout")
        except LLMConnectionError:
            # R48: already classified error (e.g. from retry exhaustion)
            await self._record_failure()
            raise
        except Exception as e:
            await self._record_failure()
            logger.error("LLM chat failed: %s", e)
            raise LLMConnectionError(self.provider_name)

    async def chat_stream(self, messages: list[dict], temperature: float = 0.1):
        # R43: check circuit breaker before any request
        await self._check_circuit()

        yielded_any = False
        last_exc: Exception | None = None

        # R42: retry only the connection establishment for transient errors
        for attempt in range(self.max_retries + 1):
            try:
                # R46: use longer timeout for streaming
                async with self.client.stream(
                    "POST",
                    self.api_url,
                    headers=self.headers,
                    json={
                        "model": self.model_name,
                        "messages": messages,
                        "temperature": temperature,
                        "max_tokens": self.max_tokens,
                        "stream": True,
                    },
                    timeout=self._stream_timeout,
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if line.startswith("data: "):
                            data_str = line[6:]
                            if data_str == "[DONE]":
                                break
                            try:
                                data = json.loads(data_str)
                                delta = data.get("choices", [{}])[0].get("delta", {})
                                content = delta.get("content", "")
                                if content:
                                    yielded_any = True
                                    yield content
                            except json.JSONDecodeError:
                                continue
                # R43/R44: stream completed successfully
                await self._record_success()
                return
            except asyncio.CancelledError:
                raise
            except Exception as e:
                last_exc = e
                # R45: if we've already yielded content, don't retry (would duplicate)
                if yielded_any:
                    logger.warning(
                        "R45: stream failed mid-stream (already yielded), not retrying: %s",
                        e,
                    )
                    await self._record_failure()
                    raise LLMConnectionError(self.provider_name)
                error_type = _classify_llm_error(e)
                # R41: only retry transient errors
                if error_type != "transient":
                    logger.debug(
                        "R42: stream not retryable (%s): %s",
                        error_type, e,
                    )
                    await self._record_failure()
                    raise LLMConnectionError(self.provider_name)
                if attempt >= self.max_retries:
                    logger.warning(
                        "R42: stream exhausted %d retries: %s",
                        self.max_retries, e,
                    )
                    await self._record_failure()
                    raise LLMConnectionError(self.provider_name)
                # R42: exponential backoff with jitter
                delay = min(
                    self.retry_base_delay * (2 ** attempt),
                    self.retry_max_delay,
                )
                jitter = random.uniform(0, delay * 0.1)
                total_delay = delay + jitter
                logger.info(
                    "R42: stream transient error, retry %d/%d after %.2fs: %s",
                    attempt + 1, self.max_retries, total_delay, e,
                )
                # R50: asyncio.sleep does not block the event loop
                await asyncio.sleep(total_delay)

        # Should not reach here, but guard anyway
        if last_exc is not None:
            await self._record_failure()
            raise LLMConnectionError(self.provider_name)

    async def embed(self, text: str) -> list[float]:
        try:
            response = await self.client.post(
                self.api_url.replace("/chat/completions", "/embeddings"),
                headers=self.headers,
                json={"model": self.model_name, "input": text},
            )
            response.raise_for_status()
            return response.json()["data"][0]["embedding"]
        except Exception as e:
            logger.error("Embedding failed: %s", e)
            raise

    async def aclose(self) -> None:
        """关闭底层 httpx 客户端,释放连接池。"""
        try:
            await self.client.aclose()
        except Exception as e:
            logger.debug("OpenAICompatibleProvider close: %s", e)


class OllamaProvider:
    """Ollama provider - 本地模型优化版(2026-07-03).

    优化点:
    - 独立嵌入模型配置(ollama_embed_model)
    - 可配置上下文长度(num_ctx)适配大模型
    - qwen3思维链(thinking)过滤,不暴露推理过程给用户
    - Flash Attention/num_thread等性能参数通过环境变量配置
    """

    def __init__(self, settings: Settings):
        self.settings = settings
        self.base_url = settings.ollama_base_url.rstrip("/")
        self.model_name = settings.chat_model
        self.embed_model_name = getattr(settings, "ollama_embed_model", "nomic-embed-text")
        self.num_ctx = getattr(settings, "ollama_context_length", 16384)
        self.think_enabled = getattr(settings, "ollama_think_enabled", False)
        self.max_tokens = settings.llm_max_tokens
        self.client = httpx.AsyncClient(timeout=settings.llm_request_timeout)
        self._lock = asyncio.Lock()
        self._circuit_state = "CLOSED"
        self._failure_count = 0
        self._last_failure_time = 0.0
        self.provider_name = "ollama"
        self._stream_timeout = getattr(
            settings, "llm_stream_timeout", settings.llm_request_timeout * 2,
        )
        self.max_retries = getattr(settings, "llm_retry_max_attempts", 3)
        self.retry_base_delay = getattr(settings, "llm_retry_base_delay", 1.0)
        self.retry_max_delay = getattr(settings, "llm_retry_max_delay", 8.0)
        self.circuit_failure_threshold = getattr(
            settings, "llm_circuit_failure_threshold", 5,
        )
        logger.info(
            "OllamaProvider初始化: model=%s, embed=%s, ctx=%d, think=%s, timeout=%d",
            self.model_name, self.embed_model_name, self.num_ctx,
            self.think_enabled, settings.llm_request_timeout,
        )

    def _build_options(self, temperature: float) -> dict:
        """构建Ollama options参数,统一性能和采样配置。

        注意: 默认不设置num_ctx(=0),使用模型Modelfile定义的上下文窗口。
        CPU环境下过大的num_ctx会导致KV cache预分配过多内存,推理速度骤降。
        如需大上下文,在.env设置OLLAMA_CONTEXT_LENGTH=8192或更大。
        """
        opts = {
            "temperature": temperature,
            "num_predict": self.max_tokens,
        }
        if not self.think_enabled:
            opts["think"] = False
        if self.num_ctx and self.num_ctx > 0:
            opts["num_ctx"] = self.num_ctx
        return opts

    # ─── R43/R44/R47: Circuit breaker state machine ───

    async def _check_circuit(self) -> None:
        """R43: Check circuit breaker before making a request."""
        async with self._lock:
            now = time.time()
            if self._circuit_state == "OPEN":
                if now - self._last_failure_time >= self.settings.llm_circuit_timeout:
                    self._circuit_state = "HALF_OPEN"
                    logger.info(
                        "R47: circuit OPEN -> HALF_OPEN (provider=%s)",
                        self.provider_name,
                    )
                else:
                    raise LLMConnectionError(
                        f"{self.provider_name}:circuit_open"
                    )

    async def _record_success(self) -> None:
        """R43/R44: Record a successful call."""
        async with self._lock:
            if self._circuit_state in ("OPEN", "HALF_OPEN"):
                logger.info(
                    "R47: circuit %s -> CLOSED (provider=%s)",
                    self._circuit_state,
                    self.provider_name,
                )
            self._circuit_state = "CLOSED"
            self._failure_count = 0

    async def _record_failure(self) -> None:
        """R43/R44: Record a failed call."""
        async with self._lock:
            self._failure_count += 1
            self._last_failure_time = time.time()
            if self._circuit_state == "HALF_OPEN":
                logger.warning(
                    "R47: circuit HALF_OPEN -> OPEN (provider=%s)",
                    self.provider_name,
                )
                self._circuit_state = "OPEN"
            elif self._circuit_state == "CLOSED" and \
                    self._failure_count >= self.circuit_failure_threshold:
                logger.warning(
                    "R47: circuit CLOSED -> OPEN (provider=%s, failures=%d)",
                    self.provider_name,
                    self._failure_count,
                )
                self._circuit_state = "OPEN"

    # ─── R42/R50: Retry with exponential backoff ───

    async def _retry_with_backoff(
        self,
        operation: Any,
        operation_name: str,
    ) -> Any:
        """R42: Execute an operation with retry for transient errors."""
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                return await operation()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                last_exc = e
                error_type = _classify_llm_error(e)
                if error_type != "transient":
                    logger.debug(
                        "R42: %s not retryable (%s): %s",
                        operation_name, error_type, e,
                    )
                    raise
                if attempt >= self.max_retries:
                    logger.warning(
                        "R42: %s exhausted %d retries: %s",
                        operation_name, self.max_retries, e,
                    )
                    raise
                delay = min(
                    self.retry_base_delay * (2 ** attempt),
                    self.retry_max_delay,
                )
                jitter = random.uniform(0, delay * 0.1)
                total_delay = delay + jitter
                logger.info(
                    "R42: %s transient error, retry %d/%d after %.2fs: %s",
                    operation_name, attempt + 1, self.max_retries,
                    total_delay, e,
                )
                # R50: asyncio.sleep does not block the event loop
                await asyncio.sleep(total_delay)
        assert last_exc is not None
        raise last_exc

    async def chat(self, messages: list[dict], temperature: float = 0.1) -> str:
        await self._check_circuit()

        async def _do_request():
            response = await self.client.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": self.model_name,
                    "messages": messages,
                    "options": self._build_options(temperature),
                    "stream": False,
                },
            )
            response.raise_for_status()
            data = response.json()
            content = data.get("message", {}).get("content", "")
            return content if content else ""

        try:
            result = await self._retry_with_backoff(_do_request, "ollama_chat")
            await self._record_success()
            return result
        except Exception as e:
            await self._record_failure()
            logger.error("Ollama chat failed: %s", e)
            raise LLMConnectionError(self.provider_name)

    async def chat_stream(self, messages: list[dict], temperature: float = 0.1):
        await self._check_circuit()

        yielded_any = False
        last_exc: Exception | None = None

        for attempt in range(self.max_retries + 1):
            try:
                async with self.client.stream(
                    "POST",
                    f"{self.base_url}/api/chat",
                    json={
                        "model": self.model_name,
                        "messages": messages,
                        "options": self._build_options(temperature),
                        "stream": True,
                    },
                    timeout=self._stream_timeout,
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if line:
                            try:
                                data = json.loads(line)
                                msg = data.get("message", {})
                                content = msg.get("content", "")
                                if content:
                                    yielded_any = True
                                    yield content
                                if data.get("done"):
                                    break
                            except json.JSONDecodeError:
                                continue
                await self._record_success()
                return
            except asyncio.CancelledError:
                raise
            except Exception as e:
                last_exc = e
                if yielded_any:
                    logger.warning(
                        "R45: stream failed mid-stream (already yielded), not retrying: %s",
                        e,
                    )
                    await self._record_failure()
                    raise LLMConnectionError(self.provider_name)
                error_type = _classify_llm_error(e)
                if error_type != "transient":
                    logger.debug(
                        "R42: stream not retryable (%s): %s",
                        error_type, e,
                    )
                    await self._record_failure()
                    raise LLMConnectionError(self.provider_name)
                if attempt >= self.max_retries:
                    logger.warning(
                        "R42: stream exhausted %d retries: %s",
                        self.max_retries, e,
                    )
                    await self._record_failure()
                    raise LLMConnectionError(self.provider_name)
                delay = min(
                    self.retry_base_delay * (2 ** attempt),
                    self.retry_max_delay,
                )
                jitter = random.uniform(0, delay * 0.1)
                total_delay = delay + jitter
                logger.info(
                    "R42: stream transient error, retry %d/%d after %.2fs: %s",
                    attempt + 1, self.max_retries, total_delay, e,
                )
                await asyncio.sleep(total_delay)

        if last_exc is not None:
            await self._record_failure()
            raise LLMConnectionError(self.provider_name)

    async def embed(self, text: str) -> list[float]:
        try:
            response = await self.client.post(
                f"{self.base_url}/api/embeddings",
                json={"model": self.embed_model_name, "prompt": text},
            )
            response.raise_for_status()
            return response.json()["embedding"]
        except Exception as e:
            logger.error("Ollama embed failed (model=%s): %s", self.embed_model_name, e)
            raise

    async def aclose(self) -> None:
        """关闭底层 httpx 客户端,释放连接池。"""
        try:
            await self.client.aclose()
        except Exception as e:
            logger.debug("OllamaProvider close: %s", e)
