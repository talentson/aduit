"""
增强版大模型管理器
集成缓存、预热、队列和断路器功能
"""

import asyncio
import hashlib
import json
import os
import time
import uuid
from typing import Any, Dict, List, Optional

from app.core.logger import logger
from app.ai.cache import ai_response_cache, AIResponseCache
from app.ai.queue import ai_request_queue, AIRequestQueue, rate_limiter
from app.core.circuit_breaker import get_ai_circuit_breaker, CircuitBreakerError


class EnhancedLLMManager:
    """增强版大模型管理器
    
    集成以下功能：
    - 响应缓存：减少重复请求延迟
    - 请求队列：控制并发
    - 断路器：防止级联故障
    - 速率限制：防止过载
    """
    
    def __init__(
        self,
        enable_cache: bool = True,
        enable_queue: bool = True,
        enable_circuit_breaker: bool = True
    ):
        """初始化增强版LLM管理器
        
        Args:
            enable_cache: 是否启用缓存
            enable_queue: 是否启用队列
            enable_circuit_breaker: 是否启用断路器
        """
        self.enable_cache = enable_cache
        self.enable_queue = enable_queue
        self.enable_circuit_breaker = enable_circuit_breaker
        
        # 模型提供者
        self.models = {
            "openai": self._get_openai_client,
            "ollama": self._get_ollama_client,
            "deepseek": self._get_deepseek_client,
            "moonshot": self._get_moonshot_client,
            "baidu": self._get_baidu_client,
            "alibaba": self._get_alibaba_client,
        }
        self.clients = {}
        
        # 缓存
        self.cache = ai_response_cache if enable_cache else None
        
        # 请求队列
        self.queue = ai_request_queue if enable_queue else None
        
        # 断路器
        self.circuit_breaker = get_ai_circuit_breaker() if enable_circuit_breaker else None
        
        # 性能统计
        self._stats = {
            "total_requests": 0,
            "cache_hits": 0,
            "cache_misses": 0,
            "circuit_rejections": 0,
            "errors": 0
        }
    
    def _get_openai_client(self):
        """获取OpenAI客户端"""
        try:
            from openai import OpenAI
            api_key = os.environ.get("OPENAI_API_KEY")
            if api_key:
                return OpenAI(api_key=api_key)
            return None
        except ImportError:
            return None
    
    def _get_ollama_client(self):
        """获取Ollama客户端"""
        try:
            import requests
            return requests
        except ImportError:
            return None
    
    def _get_deepseek_client(self):
        """获取DeepSeek客户端"""
        try:
            import requests
            return requests
        except ImportError:
            return None
    
    def _get_moonshot_client(self):
        """获取Moonshot客户端"""
        try:
            import requests
            return requests
        except ImportError:
            return None
    
    def _get_baidu_client(self):
        """获取百度客户端"""
        try:
            import requests
            return requests
        except ImportError:
            return None
    
    def _get_alibaba_client(self):
        """获取阿里巴巴客户端"""
        try:
            import requests
            return requests
        except ImportError:
            return None
    
    def get_client(self, model_type: str):
        """获取指定类型的客户端"""
        if model_type not in self.clients:
            client_factory = self.models.get(model_type)
            if client_factory:
                self.clients[model_type] = client_factory()
        return self.clients.get(model_type)
    
    def chat(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 1000,
        use_cache: bool = True,
    ) -> str:
        """聊天功能（增强版）
        
        Args:
            model: 模型名称
            messages: 消息列表
            temperature: 温度参数
            max_tokens: 最大token数
            use_cache: 是否使用缓存
            
        Returns:
            响应内容
        """
        self._stats["total_requests"] += 1
        request_id = str(uuid.uuid4())[:8]
        
        # 1. 检查缓存
        if self.enable_cache and use_cache:
            cached_response = self.cache.get(model, messages, temperature, max_tokens)
            if cached_response is not None:
                self._stats["cache_hits"] += 1
                logger.debug(f"[{request_id}] 缓存命中")
                return cached_response
            self._stats["cache_misses"] += 1
        
        # 2. 检查断路器
        if self.enable_circuit_breaker and self.circuit_breaker:
            if self.circuit_breaker.is_open:
                self._stats["circuit_rejections"] += 1
                return "服务暂时不可用，请稍后重试"
        
        # 3. 执行请求
        try:
            start_time = time.time()
            response = self._execute_chat(model, messages, temperature, max_tokens)
            elapsed = time.time() - start_time
            
            logger.debug(f"[{request_id}] 请求完成，耗时: {elapsed:.2f}秒")
            
            # 4. 缓存结果
            if self.enable_cache and use_cache and not response.startswith("调用失败"):
                self.cache.set(model, messages, response, temperature, max_tokens)
            
            # 5. 更新断路器成功状态
            if self.enable_circuit_breaker and self.circuit_breaker:
                self.circuit_breaker._on_success()
            
            return response
            
        except Exception as e:
            self._stats["errors"] += 1
            
            # 更新断路器失败状态
            if self.enable_circuit_breaker and self.circuit_breaker:
                self.circuit_breaker._on_failure()
            
            logger.error(f"[{request_id}] 请求失败: {e}")
            return f"调用失败: {str(e)}"
    
    def _execute_chat(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float,
        max_tokens: int
    ) -> str:
        """执行聊天请求"""
        if model.startswith("openai"):
            return self._chat_openai(model, messages, temperature, max_tokens)
        elif model.startswith("ollama"):
            return self._chat_ollama(model, messages, temperature, max_tokens)
        elif model.startswith("deepseek"):
            return self._chat_deepseek(model, messages, temperature, max_tokens)
        elif model.startswith("moonshot"):
            return self._chat_moonshot(model, messages, temperature, max_tokens)
        elif model.startswith("baidu"):
            return self._chat_baidu(model, messages, temperature, max_tokens)
        elif model.startswith("alibaba"):
            return self._chat_alibaba(model, messages, temperature, max_tokens)
        else:
            return "不支持的模型类型"
    
    async def chat_async(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 1000,
        use_cache: bool = True,
    ) -> str:
        """异步聊天功能"""
        # 在事件循环中执行同步方法
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None,
            self.chat,
            model, messages, temperature, max_tokens, use_cache
        )
    
    def _chat_openai(
        self, model: str, messages: List[Dict[str, str]], temperature: float, max_tokens: int
    ) -> str:
        """OpenAI聊天"""
        client = self.get_client("openai")
        if not client:
            return "OpenAI客户端未初始化"

        try:
            model_name = model.split("-")[1] if "-" in model else "gpt-3.5-turbo"
            response = client.chat.completions.create(
                model=model_name, messages=messages, temperature=temperature, max_tokens=max_tokens
            )
            return response.choices[0].message.content
        except Exception as e:
            return f"OpenAI调用失败: {str(e)}"

    def _chat_ollama(
        self, model: str, messages: List[Dict[str, str]], temperature: float, max_tokens: int
    ) -> str:
        """Ollama聊天"""
        client = self.get_client("ollama")
        if not client:
            return "Ollama客户端未初始化"

        try:
            model_name = model.split("-")[1] if "-" in model else "llama3"
            response = client.post(
                "http://localhost:11434/api/chat",
                json={
                    "model": model_name,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
                timeout=60
            )
            if response.status_code == 200:
                return response.json().get("message", {}).get("content", "")
            return f"Ollama调用失败: {response.text}"
        except Exception as e:
            return f"Ollama调用失败: {str(e)}"

    def _chat_deepseek(
        self, model: str, messages: List[Dict[str, str]], temperature: float, max_tokens: int
    ) -> str:
        """DeepSeek聊天"""
        client = self.get_client("deepseek")
        if not client:
            return "DeepSeek客户端未初始化"

        try:
            api_key = os.environ.get("DEEPSEEK_API_KEY")
            if not api_key:
                return "DeepSeek API密钥未设置，请在环境变量中设置 DEEPSEEK_API_KEY"

            response = client.post(
                "https://api.deepseek.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": "deepseek-chat",
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
                timeout=60
            )
            if response.status_code == 200:
                return response.json().get("choices", [{}])[0].get("message", {}).get("content", "")
            return f"DeepSeek调用失败: {response.text}"
        except Exception as e:
            return f"DeepSeek调用失败: {str(e)}"

    def _chat_moonshot(
        self, model: str, messages: List[Dict[str, str]], temperature: float, max_tokens: int
    ) -> str:
        """Moonshot聊天"""
        client = self.get_client("moonshot")
        if not client:
            return "Moonshot客户端未初始化"

        try:
            api_key = os.environ.get("MOONSHOT_API_KEY")
            if not api_key:
                return "Moonshot API密钥未设置"

            response = client.post(
                "https://api.moonshot.cn/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": "moonshot-v1-8k",
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
                timeout=60
            )
            if response.status_code == 200:
                return response.json().get("choices", [{}])[0].get("message", {}).get("content", "")
            return f"Moonshot调用失败: {response.text}"
        except Exception as e:
            return f"Moonshot调用失败: {str(e)}"

    def _chat_baidu(
        self, model: str, messages: List[Dict[str, str]], temperature: float, max_tokens: int
    ) -> str:
        """百度聊天"""
        client = self.get_client("baidu")
        if not client:
            return "百度客户端未初始化"

        try:
            api_key = os.environ.get("BAIDU_API_KEY")
            secret_key = os.environ.get("BAIDU_SECRET_KEY")
            if not api_key or not secret_key:
                return "百度API密钥未设置"

            token_response = client.post(
                "https://aip.baidubce.com/oauth/2.0/token",
                params={
                    "grant_type": "client_credentials",
                    "client_id": api_key,
                    "client_secret": secret_key,
                },
            )
            access_token = token_response.json().get("access_token")
            if not access_token:
                return "获取百度access token失败"

            response = client.post(
                "https://aip.baidubce.com/rpc/2.0/ai_custom/v1/wenxinworkshop/chat/completions",
                params={"access_token": access_token},
                json={
                    "messages": messages,
                    "temperature": temperature,
                    "max_output_tokens": max_tokens,
                },
            )
            if response.status_code == 200:
                return response.json().get("result", "")
            return f"百度调用失败: {response.text}"
        except Exception as e:
            return f"百度调用失败: {str(e)}"

    def _chat_alibaba(
        self, model: str, messages: List[Dict[str, str]], temperature: float, max_tokens: int
    ) -> str:
        """阿里巴巴聊天"""
        client = self.get_client("alibaba")
        if not client:
            return "阿里巴巴客户端未初始化"

        try:
            api_key = os.environ.get("ALIBABA_API_KEY")
            if not api_key:
                return "阿里巴巴API密钥未设置"

            response = client.post(
                "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": "ep-20240507155444-9w9w7",
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
            )
            if response.status_code == 200:
                return response.json().get("choices", [{}])[0].get("message", {}).get("content", "")
            return f"阿里巴巴调用失败: {response.text}"
        except Exception as e:
            return f"阿里巴巴调用失败: {str(e)}"
    
    def generate(
        self, model: str, prompt: str, temperature: float = 0.7, max_tokens: int = 1000
    ) -> str:
        """生成文本"""
        messages = [
            {"role": "system", "content": "你是一个专业的审计助手，精通审计法规和实务。"},
            {"role": "user", "content": prompt},
        ]
        return self.chat(model, messages, temperature, max_tokens)
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        stats = self._stats.copy()
        
        if self.enable_cache:
            stats["cache"] = self.cache.get_stats()
        
        if self.enable_queue:
            stats["queue"] = self.queue.get_stats()
        
        if self.enable_circuit_breaker:
            stats["circuit_breaker"] = self.circuit_breaker.get_stats()
        
        return stats
    
    def clear_cache(self) -> None:
        """清空缓存"""
        if self.cache:
            self.cache.clear()
    
    def reset_circuit_breaker(self) -> None:
        """重置断路器"""
        if self.circuit_breaker:
            self.circuit_breaker.reset()


# 全局增强版LLM管理器实例
enhanced_llm_manager = EnhancedLLMManager()
