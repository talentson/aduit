"""LLM Provider implementations."""
from __future__ import annotations

import asyncio
import json
import time

import httpx

from app.core.config import Settings
from app.core.exceptions import LLMConnectionError
from app.core.logging import get_logger

logger = get_logger("audit.llm.provider")


class OpenAICompatibleProvider:
    """OpenAI-compatible API provider (also works with DeepSeek, etc.)."""

    def __init__(self, base_url: str, api_key: str, model_name: str, timeout: int = 60, max_tokens: int = 4096, circuit_timeout: int = 60):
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
        self.client = httpx.AsyncClient(timeout=timeout)
        self._lock = asyncio.Lock()
        self._circuit_open = False
        self._last_failure_time = 0
        self.provider_name = "openai"
        self.max_tokens = max_tokens
        self.circuit_timeout = circuit_timeout

    async def chat(self, messages: list[dict], temperature: float = 0.1) -> str:
        async with self._lock:
            if self._circuit_open and time.time() - self._last_failure_time < self.circuit_timeout:
                raise LLMConnectionError(self.provider_name)
        try:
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
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 401:
                logger.error("LLM auth failed (check API key): %s", e)
                raise LLMConnectionError(f"{self.provider_name}:认证失败")
            async with self._lock:
                self._circuit_open = True
                self._last_failure_time = time.time()
            logger.error("LLM API error: %s", e)
            raise LLMConnectionError(self.provider_name)
        except httpx.TimeoutException:
            logger.error("LLM request timed out")
            raise LLMConnectionError(f"{self.provider_name}:超时")
        except Exception as e:
            async with self._lock:
                self._circuit_open = True
                self._last_failure_time = time.time()
            logger.error("LLM chat failed: %s", e)
            raise LLMConnectionError(self.provider_name)

    async def chat_stream(self, messages: list[dict], temperature: float = 0.1):
        try:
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
                                yield content
                        except json.JSONDecodeError:
                            continue
        except Exception as e:
            logger.error("LLM stream failed: %s", e)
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
            return [0.0] * 384  # fallback

    async def aclose(self) -> None:
        """关闭底层 httpx 客户端,释放连接池。"""
        try:
            await self.client.aclose()
        except Exception as e:
            logger.debug("OpenAICompatibleProvider close: %s", e)


class OllamaProvider:
    """Ollama provider."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.base_url = settings.ollama_base_url.rstrip("/")
        self.model_name = settings.chat_model
        self.client = httpx.AsyncClient(timeout=settings.llm_request_timeout)
        self._lock = asyncio.Lock()
        self._circuit_open = False
        self._last_failure_time = 0
        self.provider_name = "ollama"

    async def chat(self, messages: list[dict], temperature: float = 0.1) -> str:
        async with self._lock:
            if self._circuit_open and time.time() - self._last_failure_time < self.settings.llm_circuit_timeout:
                raise LLMConnectionError(self.provider_name)
        try:
            response = await self.client.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": self.model_name,
                    "messages": messages,
                    "options": {"temperature": temperature},
                },
            )
            response.raise_for_status()
            return response.json()["message"]["content"]
        except Exception as e:
            async with self._lock:
                self._circuit_open = True
                self._last_failure_time = time.time()
            logger.error("Ollama chat failed: %s", e)
            raise LLMConnectionError(self.provider_name)

    async def chat_stream(self, messages: list[dict], temperature: float = 0.1):
        try:
            async with self.client.stream(
                "POST",
                f"{self.base_url}/api/chat",
                json={
                    "model": self.model_name,
                    "messages": messages,
                    "options": {"temperature": temperature},
                    "stream": True,
                },
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line:
                        try:
                            data = json.loads(line)
                            content = data.get("message", {}).get("content", "")
                            if content:
                                yield content
                            if data.get("done"):
                                break
                        except json.JSONDecodeError:
                            continue
        except Exception as e:
            logger.error("Ollama stream failed: %s", e)
            raise LLMConnectionError(self.provider_name)

    async def embed(self, text: str) -> list[float]:
        try:
            response = await self.client.post(
                f"{self.base_url}/api/embeddings",
                json={"model": self.model_name, "prompt": text},
            )
            response.raise_for_status()
            return response.json()["embedding"]
        except Exception as e:
            logger.error("Ollama embed failed: %s", e)
            return [0.0] * 384

    async def aclose(self) -> None:
        """关闭底层 httpx 客户端,释放连接池。"""
        try:
            await self.client.aclose()
        except Exception as e:
            logger.debug("OllamaProvider close: %s", e)