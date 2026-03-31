import json
import os
import queue
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Union

import requests
from app.modules.core.logger import logger


@dataclass
class ModelConfig:
    """模型配置"""

    model_name: str
    api_key: str
    base_url: str
    max_tokens: int = 4096
    temperature: float = 0.7
    timeout: int = 30


class LLMService(ABC):
    """大模型服务抽象基类"""

    @abstractmethod
    def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """对话接口"""
        pass

    @abstractmethod
    def embed(self, text: str) -> List[float]:
        """文本嵌入接口"""
        pass

    @abstractmethod
    def batch_chat(self, batch_messages: List[List[Dict[str, str]]]) -> List[str]:
        """批量对话接口"""
        pass

    def _parse_openai_stream_chunk(self, chunk_str: str) -> Optional[str]:
        """
        解析OpenAI格式的流式响应块

        Args:
            chunk_str: 原始流式响应字符串

        Returns:
            解析出的内容，如果没有内容则返回None
        """
        if chunk_str.startswith("data: "):
            chunk_data = chunk_str[6:]
            if chunk_data == "[DONE]":
                return None
            try:
                chunk_json = json.loads(chunk_data)
                if "choices" in chunk_json:
                    delta = chunk_json["choices"][0]["delta"]
                    if "content" in delta:
                        return delta["content"]
            except (json.JSONDecodeError, KeyError):
                pass
        return None

    def _process_openai_stream(self, response) -> str:
        """
        处理OpenAI格式的流式响应

        Args:
            response: HTTP响应对象

        Returns:
            完整的响应文本
        """
        full_response = ""
        for chunk in response.iter_lines():
            if chunk:
                chunk_str = chunk.decode("utf-8")
                content = self._parse_openai_stream_chunk(chunk_str)
                if content is not None:
                    full_response += content
        return full_response


class OpenAIService(LLMService):
    """OpenAI服务"""

    def __init__(self, config: ModelConfig):
        self.config = config
        self.headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config.api_key}",
        }

    def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        payload = {
            "model": self.config.model_name,
            "messages": messages,
            "max_tokens": kwargs.get("max_tokens", self.config.max_tokens),
            "temperature": kwargs.get("temperature", self.config.temperature),
        }

        response = requests.post(
            f"{self.config.base_url}/chat/completions",
            headers=self.headers,
            json=payload,
            timeout=self.config.timeout,
        )

        if response.status_code == 200:
            return response.json()["choices"][0]["message"]["content"]
        else:
            raise Exception(f"OpenAI API error: {response.text}")

    def stream_chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """流式对话"""
        payload = {
            "model": self.config.model_name,
            "messages": messages,
            "max_tokens": kwargs.get("max_tokens", self.config.max_tokens),
            "temperature": kwargs.get("temperature", self.config.temperature),
            "stream": True,
        }

        response = requests.post(
            f"{self.config.base_url}/chat/completions",
            headers=self.headers,
            json=payload,
            timeout=self.config.timeout,
            stream=True,
        )

        if response.status_code == 200:
            return self._process_openai_stream(response)
        else:
            raise Exception(f"OpenAI API error: {response.text}")

    def embed(self, text: str) -> List[float]:
        payload = {"model": "text-embedding-3-small", "input": text}

        response = requests.post(
            f"{self.config.base_url}/embeddings",
            headers=self.headers,
            json=payload,
            timeout=self.config.timeout,
        )

        if response.status_code == 200:
            return response.json()["data"][0]["embedding"]
        else:
            raise Exception(f"OpenAI API error: {response.text}")

    def batch_chat(self, batch_messages: List[List[Dict[str, str]]]) -> List[str]:
        results = []
        for messages in batch_messages:
            results.append(self.chat(messages))
        return results


class AzureOpenAIService(LLMService):
    """Azure OpenAI服务"""

    def __init__(self, config: ModelConfig):
        self.config = config
        self.headers = {"Content-Type": "application/json", "api-key": config.api_key}

    def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        payload = {
            "messages": messages,
            "max_tokens": kwargs.get("max_tokens", self.config.max_tokens),
            "temperature": kwargs.get("temperature", self.config.temperature),
        }

        response = requests.post(
            self.config.base_url, headers=self.headers, json=payload, timeout=self.config.timeout
        )

        if response.status_code == 200:
            return response.json()["choices"][0]["message"]["content"]
        else:
            raise Exception(f"Azure OpenAI API error: {response.text}")

    def embed(self, text: str) -> List[float]:
        payload = {"input": text}

        response = requests.post(
            self.config.base_url.replace("chat", "embeddings"),
            headers=self.headers,
            json=payload,
            timeout=self.config.timeout,
        )

        if response.status_code == 200:
            return response.json()["data"][0]["embedding"]
        else:
            raise Exception(f"Azure OpenAI API error: {response.text}")

    def batch_chat(self, batch_messages: List[List[Dict[str, str]]]) -> List[str]:
        results = []
        for messages in batch_messages:
            results.append(self.chat(messages))
        return results


class OllamaService(LLMService):
    """Ollama本地模型服务"""

    def __init__(self, config: ModelConfig):
        self.config = config
        self.headers = {"Content-Type": "application/json"}

    def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        payload = {"model": self.config.model_name, "messages": messages, "stream": False}

        response = requests.post(
            f"{self.config.base_url}/api/chat",
            headers=self.headers,
            json=payload,
            timeout=self.config.timeout,
        )

        if response.status_code == 200:
            return response.json()["message"]["content"]
        else:
            raise Exception(f"Ollama API error: {response.text}")

    def stream_chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """流式对话"""
        payload = {"model": self.config.model_name, "messages": messages, "stream": True}

        response = requests.post(
            f"{self.config.base_url}/api/chat",
            headers=self.headers,
            json=payload,
            timeout=self.config.timeout,
            stream=True,
        )

        if response.status_code == 200:
            full_response = ""
            for chunk in response.iter_lines():
                if chunk:
                    chunk_str = chunk.decode("utf-8")
                    try:
                        chunk_json = json.loads(chunk_str)
                        if "message" in chunk_json and "content" in chunk_json["message"]:
                            full_response += chunk_json["message"]["content"]
                    except (json.JSONDecodeError, KeyError):
                        pass
            return full_response
        else:
            raise Exception(f"Ollama API error: {response.text}")

    def embed(self, text: str) -> List[float]:
        payload = {"model": self.config.model_name, "prompt": text}

        response = requests.post(
            f"{self.config.base_url}/api/embeddings",
            headers=self.headers,
            json=payload,
            timeout=self.config.timeout,
        )

        if response.status_code == 200:
            return response.json()["embedding"]
        else:
            raise Exception(f"Ollama API error: {response.text}")

    def batch_chat(self, batch_messages: List[List[Dict[str, str]]]) -> List[str]:
        results = []
        for messages in batch_messages:
            results.append(self.chat(messages))
        return results


class ModelRegistry:
    """模型注册表"""

    def __init__(self):
        self.models = {}
        self.lock = threading.RLock()

    def register_model(self, name: str, service: LLMService):
        """注册模型"""
        with self.lock:
            self.models[name] = service

    def get_model(self, name: str) -> LLMService:
        """获取模型"""
        with self.lock:
            return self.models.get(name)

    def list_models(self) -> List[str]:
        """列出所有模型"""
        with self.lock:
            return list(self.models.keys())


class LLMTaskQueue:
    """大模型任务队列"""

    def __init__(self, max_workers: int = 4):
        self.queue = queue.Queue()
        self.workers = []
        self.max_workers = max_workers
        self.running = False

    def start(self):
        """启动工作线程"""
        self.running = True
        for i in range(self.max_workers):
            worker = threading.Thread(target=self._worker)
            worker.daemon = True
            worker.start()
            self.workers.append(worker)

    def stop(self):
        """停止工作线程"""
        self.running = False
        for worker in self.workers:
            worker.join()

    def _worker(self):
        """工作线程"""
        while self.running:
            try:
                task = self.queue.get(timeout=1)
                try:
                    task()
                finally:
                    self.queue.task_done()
            except queue.Empty:
                continue

    def add_task(self, task):
        """添加任务"""
        self.queue.put(task)


class DeepSeekService(LLMService):
    """DeepSeek大模型服务"""

    def __init__(self, config: ModelConfig):
        self.config = config
        self.headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config.api_key}",
        }

    def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        payload = {
            "model": self.config.model_name,
            "messages": messages,
            "max_tokens": kwargs.get("max_tokens", self.config.max_tokens),
            "temperature": kwargs.get("temperature", self.config.temperature),
        }

        response = requests.post(
            f"{self.config.base_url}/chat/completions",
            headers=self.headers,
            json=payload,
            timeout=self.config.timeout,
            verify=True,  # 启用SSL验证
        )

        if response.status_code == 200:
            return response.json()["choices"][0]["message"]["content"]
        else:
            raise Exception(f"DeepSeek API error: {response.text}")

    def stream_chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """流式对话"""
        payload = {
            "model": self.config.model_name,
            "messages": messages,
            "max_tokens": kwargs.get("max_tokens", self.config.max_tokens),
            "temperature": kwargs.get("temperature", self.config.temperature),
            "stream": True,
        }

        response = requests.post(
            f"{self.config.base_url}/chat/completions",
            headers=self.headers,
            json=payload,
            timeout=self.config.timeout,
            stream=True,
            verify=False,
        )

        if response.status_code == 200:
            return self._process_openai_stream(response)
        else:
            raise Exception(f"DeepSeek API error: {response.text}")

    def embed(self, text: str) -> List[float]:
        payload = {"model": "deepseek-embed", "input": text}

        response = requests.post(
            f"{self.config.base_url}/embeddings",
            headers=self.headers,
            json=payload,
            timeout=self.config.timeout,
            verify=True,  # 启用SSL验证
        )

        if response.status_code == 200:
            return response.json()["data"][0]["embedding"]
        else:
            raise Exception(f"DeepSeek API error: {response.text}")

    def batch_chat(self, batch_messages: List[List[Dict[str, str]]]) -> List[str]:
        results = []
        for messages in batch_messages:
            results.append(self.chat(messages))
        return results


class MoonshotService(LLMService):
    """月之暗面(Moonshot)大模型服务 - Kimi"""

    def __init__(self, config: ModelConfig):
        self.config = config
        self.headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config.api_key}",
        }

    def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        payload = {
            "model": self.config.model_name,
            "messages": messages,
            "max_tokens": kwargs.get("max_tokens", self.config.max_tokens),
            "temperature": kwargs.get("temperature", self.config.temperature),
        }

        response = requests.post(
            f"{self.config.base_url}/v1/chat/completions",
            headers=self.headers,
            json=payload,
            timeout=self.config.timeout,
        )

        if response.status_code == 200:
            return response.json()["choices"][0]["message"]["content"]
        else:
            raise Exception(f"Moonshot API error: {response.text}")

    def stream_chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """流式对话"""
        payload = {
            "model": self.config.model_name,
            "messages": messages,
            "max_tokens": kwargs.get("max_tokens", self.config.max_tokens),
            "temperature": kwargs.get("temperature", self.config.temperature),
            "stream": True,
        }

        response = requests.post(
            f"{self.config.base_url}/v1/chat/completions",
            headers=self.headers,
            json=payload,
            timeout=self.config.timeout,
            stream=True,
        )

        if response.status_code == 200:
            return self._process_openai_stream(response)
        else:
            raise Exception(f"Moonshot API error: {response.text}")

    def embed(self, text: str) -> List[float]:
        payload = {"model": "moonshot-v1-embed", "input": text}

        response = requests.post(
            f"{self.config.base_url}/v1/embeddings",
            headers=self.headers,
            json=payload,
            timeout=self.config.timeout,
        )

        if response.status_code == 200:
            return response.json()["data"][0]["embedding"]
        else:
            raise Exception(f"Moonshot API error: {response.text}")

    def batch_chat(self, batch_messages: List[List[Dict[str, str]]]) -> List[str]:
        results = []
        for messages in batch_messages:
            results.append(self.chat(messages))
        return results


class BaiduService(LLMService):
    """百度文心一言大模型服务"""

    def __init__(self, config: ModelConfig):
        self.config = config
        self.access_token = None
        self._refresh_token()

    def _refresh_token(self):
        """获取百度 access_token"""
        try:
            token_url = f"https://aip.baidubce.com/oauth/2.0/token?grant_type=client_credentials&client_id={self.config.api_key}&client_secret={self.config.base_url}"
            response = requests.post(token_url, timeout=10)
            if response.status_code == 200:
                self.access_token = response.json().get("access_token")
        except Exception as e:
            logger.error(f"获取百度 access_token 失败: {e}")

    def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        if not self.access_token:
            self._refresh_token()

        payload = {
            "messages": messages,
            "max_output_tokens": kwargs.get("max_tokens", self.config.max_tokens),
            "temperature": kwargs.get("temperature", self.config.temperature),
        }

        url = f"https://aip.baidubce.com/rpc/2.0/ai_custom/v1/wenxinworkshop/chat/{self.config.model_name}?access_token={self.access_token}"

        response = requests.post(
            url,
            headers={"Content-Type": "application/json"},
            json=payload,
            timeout=self.config.timeout,
        )

        if response.status_code == 200:
            result = response.json()
            if "result" in result:
                return result["result"]
            else:
                raise Exception(f"Baidu API error: {result}")
        else:
            raise Exception(f"Baidu API error: {response.text}")

    def embed(self, text: str) -> List[float]:
        if not self.access_token:
            self._refresh_token()

        url = f"https://aip.baidubce.com/rpc/2.0/ai_custom/v1/wenxinworkshop/embeddings/{self.config.model_name}?access_token={self.access_token}"

        response = requests.post(
            url,
            headers={"Content-Type": "application/json"},
            json={"input": text},
            timeout=self.config.timeout,
        )

        if response.status_code == 200:
            result = response.json()
            if "data" in result:
                return result["data"][0]["embedding"]
            else:
                raise Exception(f"Baidu API error: {result}")
        else:
            raise Exception(f"Baidu API error: {response.text}")

    def batch_chat(self, batch_messages: List[List[Dict[str, str]]]) -> List[str]:
        results = []
        for messages in batch_messages:
            results.append(self.chat(messages))
        return results


class AlibabaService(LLMService):
    """阿里通义千问大模型服务"""

    def __init__(self, config: ModelConfig):
        self.config = config
        self.headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config.api_key}",
        }

    def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        payload = {
            "model": self.config.model_name,
            "input": {"messages": messages},
            "parameters": {
                "max_tokens": kwargs.get("max_tokens", self.config.max_tokens),
                "temperature": kwargs.get("temperature", self.config.temperature),
            },
        }

        response = requests.post(
            f"{self.config.base_url}/services/aigc/text-generation/generation",
            headers=self.headers,
            json=payload,
            timeout=self.config.timeout,
        )

        if response.status_code == 200:
            result = response.json()
            if "output" in result and "text" in result["output"]:
                return result["output"]["text"]
            else:
                raise Exception(f"Alibaba API error: {result}")
        else:
            raise Exception(f"Alibaba API error: {response.text}")

    def embed(self, text: str) -> List[float]:
        payload = {"model": self.config.model_name, "input": text}

        response = requests.post(
            f"{self.config.base_url}/services/aigc/multimodal-generation/embeddings",
            headers=self.headers,
            json=payload,
            timeout=self.config.timeout,
        )

        if response.status_code == 200:
            result = response.json()
            if "output" in result and "embeddings" in result["output"]:
                return result["output"]["embeddings"][0]["embedding"]
            else:
                raise Exception(f"Alibaba API error: {result}")
        else:
            raise Exception(f"Alibaba API error: {response.text}")

    def batch_chat(self, batch_messages: List[List[Dict[str, str]]]) -> List[str]:
        results = []
        for messages in batch_messages:
            results.append(self.chat(messages))
        return results


class LLMManager:
    """大模型管理器"""

    def __init__(self):
        self.registry = ModelRegistry()
        self.task_queue = LLMTaskQueue()
        self.task_queue.start()
        # 禁用SSL验证（仅用于测试）
        import requests

        # 不再禁用SSL警告,保持安全配置
        self._load_default_models()

    def _load_default_models(self):
        """加载默认模型"""
        # 从环境变量加载配置
        openai_api_key = os.environ.get("OPENAI_API_KEY")
        if openai_api_key:
            # OpenAI GPT-4o
            config = ModelConfig(
                model_name="gpt-4o", api_key=openai_api_key, base_url="https://api.openai.com/v1"
            )
            self.registry.register_model("openai-gpt4o", OpenAIService(config))

            # OpenAI GPT-4o-mini
            config_mini = ModelConfig(
                model_name="gpt-4o-mini",
                api_key=openai_api_key,
                base_url="https://api.openai.com/v1",
            )
            self.registry.register_model("openai-gpt4o-mini", OpenAIService(config_mini))

        # DeepSeek
        deepseek_api_key = os.environ.get("DEEPSEEK_API_KEY")
        if deepseek_api_key:
            config = ModelConfig(
                model_name="deepseek-chat",
                api_key=deepseek_api_key,
                base_url="https://api.deepseek.com/v1",
            )
            self.registry.register_model("deepseek-chat", DeepSeekService(config))

            config_code = ModelConfig(
                model_name="deepseek-coder",
                api_key=deepseek_api_key,
                base_url="https://api.deepseek.com/v1",
            )
            self.registry.register_model("deepseek-coder", DeepSeekService(config_code))

        # 月之暗面 (Moonshot/Kimi)
        moonshot_api_key = os.environ.get("MOONSHOT_API_KEY")
        if moonshot_api_key:
            config = ModelConfig(
                model_name="moonshot-v1-8k",
                api_key=moonshot_api_key,
                base_url="https://api.moonshot.cn",
            )
            self.registry.register_model("moonshot-v1-8k", MoonshotService(config))

            config_32k = ModelConfig(
                model_name="moonshot-v1-32k",
                api_key=moonshot_api_key,
                base_url="https://api.moonshot.cn",
            )
            self.registry.register_model("moonshot-v1-32k", MoonshotService(config_32k))

        # 百度文心一言
        baidu_api_key = os.environ.get("BAIDU_API_KEY")
        baidu_secret_key = os.environ.get("BAIDU_SECRET_KEY")
        if baidu_api_key and baidu_secret_key:
            config = ModelConfig(
                model_name="ernie-bot", api_key=baidu_api_key, base_url=baidu_secret_key
            )
            self.registry.register_model("ernie-bot", BaiduService(config))

        # 阿里通义千问
        alibaba_api_key = os.environ.get("ALIBABA_API_KEY")
        if alibaba_api_key:
            config = ModelConfig(
                model_name="qwen-turbo",
                api_key=alibaba_api_key,
                base_url="https://dashscope.aliyuncs.com",
            )
            self.registry.register_model("qwen-turbo", AlibabaService(config))

            config_plus = ModelConfig(
                model_name="qwen-plus",
                api_key=alibaba_api_key,
                base_url="https://dashscope.aliyuncs.com",
            )
            self.registry.register_model("qwen-plus", AlibabaService(config_plus))

        # 本地Ollama
        try:
            # 添加超时处理，避免Ollama未运行时卡住
            response = requests.get("http://localhost:11434/api/tags", timeout=2)
            if response.status_code == 200:
                # Llama 3
                config = ModelConfig(
                    model_name="llama3", api_key="", base_url="http://localhost:11434"
                )
                self.registry.register_model("ollama-llama3", OllamaService(config))

                # Phi 3
                config_phi = ModelConfig(
                    model_name="phi3", api_key="", base_url="http://localhost:11434"
                )
                self.registry.register_model("ollama-phi3", OllamaService(config_phi))

                # Gemma
                config_gemma = ModelConfig(
                    model_name="gemma", api_key="", base_url="http://localhost:11434"
                )
                self.registry.register_model("ollama-gemma", OllamaService(config_gemma))
        except Exception as e:
            logger.info(f"Ollama服务未运行，跳过本地模型加载: {e}")
            pass

    def get_model(self, model_name: str) -> Optional[LLMService]:
        """获取模型"""
        return self.registry.get_model(model_name)

    def chat(self, model_name: str, messages: List[Dict[str, str]], **kwargs) -> str:
        """对话"""
        model = self.get_model(model_name)
        if not model:
            raise Exception(f"Model {model_name} not found")
        return model.chat(messages, **kwargs)

    def stream_chat(self, model_name: str, messages: List[Dict[str, str]], **kwargs) -> str:
        """流式对话"""
        model = self.get_model(model_name)
        if not model:
            raise Exception(f"Model {model_name} not found")

        # 检查模型是否支持流式输出
        if hasattr(model, "stream_chat"):
            return model.stream_chat(messages, **kwargs)
        else:
            # 回退到普通对话
            return model.chat(messages, **kwargs)

    def embed(self, model_name: str, text: str) -> List[float]:
        """文本嵌入"""
        model = self.get_model(model_name)
        if not model:
            raise Exception(f"Model {model_name} not found")
        return model.embed(text)

    def batch_chat(self, model_name: str, batch_messages: List[List[Dict[str, str]]]) -> List[str]:
        """批量对话"""
        model = self.get_model(model_name)
        if not model:
            raise Exception(f"Model {model_name} not found")
        return model.batch_chat(batch_messages)

    def async_chat(self, model_name: str, messages: List[Dict[str, str]], callback, **kwargs):
        """异步对话"""

        def task():
            try:
                result = self.chat(model_name, messages, **kwargs)
                callback({"success": True, "result": result})
            except Exception as e:
                callback({"success": False, "error": str(e)})

        self.task_queue.add_task(task)

    def list_models(self) -> List[str]:
        """列出所有模型"""
        return self.registry.list_models()

    def generate(
        self, model: str, prompt: str, temperature: float = 0.7, max_tokens: int = 4096
    ) -> str:
        """生成文本（简化接口）"""
        messages = [{"role": "user", "content": prompt}]
        return self.chat(model, messages, temperature=temperature, max_tokens=max_tokens)

    def register_model(self, name: str, config: ModelConfig, model_type: str = "openai"):
        """注册模型"""
        if model_type == "openai":
            service = OpenAIService(config)
        elif model_type == "azure":
            service = AzureOpenAIService(config)
        elif model_type == "ollama":
            service = OllamaService(config)
        else:
            raise Exception(f"Unknown model type: {model_type}")

        self.registry.register_model(name, service)


# 全局大模型管理器实例
llm_manager = LLMManager()
