import json
import os
import queue
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Union

import requests
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.logger import logger
from app.core.container import injectable

SSL_VERIFY = os.environ.get("SSL_VERIFY", "true").lower() != "false"


@dataclass
class ModelConfig:
    """模型配置"""

    model_name: str
    api_key: str
    base_url: str
    max_tokens: int = 4096
    temperature: float = 0.7
    timeout: int = 60


@injectable()
class LLMService(ABC):
    """大模型服务抽象基类"""

    @abstractmethod
    def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """对话接口"""
        pass

    def stream_chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """流式对话接口"""
        # 默认实现，使用普通对话
        return self.chat(messages, **kwargs)

    @abstractmethod
    def embed(self, text: str) -> List[float]:
        """文本嵌入接口"""
        pass

    def batch_chat(self, batch_messages: List[List[Dict[str, str]]]) -> List[str]:
        """批量对话接口"""
        # 默认实现，逐个处理
        results = []
        for messages in batch_messages:
            results.append(self.chat(messages))
        return results


class OpenAIService(LLMService):
    """OpenAI服务"""

    def __init__(self, config: ModelConfig):
        self.config = config
        self.headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config.api_key}",
        }

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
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
            full_response = ""
            for chunk in response.iter_lines():
                if chunk:
                    chunk_str = chunk.decode("utf-8")
                    if chunk_str.startswith("data: "):
                        chunk_data = chunk_str[6:]
                        if chunk_data == "[DONE]":
                            break
                        try:
                            chunk_json = json.loads(chunk_data)
                            if "choices" in chunk_json:
                                delta = chunk_json["choices"][0]["delta"]
                                if "content" in delta:
                                    full_response += delta["content"]
                        except json.JSONDecodeError:
                            # 忽略JSON解析错误，继续处理
                            pass
                        except Exception as e:
                            logger.error(f"处理流式响应时出错: {e}")
            return full_response
        else:
            raise Exception(f"OpenAI API error: {response.text}")

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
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




class AzureOpenAIService(LLMService):
    """Azure OpenAI服务"""

    def __init__(self, config: ModelConfig):
        self.config = config
        self.headers = {"Content-Type": "application/json", "api-key": config.api_key}

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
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

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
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




class OllamaService(LLMService):
    """Ollama本地模型服务"""

    def __init__(self, config: ModelConfig):
        self.config = config
        self.headers = {"Content-Type": "application/json"}
        self.semaphore = threading.Semaphore(10)
        self.lock = threading.RLock()
        self.max_output_tokens = 2000  # 限制最大输出token数

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        with self.semaphore:  # 确保同一时间只有一个请求
            # 限制输入消息大小
            total_input_tokens = sum(len(json.dumps(msg)) for msg in messages)
            if total_input_tokens > 100000:  # 限制输入大小
                # 截断长消息
                messages = self._truncate_messages(messages)

            # 限制输出token数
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

            response = requests.post(
                f"{self.config.base_url}/api/chat",
                headers=self.headers,
                json=payload,
                timeout=self.config.timeout,
            )

            if response.status_code == 200:
                content = response.json()["message"]["content"]
                # 限制输出大小，防止内存溢出
                if len(content) > max_tokens * 4:  # 粗略估算，1 token约4个字符
                    content = content[:max_tokens * 4] + "..."
                return content
            else:
                raise Exception(f"Ollama API error: {response.text}")

    def _truncate_messages(self, messages: List[Dict[str, str]]) -> List[Dict[str, str]]:
        """截断长消息，防止内存溢出"""
        truncated = []
        total_size = 0
        max_size = 80000  # 限制总输入大小

        for msg in messages:
            if "content" in msg:
                content = msg["content"]
                if total_size + len(content) > max_size:
                    # 截断当前消息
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
    def stream_chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """流式对话"""
        with self.semaphore:  # 确保同一时间只有一个请求
            # 限制输入消息大小
            total_input_tokens = sum(len(json.dumps(msg)) for msg in messages)
            if total_input_tokens > 100000:  # 限制输入大小
                # 截断长消息
                messages = self._truncate_messages(messages)

            # 限制输出token数
            max_tokens = min(kwargs.get("max_tokens", self.max_output_tokens), self.max_output_tokens)
            max_chars = max_tokens * 4  # 粗略估算，1 token约4个字符
            
            payload = {
                "model": self.config.model_name, 
                "messages": messages, 
                "stream": True,
                "options": {
                    "max_tokens": max_tokens,
                    "temperature": kwargs.get("temperature", 0.7)
                }
            }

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
                                content_chunk = chunk_json["message"]["content"]
                                # 检查总长度，防止内存溢出
                                if len(full_response) + len(content_chunk) > max_chars:
                                    # 截断并结束
                                    remaining = max_chars - len(full_response)
                                    full_response += content_chunk[:remaining] + "..."
                                    break
                                full_response += content_chunk
                        except json.JSONDecodeError:
                            # 忽略JSON解析错误，继续处理
                            pass
                        except Exception as e:
                            logger.error(f"处理Ollama流式响应时出错: {e}")
            else:
                raise Exception(f"Ollama API error: {response.text}")
            return full_response

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    def embed(self, text: str) -> List[float]:
        with self.lock:  # 确保同一时间只有一个请求
            # 限制输入文本大小，防止内存溢出
            max_text_length = 10000  # 限制输入文本长度
            if len(text) > max_text_length:
                text = text[:max_text_length] + "..."

            payload = {"model": self.config.model_name, "prompt": text}

            response = requests.post(
                f"{self.config.base_url}/api/embeddings",
                headers=self.headers,
                json=payload,
                timeout=self.config.timeout,
            )

            if response.status_code == 200:
                embedding = response.json()["embedding"]
                # 确保embedding是有效的浮点数列表
                if isinstance(embedding, list) and all(isinstance(x, (int, float)) for x in embedding):
                    return embedding
                else:
                    raise Exception("Invalid embedding format")
            else:
                raise Exception(f"Ollama API error: {response.text}")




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
        self._shutdown_sentinel = object()

    def start(self):
        """启动工作线程"""
        self.running = True
        for i in range(self.max_workers):
            worker = threading.Thread(target=self._worker, daemon=True)
            worker.start()
            self.workers.append(worker)

    def stop(self, timeout: float = 2.0):
        """停止工作线程"""
        self.running = False
        for _ in self.workers:
            self.queue.put(self._shutdown_sentinel)
        for worker in self.workers:
            worker.join(timeout=timeout)
        self.workers.clear()

    def _worker(self):
        """工作线程"""
        while self.running:
            try:
                task = self.queue.get(timeout=1)
                if task is self._shutdown_sentinel:
                    break
                try:
                    task()
                finally:
                    self.queue.task_done()
            except queue.Empty:
                continue
            except Exception:
                continue

    def add_task(self, task):
        """添加任务"""
        if self.running:
            self.queue.put(task)


class DeepSeekService(LLMService):
    """DeepSeek大模型服务"""

    def __init__(self, config: ModelConfig):
        self.config = config
        self.headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config.api_key}",
        }

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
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
            verify=SSL_VERIFY,
        )

        if response.status_code == 200:
            return response.json()["choices"][0]["message"]["content"]
        else:
            raise Exception(f"DeepSeek API error: {response.text}")

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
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
            verify=SSL_VERIFY,
        )

        if response.status_code == 200:
            full_response = ""
            for chunk in response.iter_lines():
                if chunk:
                    chunk_str = chunk.decode("utf-8")
                    if chunk_str.startswith("data: "):
                        chunk_data = chunk_str[6:]
                        if chunk_data == "[DONE]":
                            break
                        try:
                            chunk_json = json.loads(chunk_data)
                            if "choices" in chunk_json:
                                delta = chunk_json["choices"][0]["delta"]
                                if "content" in delta:
                                    full_response += delta["content"]
                        except json.JSONDecodeError:
                            # 忽略JSON解析错误，继续处理
                            pass
                        except Exception as e:
                            logger.error(f"处理流式响应时出错: {e}")
            return full_response
        else:
            raise Exception(f"DeepSeek API error: {response.text}")

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    def embed(self, text: str) -> List[float]:
        payload = {"model": "deepseek-embed", "input": text}

        response = requests.post(
            f"{self.config.base_url}/embeddings",
            headers=self.headers,
            json=payload,
            timeout=self.config.timeout,
            verify=SSL_VERIFY,
        )

        if response.status_code == 200:
            return response.json()["data"][0]["embedding"]
        else:
            raise Exception(f"DeepSeek API error: {response.text}")




class MoonshotService(LLMService):
    """月之暗面(Moonshot)大模型服务 - Kimi"""

    def __init__(self, config: ModelConfig):
        self.config = config
        self.headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config.api_key}",
        }

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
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

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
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
            full_response = ""
            for chunk in response.iter_lines():
                if chunk:
                    chunk_str = chunk.decode("utf-8")
                    if chunk_str.startswith("data: "):
                        chunk_data = chunk_str[6:]
                        if chunk_data == "[DONE]":
                            break
                        try:
                            chunk_json = json.loads(chunk_data)
                            if "choices" in chunk_json:
                                delta = chunk_json["choices"][0]["delta"]
                                if "content" in delta:
                                    full_response += delta["content"]
                        except json.JSONDecodeError:
                            # 忽略JSON解析错误，继续处理
                            pass
                        except Exception as e:
                            logger.error(f"处理流式响应时出错: {e}")
            return full_response
        else:
            raise Exception(f"Moonshot API error: {response.text}")

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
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
            logger.error(f"百度 token 刷新失败: {e}")

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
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

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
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




class AlibabaService(LLMService):
    """阿里通义千问大模型服务"""

    def __init__(self, config: ModelConfig):
        self.config = config
        self.headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config.api_key}",
        }

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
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

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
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


class AuditWenService(LLMService):
    """AuditWen审计大语言模型服务"""

    def __init__(self, config: ModelConfig):
        super().__init__()
        self.config = config
        self.headers = {"Content-Type": "application/json"}
        self.lock = threading.RLock()  # 添加锁以控制并发
        self.max_output_tokens = 2000  # 限制最大输出token数
        self.model_loaded = False
        self.model = None
        self.tokenizer = None
        # Ollama需要更长的超时时间
        self.ollama_timeout = 180

    def load_model(self):
        """延迟加载模型"""
        if not self.model_loaded:
            # 检查是否是Ollama模型（模型名包含:或以qwen/llama等开头）
            model_name = self.config.model_name
            is_ollama_model = ':' in model_name or model_name.startswith(('qwen', 'llama', 'phi', 'gemma'))
            
            if is_ollama_model:
                # 直接使用Ollama，不尝试加载本地模型
                logger.info(f"检测到Ollama模型 {model_name}，将使用Ollama服务")
                self.model_loaded = False
                return
            
            try:
                from transformers import AutoModelForCausalLM, AutoTokenizer
                self.tokenizer = AutoTokenizer.from_pretrained(
                    self.config.model_name,
                    trust_remote_code=True
                )
                self.model = AutoModelForCausalLM.from_pretrained(
                    self.config.model_name,
                    device_map="auto",
                    trust_remote_code=True
                ).eval()
                self.model_loaded = True
                logger.info(f"AuditWen模型加载成功: {self.config.model_name}")
            except Exception as e:
                logger.error(f"模型加载失败: {e}")
                # 降级到Ollama
                self.model_loaded = False

    def _local_chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """使用本地模型进行推理"""
        # 为AuditWen添加审计专业提示
        audit_prompt = {
            "role": "system",
            "content": "你是AuditWen，一个专业的审计大语言模型，基于通义千问微调。你精通审计法规和实务，能够提供专业、准确的审计分析和建议。请根据审计准则和法规要求，提供详细、准确的分析报告。"
        }
        audit_messages = [audit_prompt] + messages

        # 构建prompt
        im_start = '<|im_start|>'
        im_end = '<|im_end|>'
        prompt = f'{im_start}system\n{audit_prompt["content"]}{im_end}'
        for msg in audit_messages[1:]:
            role = msg["role"]
            content = msg["content"]
            prompt += f'\n{im_start}{role}\n{content}{im_end}'
        prompt += f'\n{im_start}assistant\n'

        # 生成响应
        input_ids = self.tokenizer.encode(prompt, return_tensors="pt").to(self.model.device)
        max_tokens = min(kwargs.get("max_tokens", self.max_output_tokens), self.max_output_tokens)
        output = self.model.generate(
            input_ids,
            max_new_tokens=max_tokens,
            temperature=kwargs.get("temperature", 0.7),
            top_p=0.95
        )
        response = self.tokenizer.decode(output[0][input_ids.shape[1]:], skip_special_tokens=True)
        return response

    def _ollama_chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """使用Ollama进行推理"""
        # 限制输入消息大小
        total_input_tokens = sum(len(json.dumps(msg)) for msg in messages)
        if total_input_tokens > 100000:  # 限制输入大小
            # 截断长消息
            messages = self._truncate_messages(messages)

        # 限制输出token数
        max_tokens = min(kwargs.get("max_tokens", self.max_output_tokens), self.max_output_tokens)
        
        # 为AuditWen添加审计专业提示
        audit_prompt = {
            "role": "system",
            "content": "你是AuditWen，一个专业的审计大语言模型，基于通义千问微调。你精通审计法规和实务，能够提供专业、准确的审计分析和建议。请根据审计准则和法规要求，提供详细、准确的分析报告。"
        }
        audit_messages = [audit_prompt] + messages
        
        payload = {
            "model": self.config.model_name, 
            "messages": audit_messages, 
            "stream": False,
            "options": {
                "max_tokens": max_tokens,
                "temperature": kwargs.get("temperature", 0.7)
            }
        }

        response = requests.post(
            f"{self.config.base_url}/api/chat",
            headers=self.headers,
            json=payload,
            timeout=self.ollama_timeout,  # 使用更长的超时时间
        )

        if response.status_code == 200:
            content = response.json()["message"]["content"]
            # 限制输出大小，防止内存溢出
            if len(content) > max_tokens * 4:  # 粗略估算，1 token约4个字符
                content = content[:max_tokens * 4] + "..."
            return content
        else:
            raise Exception(f"AuditWen API error: {response.text}")

    def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        with self.lock:
            try:
                self.load_model()
                if self.model_loaded:
                    return self._local_chat(messages, **kwargs)
                else:
                    try:
                        return self._ollama_chat(messages, **kwargs)
                    except Exception as ollama_error:
                        logger.error(f"Ollama服务不可用: {ollama_error}")
                        return "AuditWen服务暂时不可用，请确保Ollama服务已启动或模型已正确配置。"
            except Exception as e:
                logger.error(f"模型推理失败: {e}")
                try:
                    return self._ollama_chat(messages, **kwargs)
                except Exception as ollama_error:
                    logger.error(f"Ollama服务也不可用: {ollama_error}")
                    return "AuditWen服务暂时不可用，请确保Ollama服务已启动或模型已正确配置。"

    def _truncate_messages(self, messages: List[Dict[str, str]]) -> List[Dict[str, str]]:
        """截断长消息，防止内存溢出"""
        truncated = []
        total_size = 0
        max_size = 80000  # 限制总输入大小

        for msg in messages:
            if "content" in msg:
                content = msg["content"]
                if total_size + len(content) > max_size:
                    # 截断当前消息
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
    def stream_chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """流式对话"""
        with self.lock:  # 确保同一时间只有一个请求
            try:
                self.load_model()
                if self.model_loaded:
                    # 使用本地模型流式响应
                    return self._local_stream_chat(messages, **kwargs)
                else:
                    # 使用Ollama流式响应
                    return self._ollama_stream_chat(messages, **kwargs)
            except Exception as e:
                logger.error(f"流式对话失败: {e}")
                # 降级到Ollama
                return self._ollama_stream_chat(messages, **kwargs)

    def _local_stream_chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """使用本地模型进行流式推理"""
        # 为AuditWen添加审计专业提示
        audit_prompt = {
            "role": "system",
            "content": "你是AuditWen，一个专业的审计大语言模型，基于通义千问微调。你精通审计法规和实务，能够提供专业、准确的审计分析和建议。请根据审计准则和法规要求，提供详细、准确的分析报告。"
        }
        audit_messages = [audit_prompt] + messages

        # 构建prompt
        im_start = '<|im_start|>'
        im_end = '<|im_end|>'
        prompt = f'{im_start}system\n{audit_prompt["content"]}{im_end}'
        for msg in audit_messages[1:]:
            role = msg["role"]
            content = msg["content"]
            prompt += f'\n{im_start}{role}\n{content}{im_end}'
        prompt += f'\n{im_start}assistant\n'

        # 生成响应
        input_ids = self.tokenizer.encode(prompt, return_tensors="pt").to(self.model.device)
        max_tokens = min(kwargs.get("max_tokens", self.max_output_tokens), self.max_output_tokens)
        max_chars = max_tokens * 4  # 粗略估算，1 token约4个字符

        full_response = ""
        for output in self.model.generate(
            input_ids,
            max_new_tokens=max_tokens,
            temperature=kwargs.get("temperature", 0.7),
            top_p=0.95,
            streamer=None  # 简化实现，实际应该使用streamer
        ):
            response = self.tokenizer.decode(output[input_ids.shape[1]:], skip_special_tokens=True)
            if len(response) > len(full_response):
                new_text = response[len(full_response):]
                full_response += new_text
                # 检查总长度，防止内存溢出
                if len(full_response) > max_chars:
                    # 截断并结束
                    remaining = max_chars - len(full_response)
                    full_response = full_response[:max_chars] + "..."
                    break
        return full_response

    def _ollama_stream_chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """使用Ollama进行流式推理"""
        # 限制输入消息大小
        total_input_tokens = sum(len(json.dumps(msg)) for msg in messages)
        if total_input_tokens > 100000:  # 限制输入大小
            # 截断长消息
            messages = self._truncate_messages(messages)

        # 限制输出token数
        max_tokens = min(kwargs.get("max_tokens", self.max_output_tokens), self.max_output_tokens)
        max_chars = max_tokens * 4  # 粗略估算，1 token约4个字符
        
        # 为AuditWen添加审计专业提示
        audit_prompt = {
            "role": "system",
            "content": "你是AuditWen，一个专业的审计大语言模型，基于通义千问微调。你精通审计法规和实务，能够提供专业、准确的审计分析和建议。请根据审计准则和法规要求，提供详细、准确的分析报告。"
        }
        audit_messages = [audit_prompt] + messages
        
        payload = {
            "model": self.config.model_name, 
            "messages": audit_messages, 
            "stream": True,
            "options": {
                "max_tokens": max_tokens,
                "temperature": kwargs.get("temperature", 0.7)
            }
        }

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
                            content_chunk = chunk_json["message"]["content"]
                            # 检查总长度，防止内存溢出
                            if len(full_response) + len(content_chunk) > max_chars:
                                # 截断并结束
                                remaining = max_chars - len(full_response)
                                full_response += content_chunk[:remaining] + "..."
                                break
                            full_response += content_chunk
                    except json.JSONDecodeError:
                        # 忽略JSON解析错误，继续处理
                        pass
                    except Exception as e:
                        logger.error(f"处理AuditWen流式响应时出错: {e}")
        else:
            raise Exception(f"AuditWen API error: {response.text}")
        return full_response

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    def embed(self, text: str) -> List[float]:
        with self.lock:  # 确保同一时间只有一个请求
            try:
                self.load_model()
                if self.model_loaded:
                    # 使用本地模型进行嵌入
                    return self._local_embed(text)
                else:
                    # 使用Ollama进行嵌入
                    return self._ollama_embed(text)
            except Exception as e:
                logger.error(f"嵌入失败: {e}")
                # 降级到Ollama
                return self._ollama_embed(text)

    def _local_embed(self, text: str) -> List[float]:
        """使用本地模型进行文本嵌入"""
        # 限制输入文本大小，防止内存溢出
        max_text_length = 10000  # 限制输入文本长度
        if len(text) > max_text_length:
            text = text[:max_text_length] + "..."

        # 使用模型的嵌入功能
        if hasattr(self.model, "embed"):
            embedding = self.model.embed(text)
        else:
            # 降级到Ollama
            return self._ollama_embed(text)

        # 确保embedding是有效的浮点数列表
        if isinstance(embedding, list) and all(isinstance(x, (int, float)) for x in embedding):
            return embedding
        else:
            raise Exception("Invalid embedding format")

    def _ollama_embed(self, text: str) -> List[float]:
        """使用Ollama进行文本嵌入"""
        # 限制输入文本大小，防止内存溢出
        max_text_length = 10000  # 限制输入文本长度
        if len(text) > max_text_length:
            text = text[:max_text_length] + "..."

        payload = {"model": self.config.model_name, "prompt": text}

        response = requests.post(
            f"{self.config.base_url}/api/embeddings",
            headers=self.headers,
            json=payload,
            timeout=self.config.timeout,
        )

        if response.status_code == 200:
            embedding = response.json()["embedding"]
            # 确保embedding是有效的浮点数列表
            if isinstance(embedding, list) and all(isinstance(x, (int, float)) for x in embedding):
                return embedding
            else:
                raise Exception("Invalid embedding format")
        else:
            raise Exception(f"AuditWen API error: {response.text}")


class MockLLMService(LLMService):
    """Mock LLM服务 - 降级方案"""

    def __init__(self, config: Optional[ModelConfig] = None):
        self.config = config or ModelConfig(
            model_name="mock-model", api_key="", base_url=""
        )
        logger.warning("使用Mock LLM服务 - 功能受限")

    def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """模拟对话响应"""
        # 提取用户问题
        user_message = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                user_message = msg.get("content", "")
                break

        # 返回友好的提示信息
        return (
            "抱歉，AI服务暂时不可用。\n\n"
            "可能的原因：\n"
            "1. Ollama服务未启动 - 请运行 'ollama serve'\n"
            "2. 未安装模型 - 请运行 'ollama pull qwen3:8b'\n"
            "3. 云端API未配置 - 请在.env文件中配置API密钥\n\n"
            f"您的问题：{user_message[:100]}...\n\n"
            "请联系管理员或查看系统日志获取更多信息。"
        )

    def stream_chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """模拟流式对话"""
        return self.chat(messages, **kwargs)

    def embed(self, text: str) -> List[float]:
        """模拟文本嵌入 - 返回零向量"""
        # 返回一个固定维度的零向量（768维，常见embedding大小）
        return [0.0] * 768


class LLMManager:
    """大模型管理器"""

    def __init__(self):
        self.registry = ModelRegistry()
        self.task_queue = LLMTaskQueue()
        self.task_queue.start()
        self.models_loaded = False
        self._cache = None
        self._cache_enabled = os.environ.get("LLM_CACHE_ENABLED", "true").lower() == "true"

    def _get_cache(self):
        """获取缓存实例"""
        if self._cache is None:
            try:
                from app.services.ai_cache import ai_response_cache
                self._cache = ai_response_cache
            except ImportError:
                self._cache = None
        return self._cache

    def chat(self, model_name: str, messages: List[Dict[str, str]], **kwargs) -> str:
        """对话（带缓存）"""
        cache = self._get_cache()
        use_cache = kwargs.pop("use_cache", self._cache_enabled)

        if cache and use_cache:
            cached_response = cache.get(model_name, messages)
            if cached_response:
                logger.debug(f"LLM缓存命中: {model_name}")
                return cached_response

        model = self.get_model(model_name)
        if not model:
            raise Exception(f"Model {model_name} not found")

        start_time = time.time()
        response = model.chat(messages, **kwargs)
        elapsed = time.time() - start_time

        if elapsed > 1.0:
            logger.info(f"LLM响应时间较长 ({elapsed:.2f}秒): {model_name}")

        if cache and use_cache and response:
            cache.set(model_name, messages, response)

        return response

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
        ollama_host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
        ollama_available = False

        # 检查Ollama服务是否可用
        try:
            response = requests.get(f"{ollama_host}/api/tags", timeout=5)
            if response.status_code == 200:
                ollama_available = True
                models = response.json().get("models", [])
                model_names = [m.get("name", "") for m in models]
                logger.info(f"Ollama服务可用，已安装模型: {model_names}")
        except Exception as e:
            logger.warning(f"Ollama服务不可用: {e}")

        # 注册AuditWen模型（无论Ollama是否运行）
        config_auditwen = ModelConfig(
            model_name="qwen3:8b", api_key="", base_url=ollama_host
        )
        self.registry.register_model("auditwen", AuditWenService(config_auditwen))

        if ollama_available:
            try:
                # Qwen3 8B - 优先注册（中文能力最强）
                config_qwen = ModelConfig(
                    model_name="qwen3:8b", api_key="", base_url=ollama_host
                )
                self.registry.register_model("ollama-qwen3-8b", OllamaService(config_qwen))

                # Llama 3
                config = ModelConfig(
                    model_name="llama3", api_key="", base_url=ollama_host
                )
                self.registry.register_model("ollama-llama3", OllamaService(config))

                # Phi 3
                config_phi = ModelConfig(
                    model_name="phi3", api_key="", base_url=ollama_host
                )
                self.registry.register_model("ollama-phi3", OllamaService(config_phi))

                # Gemma
                config_gemma = ModelConfig(
                    model_name="gemma", api_key="", base_url=ollama_host
                )
                self.registry.register_model("ollama-gemma", OllamaService(config_gemma))

                logger.info(f"Ollama服务已连接，已注册模型: {self.list_models()}")
            except Exception as e:
                logger.error(f"Ollama模型注册失败: {e}")
                ollama_available = False

        # 如果没有任何可用模型，注册Mock服务作为降级方案
        if not ollama_available and not openai_api_key and not deepseek_api_key and not moonshot_api_key:
            logger.warning("没有可用的LLM服务，启用Mock服务作为降级方案")
            self.registry.register_model("mock", MockLLMService())
            # 设置默认模型为mock
            if not os.environ.get("DEFAULT_LLM_MODEL"):
                os.environ["DEFAULT_LLM_MODEL"] = "mock"
        else:
            # 设置默认模型为Ollama Qwen3（优先）或其他可用模型
            if ollama_available and not os.environ.get("DEFAULT_LLM_MODEL"):
                os.environ["DEFAULT_LLM_MODEL"] = "ollama-qwen3-8b"
                logger.info("已设置默认模型为: ollama-qwen3-8b")
            logger.info(f"LLM服务已就绪，可用模型: {self.list_models()}")

    def get_model(self, model_name: str) -> Optional[LLMService]:
        """获取模型"""
        # 延迟加载模型
        if not self.models_loaded:
            self._load_default_models()
            self.models_loaded = True
        return self.registry.get_model(model_name)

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
        # 延迟加载模型
        if not self.models_loaded:
            self._load_default_models()
            self.models_loaded = True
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
        elif model_type == "auditwen":
            service = AuditWenService(config)
        else:
            raise Exception(f"Unknown model type: {model_type}")

        self.registry.register_model(name, service)


# 全局大模型管理器实例
llm_manager = LLMManager()
