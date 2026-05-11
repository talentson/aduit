import json
import os
import asyncio
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, AsyncGenerator, Dict, List, Optional, Union

import httpx

from app.core.logger import logger
from app.core.container import injectable
from app.exceptions import AIServiceException


def _get_ssl_verify() -> bool:
    from app.core.settings import settings
    return settings.LLM_SSL_VERIFY


@dataclass
class ModelConfig:
    model_name: str
    api_key: str
    base_url: str
    max_tokens: int = 4096
    temperature: float = 0.7
    timeout: int = 60


@injectable()
class LLMService(ABC):
    @abstractmethod
    async def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        pass

    async def stream_chat(self, messages: List[Dict[str, str]], **kwargs) -> AsyncGenerator[str, None]:
        raise NotImplementedError(
            f"{self.__class__.__name__} 必须实现 stream_chat 方法以支持真正的SSE流式输出。"
            f"请参考 OllamaService 的实现方式。"
        )

    async def astream_chat(self, messages: List[Dict[str, str]], **kwargs) -> AsyncGenerator[str, None]:
        async for token in self.stream_chat(messages, **kwargs):
            yield token

    @abstractmethod
    async def embed(self, text: str) -> List[float]:
        pass

    async def batch_chat(self, batch_messages: List[List[Dict[str, str]]]) -> List[str]:
        results = []
        for messages in batch_messages:
            results.append(await self.chat(messages))
        return results


class BaseHTTPProvider(LLMService):
    def __init__(self, config: ModelConfig):
        self.config = config
        self._headers: Dict[str, str] = {}
        verify = _get_ssl_verify()
        limits = httpx.Limits(max_keepalive_connections=20, max_connections=100)
        self._client = httpx.AsyncClient(verify=verify, timeout=config.timeout, limits=limits)

    async def close(self):
        """Close the shared HTTP client connection pool."""
        await self._client.aclose()

    def _build_headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        headers.update(self._headers)
        return headers

    async def _make_request(
        self,
        url: str,
        payload: Dict[str, Any],
        timeout: Optional[int] = None,
    ) -> httpx.Response:
        headers = self._build_headers()
        if timeout is not None:
            return await self._client.post(url, headers=headers, json=payload, timeout=timeout)
        return await self._client.post(url, headers=headers, json=payload)

    def _handle_error(self, response: httpx.Response, provider_name: str = "LLM") -> None:
        if response.status_code != 200:
            raise AIServiceException(
                f"{provider_name} API error (HTTP {response.status_code}): {response.text}"
            )

    async def _astream_sse(
        self, url: str, payload: Dict[str, Any], timeout: Optional[int] = None
    ) -> AsyncGenerator[str, None]:
        headers = self._build_headers()
        payload_with_stream = {**payload, "stream": True}
        stream_kwargs = {"headers": headers, "json": payload_with_stream}
        if timeout is not None:
            stream_kwargs["timeout"] = timeout

        async with self._client.stream("POST", url, **stream_kwargs) as response:
            if response.status_code != 200:
                error_body = await response.aread()
                raise AIServiceException(
                    f"Stream API error (HTTP {response.status_code}): {error_body.decode()}"
                )
            async for line in response.aiter_lines():
                if not line:
                    continue
                if not line.startswith("data: "):
                    continue
                chunk_data = line[6:].strip()
                if not chunk_data or chunk_data == "[DONE]":
                    break
                try:
                    chunk_json = json.loads(chunk_data)
                    if "choices" in chunk_json:
                        delta = chunk_json["choices"][0].get("delta", {})
                        content = delta.get("content", "")
                        if content:
                            yield content
                except (json.JSONDecodeError, KeyError, IndexError, TypeError):
                    logger.debug("BaseHTTPProvider SSE parse: skipping non-standard line: %s", line[:120])
