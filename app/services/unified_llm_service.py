"""统一LLM服务，管理多个模型提供商"""

import os
from typing import List, Dict, Any, Optional, AsyncIterator
from enum import Enum
from dataclasses import dataclass
import asyncio

from app.core.logger import logger
from app.services.llm_service import (
    LLMService,
    OpenAIService,
    OllamaService,
    AuditWenService,
    ModelConfig,
)


class LLMProvider(str, Enum):
    """LLM提供商枚举"""
    OPENAI = "openai"
    OLLAMA = "ollama"
    AUDITWEN = "auditwen"
    QWEN = "qwen"


@dataclass
class ProviderConfig:
    """提供商配置"""
    name: str
    weight: float = 1.0
    specialty: str = ""
    enabled: bool = True


class UnifiedLLMService:
    """统一LLM服务，管理多个模型提供商"""

    def __init__(self):
        self.providers: Dict[str, LLMService] = {}
        self.provider_configs: Dict[str, ProviderConfig] = {}
        self.default_provider: Optional[str] = None

    def register_provider(
        self,
        name: str,
        provider: LLMService,
        config: Optional[ProviderConfig] = None
    ):
        """注册LLM提供商"""
        self.providers[name] = provider
        self.provider_configs[name] = config or ProviderConfig(name=name)
        logger.info(f"注册LLM提供商: {name}")

    def set_default(self, name: str):
        """设置默认提供商"""
        if name not in self.providers:
            raise ValueError(f"提供商 {name} 未注册")
        self.default_provider = name
        logger.info(f"设置默认LLM提供商: {name}")

    def get_provider(self, name: Optional[str] = None) -> LLMService:
        """获取提供商实例"""
        provider_name = name or self.default_provider
        if not provider_name:
            raise ValueError("未指定提供商且无默认提供商")
        if provider_name not in self.providers:
            raise ValueError(f"提供商 {provider_name} 未注册")
        return self.providers[provider_name]

    async def chat(
        self,
        messages: List[Dict[str, str]],
        provider: Optional[str] = None,
        **kwargs
    ) -> str:
        """统一对话接口"""
        llm = self.get_provider(provider)
        return llm.chat(messages, **kwargs)

    async def stream_chat(
        self,
        messages: List[Dict[str, str]],
        provider: Optional[str] = None,
        **kwargs
    ) -> str:
        """统一流式对话接口"""
        llm = self.get_provider(provider)
        return llm.stream_chat(messages, **kwargs)

    async def embed(
        self,
        text: str,
        provider: Optional[str] = None
    ) -> List[float]:
        """统一文本嵌入接口"""
        llm = self.get_provider(provider)
        return llm.embed(text)

    def list_providers(self) -> List[Dict[str, Any]]:
        """列出所有注册的提供商"""
        providers = []
        for name, config in self.provider_configs.items():
            providers.append({
                "name": name,
                "specialty": config.specialty,
                "weight": config.weight,
                "enabled": config.enabled,
                "is_default": name == self.default_provider,
            })
        return providers

    def health_check(self) -> Dict[str, bool]:
        """健康检查"""
        results = {}
        for name, provider in self.providers.items():
            try:
                provider.chat([{"role": "user", "content": "ping"}])
                results[name] = True
            except Exception as e:
                logger.warning(f"提供商 {name} 健康检查失败: {e}")
                results[name] = False
        return results


def create_unified_llm_service() -> UnifiedLLMService:
    """创建统一LLM服务实例"""
    service = UnifiedLLMService()

    openai_api_key = os.getenv("OPENAI_API_KEY")
    if openai_api_key:
        openai_config = ModelConfig(
            model_name=os.getenv("OPENAI_MODEL", "gpt-4"),
            api_key=openai_api_key,
            base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        )
        openai_provider = OpenAIService(openai_config)
        service.register_provider(
            "openai",
            openai_provider,
            ProviderConfig(name="openai", weight=0.3, specialty="复杂分析")
        )

    ollama_host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
    ollama_model = os.getenv("OLLAMA_MODEL", "qwen3:8b")
    ollama_config = ModelConfig(
        model_name=ollama_model,
        api_key="",
        base_url=ollama_host,
    )
    ollama_provider = OllamaService(ollama_config)
    service.register_provider(
        "qwen",
        ollama_provider,
        ProviderConfig(name="qwen", weight=0.3, specialty="通用推理")
    )

    auditwen_model = os.getenv("AUDITWEN_MODEL", "auditwen:latest")
    auditwen_config = ModelConfig(
        model_name=auditwen_model,
        api_key="",
        base_url=ollama_host,
    )
    auditwen_provider = AuditWenService(auditwen_config)
    service.register_provider(
        "auditwen",
        auditwen_provider,
        ProviderConfig(name="auditwen", weight=0.4, specialty="审计专业分析")
    )

    if os.getenv("OPENAI_API_KEY"):
        service.set_default("openai")
    else:
        service.set_default("qwen")

    return service


unified_llm_service = create_unified_llm_service()
