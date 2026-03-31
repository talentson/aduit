#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AI服务管理器

功能：
- 支持多个AI服务提供商
- 自动降级切换
- 健康检查
- 性能监控
- 负载均衡

支持的Provider:
1. OpenAI API
2. DeepSeek API
3. Moonshot (Kimi) API
4. 本地Ollama
5. 规则引擎(降级)
"""

import os
import time
import asyncio
import requests
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any, Union
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime, timedelta
from functools import wraps

from app.core.logger import logger


class ProviderType(Enum):
    """Provider类型"""
    OPENAI = "openai"
    DEEPSEEK = "deepseek"
    MOONSHOT = "moonshot"
    OLLAMA = "ollama"
    RULE_ENGINE = "rule_engine"


@dataclass
class ProviderConfig:
    """Provider配置"""
    type: ProviderType
    name: str
    priority: int  # 优先级，越小越高
    enabled: bool = True
    timeout: int = 30
    max_retries: int = 3
    health_check_interval: int = 60  # 秒


@dataclass
class ProviderStatus:
    """Provider状态"""
    config: ProviderConfig
    is_healthy: bool = True
    last_check: Optional[datetime] = None
    error_count: int = 0
    success_count: int = 0
    avg_response_time: float = 0.0
    total_requests: int = 0


class AIProvider(ABC):
    """AI服务提供商抽象基类"""

    def __init__(self, config: ProviderConfig):
        self.config = config
        self.status = ProviderStatus(config=config)

    @abstractmethod
    async def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """对话接口"""
        pass

    @abstractmethod
    async def embed(self, text: str) -> List[float]:
        """文本嵌入接口"""
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        """健康检查"""
        pass

    async def _track_request(self, coro, is_chat=True):
        """追踪请求"""
        start_time = time.time()

        try:
            result = await coro
            elapsed = time.time() - start_time

            self.status.success_count += 1
            self.status.total_requests += 1
            self.status.is_healthy = True
            self.status.last_check = datetime.now()

            # 更新平均响应时间
            if self.status.total_requests > 0:
                self.status.avg_response_time = (
                    self.status.avg_response_time * (self.status.total_requests - 1) + elapsed
                ) / self.status.total_requests

            logger.info(f"{self.config.name} 请求成功, 耗时: {elapsed:.2f}秒")
            return result

        except Exception as e:
            elapsed = time.time() - start_time

            self.status.error_count += 1
            self.status.total_requests += 1
            self.status.last_check = datetime.now()

            # 错误率过高则标记为不健康
            if self.status.error_count / self.status.total_requests > 0.5:
                self.status.is_healthy = False

            logger.error(f"{self.config.name} 请求失败: {e}")
            raise


class OpenAIProvider(AIProvider):
    """OpenAI API提供商"""

    def __init__(self, api_key: str, base_url: str = "https://api.openai.com/v1", model: str = "gpt-3.5-turbo"):
        config = ProviderConfig(
            type=ProviderType.OPENAI,
            name="OpenAI",
            priority=3
        )
        super().__init__(config)

        self.api_key = api_key
        self.base_url = base_url
        self.model = model

    async def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """对话"""
        import httpx

        async with httpx.AsyncClient(timeout=self.config.timeout) as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": kwargs.get("model", self.model),
                    "messages": messages,
                    "temperature": kwargs.get("temperature", 0.7),
                    "max_tokens": kwargs.get("max_tokens", 2000)
                }
            )

            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]

    async def embed(self, text: str) -> List[float]:
        """文本嵌入"""
        import httpx

        async with httpx.AsyncClient(timeout=self.config.timeout) as client:
            response = await client.post(
                f"{self.base_url}/embeddings",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": "text-embedding-ada-002",
                    "input": text
                }
            )

            response.raise_for_status()
            data = response.json()
            return data["data"][0]["embedding"]

    async def health_check(self) -> bool:
        """健康检查"""
        try:
            await self.chat([{"role": "user", "content": "hi"}], max_tokens=10)
            return True
        except Exception:
            return False


class DeepSeekProvider(AIProvider):
    """DeepSeek API提供商"""

    def __init__(self, api_key: str, base_url: str = "https://api.deepseek.com/v1", model: str = "deepseek-chat"):
        config = ProviderConfig(
            type=ProviderType.DEEPSEEK,
            name="DeepSeek",
            priority=2
        )
        super().__init__(config)

        self.api_key = api_key
        self.base_url = base_url
        self.model = model

    async def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """对话"""
        import httpx

        async with httpx.AsyncClient(timeout=self.config.timeout) as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": kwargs.get("model", self.model),
                    "messages": messages,
                    "temperature": kwargs.get("temperature", 0.7),
                    "max_tokens": kwargs.get("max_tokens", 2000)
                }
            )

            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]

    async def embed(self, text: str) -> List[float]:
        """文本嵌入（DeepSeek暂不支持，使用OpenAI兼容）"""
        raise NotImplementedError("DeepSeek暂不支持embed")

    async def health_check(self) -> bool:
        """健康检查"""
        try:
            await self.chat([{"role": "user", "content": "hi"}], max_tokens=10)
            return True
        except Exception:
            return False


class MoonshotProvider(AIProvider):
    """Moonshot (Kimi) API提供商"""

    def __init__(self, api_key: str, base_url: str = "https://api.moonshot.cn/v1", model: str = "moonshot-v1-8k"):
        config = ProviderConfig(
            type=ProviderType.MOONSHOT,
            name="Moonshot",
            priority=2
        )
        super().__init__(config)

        self.api_key = api_key
        self.base_url = base_url
        self.model = model

    async def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """对话"""
        import httpx

        async with httpx.AsyncClient(timeout=self.config.timeout) as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": kwargs.get("model", self.model),
                    "messages": messages,
                    "temperature": kwargs.get("temperature", 0.7),
                    "max_tokens": kwargs.get("max_tokens", 2000)
                }
            )

            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]

    async def embed(self, text: str) -> List[float]:
        """文本嵌入"""
        raise NotImplementedError("Moonshot暂不支持embed")

    async def health_check(self) -> bool:
        """健康检查"""
        try:
            await self.chat([{"role": "user", "content": "hi"}], max_tokens=10)
            return True
        except Exception:
            return False


class OllamaProvider(AIProvider):
    """本地Ollama提供商"""

    def __init__(self, host: str = "http://localhost:11434", model: str = "qwen3:8b"):
        config = ProviderConfig(
            type=ProviderType.OLLAMA,
            name="Ollama",
            priority=1  # 最高优先级
        )
        super().__init__(config)

        self.host = host
        self.model = model

    async def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """对话"""
        import httpx

        # 转换消息格式
        prompt = "\n".join([f"{m['role']}: {m['content']}" for m in messages])

        async with httpx.AsyncClient(timeout=self.config.timeout) as client:
            response = await client.post(
                f"{self.host}/api/generate",
                json={
                    "model": kwargs.get("model", self.model),
                    "prompt": prompt,
                    "stream": False
                }
            )

            response.raise_for_status()
            data = response.json()
            return data["response"]

    async def embed(self, text: str) -> List[float]:
        """文本嵌入"""
        import httpx

        async with httpx.AsyncClient(timeout=self.config.timeout) as client:
            response = await client.post(
                f"{self.host}/api/embeddings",
                json={
                    "model": kwargs.get("model", self.model),
                    "prompt": text
                }
            )

            response.raise_for_status()
            data = response.json()
            return data["embedding"]

    async def health_check(self) -> bool:
        """健康检查"""
        try:
            response = requests.get(f"{self.host}/api/tags", timeout=2)
            return response.status_code == 200
        except Exception:
            return False


class RuleEngineProvider(AIProvider):
    """规则引擎提供商(降级使用)"""

    def __init__(self):
        config = ProviderConfig(
            type=ProviderType.RULE_ENGINE,
            name="RuleEngine",
            priority=99  # 最低优先级，仅降级使用
        )
        super().__init__(config)

    async def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """对话(规则引擎不支持对话)"""
        raise NotImplementedError("规则引擎不支持对话功能，请配置其他AI服务")

    async def embed(self, text: str) -> List[float]:
        """文本嵌入(使用简单的词频)"""
        from collections import Counter
        import jieba

        words = jieba.lcut(text)
        word_counts = Counter(words)

        # 生成简单的embedding
        embedding = [0.0] * 100
        for word, count in word_counts.items():
            # 简单的hash到维度
            idx = hash(word) % 100
            embedding[idx] = float(count)

        # 归一化
        total = sum(embedding)
        if total > 0:
            embedding = [x / total for x in embedding]

        return embedding

    async def health_check(self) -> bool:
        """健康检查(总是健康)"""
        return True


class AIServiceManager:
    """AI服务管理器"""

    def __init__(self):
        self.providers: Dict[str, AIProvider] = {}
        self.current_provider: Optional[AIProvider] = None
        self._init_providers()

    def _init_providers(self):
        """初始化Providers"""
        # 1. 尝试本地Ollama
        ollama_host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
        ollama_model = os.getenv("OLLAMA_MODEL", "qwen3:8b")
        try:
            ollama_provider = OllamaProvider(host=ollama_host, model=ollama_model)
            if asyncio.run(ollama_provider.health_check()):
                self.providers["ollama"] = ollama_provider
                logger.info(f"Ollama服务可用: {ollama_host}")
        except Exception:
            logger.warning("Ollama服务不可用")

        # 2. 尝试DeepSeek
        deepseek_key = os.getenv("DEEPSEEK_API_KEY")
        if deepseek_key:
            self.providers["deepseek"] = DeepSeekProvider(api_key=deepseek_key)
            logger.info("DeepSeek服务已配置")

        # 3. 尝试OpenAI
        openai_key = os.getenv("OPENAI_API_KEY")
        if openai_key:
            self.providers["openai"] = OpenAIProvider(api_key=openai_key)
            logger.info("OpenAI服务已配置")

        # 4. 尝试Moonshot
        moonshot_key = os.getenv("MOONSHOT_API_KEY")
        if moonshot_key:
            self.providers["moonshot"] = MoonshotProvider(api_key=moonshot_key)
            logger.info("Moonshot服务已配置")

        # 5. 规则引擎(总是可用)
        self.providers["rule_engine"] = RuleEngineProvider()
        logger.info("规则引擎已就绪(降级使用)")

        # 按优先级排序并选择当前provider
        self._select_provider()

    def _select_provider(self):
        """选择最佳的Provider"""
        # 按优先级排序
        sorted_providers = sorted(
            self.providers.items(),
            key=lambda x: x[1].config.priority
        )

        for name, provider in sorted_providers:
            if provider.config.enabled and asyncio.run(provider.health_check()):
                self.current_provider = provider
                logger.info(f"当前使用Provider: {provider.config.name}")
                return

        # 降级到规则引擎
        self.current_provider = self.providers["rule_engine"]
        logger.warning("所有AI服务不可用，使用规则引擎")

    def get_provider(self) -> AIProvider:
        """获取当前Provider"""
        if not self.current_provider:
            self._select_provider()

        return self.current_provider

    async def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """对话"""
        provider = self.get_provider()

        try:
            result = await provider.chat(messages, **kwargs)
            return result
        except Exception as e:
            logger.error(f"{provider.config.name} 请求失败: {e}")

            # 尝试切换到其他provider
            self._select_provider()
            provider = self.get_provider()

            logger.info(f"切换到 {provider.config.name}")

            try:
                result = await provider.chat(messages, **kwargs)
                return result
            except Exception as e2:
                logger.error(f"切换后仍失败: {e2}")
                raise

    async def embed(self, text: str) -> List[float]:
        """文本嵌入"""
        provider = self.get_provider()

        try:
            result = await provider.embed(text)
            return result
        except Exception as e:
            logger.error(f"{provider.config.name} embed失败: {e}")

            # 尝试切换到其他provider
            self._select_provider()
            provider = self.get_provider()

            logger.info(f"切换到 {provider.config.name} 进行embed")

            try:
                result = await provider.embed(text)
                return result
            except Exception as e2:
                logger.error(f"切换后仍失败: {e2}")
                raise

    def get_status(self) -> Dict[str, Any]:
        """获取所有Provider状态"""
        status = {
            "current_provider": self.current_provider.config.name if self.current_provider else None,
            "providers": {}
        }

        for name, provider in self.providers.items():
            status["providers"][name] = {
                "name": provider.config.name,
                "priority": provider.config.priority,
                "enabled": provider.config.enabled,
                "is_healthy": provider.status.is_healthy,
                "success_count": provider.status.success_count,
                "error_count": provider.status.error_count,
                "avg_response_time": provider.status.avg_response_time
            }

        return status


# 全局单例
ai_service_manager = AIServiceManager()


# 便捷函数
async def chat(messages: List[Dict[str, str]], **kwargs) -> str:
    """便捷的chat函数"""
    return await ai_service_manager.chat(messages, **kwargs)


async def embed(text: str) -> List[float]:
    """便捷的embed函数"""
    return await ai_service_manager.embed(text)


def get_status() -> Dict[str, Any]:
    """获取状态"""
    return ai_service_manager.get_status()
