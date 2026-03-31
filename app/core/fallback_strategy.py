"""
多级降级策略模块

实现5级降级策略：
1. Provider切换：Ollama → DeepSeek → Moonshot → OpenAI
2. 模型回退：首选模型失败 → 备用模型列表
3. 本地Ollama回退：本地模型 → Ollama API → Mock
4. 知识库降级：向量搜索 → 关键词搜索 → 规则匹配
5. 规则引擎兜底：MockLLMService返回友好提示
"""

import time
from typing import Any, Callable, Dict, List, Optional
from dataclasses import dataclass
from enum import Enum

from app.core.logger import logger
from app.core.circuit_breaker import circuit_breaker_registry


class FallbackLevel(Enum):
    PRIMARY = 1
    SECONDARY = 2
    TERTIARY = 3
    QUATERNARY = 4
    RULE_ENGINE = 5


@dataclass
class ProviderConfig:
    name: str
    models: List[str]
    priority: int
    timeout: float = 30.0


class MultiLevelFallback:
    def __init__(self):
        self.providers = [
            ProviderConfig("ollama", ["qwen3:8b", "llama3", "phi3"], 1),
            ProviderConfig("deepseek", ["deepseek-chat", "deepseek-coder"], 2),
            ProviderConfig("moonshot", ["moonshot-v1-8k"], 3),
            ProviderConfig("openai", ["gpt-4o-mini", "gpt-4o"], 4),
        ]
        self.provider_status = {}
        self.last_health_check = {}
        self.health_check_interval = 60

    def execute_with_fallback(self, func: Callable, *args, **kwargs) -> Any:
        last_error = None

        for level in FallbackLevel:
            try:
                result = self._try_level(level, func, *args, **kwargs)
                if result is not None:
                    return result
            except Exception as e:
                last_error = e
                logger.warning(f"降级级别 {level.name} 失败: {e}")
                continue

        return {"success": False, "error": f"所有降级级别失败: {last_error}", "source": "fallback_exhausted"}

    def _try_level(self, level: FallbackLevel, func: Callable, *args, **kwargs) -> Any:
        if level == FallbackLevel.PRIMARY:
            return self._try_providers(func, *args, **kwargs)
        elif level == FallbackLevel.SECONDARY:
            return self._try_backup_models(func, *args, **kwargs)
        elif level == FallbackLevel.TERTIARY:
            return self._try_local_ollama(func, *args, **kwargs)
        elif level == FallbackLevel.QUATERNARY:
            return self._try_rule_based(func, *args, **kwargs)
        elif level == FallbackLevel.RULE_ENGINE:
            return self._rule_engine_fallback(*args, **kwargs)

    def _try_providers(self, func: Callable, *args, **kwargs) -> Any:
        for provider in self.providers:
            breaker = circuit_breaker_registry.get_or_create(
                f"provider_{provider.name}",
                failure_threshold=3,
                recovery_timeout=60
            )

            if breaker.is_open:
                logger.warning(f"Provider {provider.name} 熔断器开启，跳过")
                continue

            for model in provider.models:
                try:
                    kwargs["model"] = f"{provider.name}-{model}"
                    result = breaker.execute_sync(func, *args, **kwargs)
                    if result:
                        return result
                except Exception as e:
                    logger.warning(f"Provider {provider.name} 模型 {model} 失败: {e}")
                    continue

        return None

    def _try_backup_models(self, func: Callable, *args, **kwargs) -> Any:
        backup_models = ["ollama-phi3", "deepseek-chat", "gpt-4o-mini"]

        for model in backup_models:
            try:
                kwargs["model"] = model
                result = func(*args, **kwargs)
                if result:
                    return result
            except Exception as e:
                logger.warning(f"备用模型 {model} 失败: {e}")
                continue

        return None

    def _try_local_ollama(self, func: Callable, *args, **kwargs) -> Any:
        try:
            kwargs["model"] = "ollama-qwen3:8b"
            return func(*args, **kwargs)
        except Exception as e:
            logger.warning(f"本地Ollama失败: {e}")
            return None

    def _try_rule_based(self, func: Callable, *args, **kwargs) -> Any:
        logger.info("使用规则引擎降级")
        return self._rule_engine_fallback(*args, **kwargs)

    def _rule_engine_fallback(self, *args, **kwargs) -> Any:
        return {
            "success": True,
            "source": "rule_engine",
            "issues": [],
            "suggestions": ["系统暂时不可用，请稍后重试或联系管理员"],
            "degraded": True
        }


class KnowledgeFallback:
    def search_with_fallback(self, query: str, vector_search: Callable, keyword_search: Callable, rule_match: Callable) -> List[Dict]:
        try:
            results = vector_search(query)
            if results:
                return results
        except Exception as e:
            logger.warning(f"向量搜索失败: {e}")

        try:
            results = keyword_search(query)
            if results:
                return results
        except Exception as e:
            logger.warning(f"关键词搜索失败: {e}")

        try:
            results = rule_match(query)
            return results if results else []
        except Exception as e:
            logger.error(f"规则匹配失败: {e}")
            return []


multi_level_fallback = MultiLevelFallback()
knowledge_fallback = KnowledgeFallback()
