from typing import Dict, List, Optional, AsyncGenerator

from app.core.logger import logger
from app.exceptions import AIServiceException
from app.services.llm.providers.base import (
    LLMService,
    ModelConfig,
)


class MockLLMService(LLMService):

    def __init__(self, config: Optional[ModelConfig] = None):
        self.config = config or ModelConfig(
            model_name="mock-model", api_key="", base_url=""
        )
        logger.warning("使用Mock LLM服务 - 功能受限")

    async def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        user_message = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                user_message = msg.get("content", "")
                break

        return (
            "抱歉，AI服务暂时不可用。\n\n"
            "可能的原因：\n"
            "1. Ollama服务未启动 - 请运行 'ollama serve'\n"
            "2. 未安装模型 - 请运行 'ollama pull qwen3:8b'\n"
            "3. 云端API未配置 - 请在.env文件中配置API密钥\n\n"
            f"您的问题：{user_message[:100]}...\n\n"
            "请联系管理员或查看系统日志获取更多信息。"
        )

    async def stream_chat(self, messages: List[Dict[str, str]], **kwargs) -> AsyncGenerator[str, None]:
        result = await self.chat(messages, **kwargs)
        for char in result:
            yield char

    async def embed(self, text: str) -> List[float]:
        raise AIServiceException("AI service is not available. Embedding requires a configured LLM service.")
