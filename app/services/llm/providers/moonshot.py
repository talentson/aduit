import json
from typing import Dict, List, AsyncGenerator

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.logger import logger
from app.services.llm.providers.base import (
    BaseHTTPProvider,
    ModelConfig,
)


class MoonshotService(BaseHTTPProvider):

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

        response = await self._make_request(
            f"{self.config.base_url}/v1/chat/completions",
            payload,
        )
        self._handle_error(response, "Moonshot")
        return response.json()["choices"][0]["message"]["content"]

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    async def stream_chat(self, messages: List[Dict[str, str]], **kwargs) -> AsyncGenerator[str, None]:
        payload = {
            "model": self.config.model_name,
            "messages": messages,
            "max_tokens": kwargs.get("max_tokens", self.config.max_tokens),
            "temperature": kwargs.get("temperature", self.config.temperature),
            "stream": True,
        }

        timeout = kwargs.get("timeout", self.config.timeout)
        async with self._client.stream("POST", f"{self.config.base_url}/v1/chat/completions", headers=self._build_headers(), json=payload, timeout=timeout) as response:
            self._handle_error(response, "Moonshot")
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    chunk_data = line[6:]
                    if chunk_data == "[DONE]":
                        break
                    try:
                        chunk_json = json.loads(chunk_data)
                        if "choices" in chunk_json:
                            delta = chunk_json["choices"][0].get("delta", {})
                            content = delta.get("content", "")
                            if content:
                                yield content
                    except (json.JSONDecodeError, KeyError) as e:
                        logger.debug("Moonshot stream parse: %s", e)

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    async def embed(self, text: str) -> List[float]:
        from app.core.settings import settings
        payload = {"model": settings.MOONSHOT_EMBED_MODEL, "input": text}

        response = await self._make_request(
            f"{self.config.base_url}/v1/embeddings",
            payload,
        )
        self._handle_error(response, "Moonshot")
        return response.json()["data"][0]["embedding"]
