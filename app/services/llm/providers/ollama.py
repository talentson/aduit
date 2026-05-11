import json
import asyncio
from typing import Dict, List, AsyncGenerator

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.logger import logger
from app.exceptions import AIServiceException
from app.services.llm.providers.base import (
    BaseHTTPProvider,
    ModelConfig,
)


class OllamaService(BaseHTTPProvider):

    def __init__(self, config: ModelConfig):
        super().__init__(config)
        self._semaphore = asyncio.Semaphore(10)
        self.max_output_tokens = 2000

    def _truncate_messages(self, messages: List[Dict[str, str]]) -> List[Dict[str, str]]:
        truncated = []
        total_size = 0
        max_size = 80000

        for msg in messages:
            if "content" in msg:
                content = msg["content"]
                if total_size + len(content) > max_size:
                    remaining = max_size - total_size
                    msg["content"] = content[:remaining] + "..."
                    truncated.append(msg)
                    break
                truncated.append(msg)
                total_size += len(content)
            else:
                truncated.append(msg)
        return truncated

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    async def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        async with self._semaphore:
            total_input_tokens = sum(len(json.dumps(msg)) for msg in messages)
            if total_input_tokens > 100000:
                messages = self._truncate_messages(messages)

            max_tokens = min(kwargs.get("max_tokens", self.max_output_tokens), self.max_output_tokens)

            payload = {
                "model": self.config.model_name,
                "messages": messages,
                "stream": False,
                "options": {
                    "max_tokens": max_tokens,
                    "temperature": kwargs.get("temperature", 0.7)
                }
            }

            timeout = kwargs.get("timeout", self.config.timeout)
            response = await self._client.post(
                f"{self.config.base_url}/api/chat",
                json=payload,
                timeout=timeout,
            )
            self._handle_error(response, "Ollama")

            content = response.json()["message"]["content"]
            if len(content) > max_tokens * 4:
                content = content[:max_tokens * 4] + "..."
            return content

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    async def stream_chat(self, messages: List[Dict[str, str]], **kwargs) -> AsyncGenerator[str, None]:
        async with self._semaphore:
            total_input_tokens = sum(len(json.dumps(msg)) for msg in messages)
            if total_input_tokens > 100000:
                messages = self._truncate_messages(messages)

            max_tokens = min(kwargs.get("max_tokens", self.max_output_tokens), self.max_output_tokens)
            max_chars = max_tokens * 4

            payload = {
                "model": self.config.model_name,
                "messages": messages,
                "stream": True,
                "options": {
                    "max_tokens": max_tokens,
                    "temperature": kwargs.get("temperature", 0.7)
                }
            }

            timeout = kwargs.get("timeout", self.config.timeout)
            async with self._client.stream("POST", f"{self.config.base_url}/api/chat", json=payload, timeout=timeout) as response:
                self._handle_error(response, "Ollama")

                full_response = ""
                async for line in response.aiter_lines():
                    if line:
                        try:
                            chunk_json = json.loads(line)
                            if "message" in chunk_json and "content" in chunk_json["message"]:
                                content_chunk = chunk_json["message"]["content"]
                                if len(full_response) + len(content_chunk) > max_chars:
                                    remaining = max_chars - len(full_response)
                                    full_response += content_chunk[:remaining] + "..."
                                    yield full_response
                                    return
                                full_response += content_chunk
                                yield content_chunk
                        except json.JSONDecodeError:
                            logger.debug("Ollama stream: skipping non-JSON line: %s", line[:80])
                        except Exception as e:
                            logger.error(f"处理Ollama流式响应时出错: {e}")

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    async def embed(self, text: str) -> List[float]:
        async with self._semaphore:
            max_text_length = 10000
            if len(text) > max_text_length:
                text = text[:max_text_length] + "..."

            payload = {"model": self.config.model_name, "prompt": text}

            response = await self._client.post(
                f"{self.config.base_url}/api/embeddings",
                json=payload,
            )
            self._handle_error(response, "Ollama")

            embedding = response.json()["embedding"]
            if isinstance(embedding, list) and all(isinstance(x, (int, float)) for x in embedding):
                return embedding
            else:
                raise AIServiceException("Invalid embedding format from Ollama")
