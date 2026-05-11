from typing import Dict, List

from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.logger import logger
from app.exceptions import AIServiceException
from app.services.llm.providers.base import (
    BaseHTTPProvider,
    ModelConfig,
)


class BaiduService(BaseHTTPProvider):

    def __init__(self, config: ModelConfig):
        super().__init__(config)
        self.access_token = None
        from app.core.settings import settings
        self._client_secret = settings.BAIDU_SECRET_KEY

    async def _refresh_token(self):
        try:
            from app.core.settings import settings
            token_url = settings.BAIDU_TOKEN_URL
            headers = {
                "Content-Type": "application/x-www-form-urlencoded",
            }
            payload = {
                "grant_type": "client_credentials",
                "client_id": self.config.api_key,
                "client_secret": self._client_secret,
            }
            response = await self._client.post(token_url, headers=headers, data=payload, timeout=10)
            if response.status_code == 200:
                self.access_token = response.json().get("access_token")
        except Exception as e:
            logger.error(f"百度 token 刷新失败: {e}")

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    async def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        if not self.access_token:
            await self._refresh_token()

        payload = {
            "messages": messages,
            "max_output_tokens": kwargs.get("max_tokens", self.config.max_tokens),
            "temperature": kwargs.get("temperature", self.config.temperature),
        }

        url = f"{self.config.base_url}/rpc/2.0/ai_custom/v1/wenxinworkshop/chat/{self.config.model_name}?access_token={self.access_token}"

        response = await self._make_request(url, payload)
        self._handle_error(response, "Baidu")

        result = response.json()
        if "result" in result:
            return result["result"]
        else:
            raise AIServiceException(f"Baidu API error: {result}")

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    async def embed(self, text: str) -> List[float]:
        if not self.access_token:
            await self._refresh_token()

        url = f"{self.config.base_url}/rpc/2.0/ai_custom/v1/wenxinworkshop/embeddings/{self.config.model_name}?access_token={self.access_token}"

        response = await self._make_request(url, {"input": text})
        self._handle_error(response, "Baidu")

        result = response.json()
        if "data" in result:
            return result["data"][0]["embedding"]
        else:
            raise AIServiceException(f"Baidu API error: {result}")
