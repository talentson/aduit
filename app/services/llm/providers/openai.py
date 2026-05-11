import json
from typing import AsyncGenerator, Dict, List

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.logger import logger
from app.services.llm.providers.base import (
    BaseHTTPProvider,
    ModelConfig,
)


class OpenAIService(BaseHTTPProvider):

    def __init__(self, config: ModelConfig):
        super().__init__(config)
        self._headers = {
            "Authorization": f"Bearer {config.api_key}",
        }

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    async def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        payload = {
            "model": self.config.model_name,
            "messages": messages,
            "max_tokens": kwargs.get("max_tokens", self.config.max_tokens),
            "temperature": kwargs.get("temperature", self.config.temperature),
        }

        timeout = kwargs.get("timeout", self.config.timeout)
        response = await self._client.post(
            f"{self.config.base_url}/chat/completions",
            headers=self._build_headers(),
            json=payload,
            timeout=timeout,
        )
        self._handle_error(response, "OpenAI")
        return response.json()["choices"][0]["message"]["content"]

    async def stream_chat(self, messages: List[Dict[str, str]], **kwargs) -> AsyncGenerator[str, None]:
        payload = {
            "model": self.config.model_name,
            "messages": messages,
            "max_tokens": kwargs.get("max_tokens", self.config.max_tokens),
            "temperature": kwargs.get("temperature", self.config.temperature),
            "stream": True,
        }

        timeout = kwargs.get("timeout", self.config.timeout)
        async with self._client.stream(
            "POST",
            f"{self.config.base_url}/chat/completions",
            headers=self._build_headers(),
            json=payload,
            timeout=timeout,
        ) as response:
            self._handle_error(response, "OpenAI")
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    data = line[6:]
                    if data.strip() == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                        if "choices" in chunk and chunk["choices"]:
                            delta = chunk["choices"][0].get("delta", {})
                            if "content" in delta:
                                yield delta["content"]
                    except (json.JSONDecodeError, KeyError) as e:
                        logger.debug("OpenAI stream parse: %s", e)

    async def astream_chat(self, messages: List[Dict[str, str]], **kwargs) -> AsyncGenerator[str, None]:
        async for token in self.stream_chat(messages, **kwargs):
            yield token

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    async def embed(self, text: str) -> List[float]:
        from app.core.settings import settings
        payload = {"model": settings.OPENAI_EMBED_MODEL, "input": text}

        response = await self._client.post(
            f"{self.config.base_url}/embeddings",
            headers=self._build_headers(),
            json=payload,
        )
        self._handle_error(response, "OpenAI")
        return response.json()["data"][0]["embedding"]


class AzureOpenAIService(BaseHTTPProvider):

    def __init__(self, config: ModelConfig):
        super().__init__(config)
        self._headers = {"api-key": config.api_key}

    def _build_headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        headers.update(self._headers)
        return headers

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        payload = {
            "messages": messages,
            "max_tokens": kwargs.get("max_tokens", self.config.max_tokens),
            "temperature": kwargs.get("temperature", self.config.temperature),
        }

        response = self._make_request(self.config.base_url, payload)
        self._handle_error(response, "Azure OpenAI")
        return response.json()["choices"][0]["message"]["content"]

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    def embed(self, text: str) -> List[float]:
        payload = {"input": text}

        response = self._make_request(
            self.config.base_url.replace("chat", "embeddings"),
            payload,
        )
        self._handle_error(response, "Azure OpenAI")
        return response.json()["data"][0]["embedding"]
