from typing import Dict, List

from tenacity import retry, stop_after_attempt, wait_exponential

from app.exceptions import AIServiceException
from app.services.llm.providers.base import (
    BaseHTTPProvider,
    ModelConfig,
)


class AlibabaService(BaseHTTPProvider):

    def __init__(self, config: ModelConfig):
        super().__init__(config)
        self._headers = {
            "Authorization": f"Bearer {config.api_key}",
        }

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    async def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        payload = {
            "model": self.config.model_name,
            "input": {"messages": messages},
            "parameters": {
                "max_tokens": kwargs.get("max_tokens", self.config.max_tokens),
                "temperature": kwargs.get("temperature", self.config.temperature),
            },
        }

        response = await self._make_request(
            f"{self.config.base_url}/services/aigc/text-generation/generation",
            payload,
        )
        self._handle_error(response, "Alibaba")
        
        result = response.json()
        if "output" in result and "text" in result["output"]:
            return result["output"]["text"]
        else:
            raise AIServiceException(f"Alibaba API error: {result}")

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    async def embed(self, text: str) -> List[float]:
        payload = {"model": self.config.model_name, "input": text}

        response = await self._make_request(
            f"{self.config.base_url}/services/aigc/multimodal-generation/embeddings",
            payload,
        )
        self._handle_error(response, "Alibaba")
        
        result = response.json()
        if "output" in result and "embeddings" in result["output"]:
            return result["output"]["embeddings"][0]["embedding"]
        else:
            raise AIServiceException(f"Alibaba API error: {result}")
