import json
import asyncio
from typing import AsyncGenerator, Dict, List

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.logger import logger
from app.exceptions import AIServiceException
from app.services.llm.providers.base import (
    LLMService,
    ModelConfig,
    _get_ssl_verify,
)


class AuditWenService(LLMService):

    def __init__(self, config: ModelConfig):
        super().__init__()
        self.config = config
        self.headers = {"Content-Type": "application/json"}
        self._semaphore = asyncio.Semaphore(1)
        self.max_output_tokens = 2000
        self.model_loaded = False
        self.model = None
        self.tokenizer = None
        self.ollama_timeout = 180
        import httpx
        verify = _get_ssl_verify()
        limits = httpx.Limits(max_keepalive_connections=20, max_connections=100)
        self._client = httpx.AsyncClient(verify=verify, timeout=config.timeout, limits=limits)

    async def load_model(self):
        if not self.model_loaded:
            model_name = self.config.model_name
            is_ollama_model = ':' in model_name or model_name.startswith(('qwen', 'llama', 'phi', 'gemma'))

            if is_ollama_model:
                logger.info(f"检测到Ollama模型 {model_name}，将使用Ollama服务")
                self.model_loaded = False
                return

            try:
                from transformers import AutoModelForCausalLM, AutoTokenizer

                def _load():
                    self.tokenizer = AutoTokenizer.from_pretrained(
                        self.config.model_name,
                        trust_remote_code=True
                    )
                    self.model = AutoModelForCausalLM.from_pretrained(
                        self.config.model_name,
                        device_map="auto",
                        trust_remote_code=True
                    ).eval()

                await asyncio.to_thread(_load)
                self.model_loaded = True
                logger.info(f"AuditWen模型加载成功: {self.config.model_name}")
            except Exception as e:
                logger.error(f"模型加载失败: {e}")
                self.model_loaded = False

    async def _local_chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        audit_prompt = {
            "role": "system",
            "content": "你是AuditWen，一个专业的审计大语言模型，基于通义千问微调。你精通审计法规和实务，能够提供专业、准确的审计分析和建议。请根据审计准则和法规要求，提供详细、准确的分析报告。"
        }
        audit_messages = [audit_prompt] + messages

        im_start = '<|im_start|>'
        im_end = '<|im_end|>'
        prompt = f'{im_start}system\n{audit_prompt["content"]}{im_end}'
        for msg in audit_messages[1:]:
            role = msg["role"]
            content = msg["content"]
            prompt += f'\n{im_start}{role}\n{content}{im_end}'
        prompt += f'\n{im_start}assistant\n'

        input_ids = self.tokenizer.encode(prompt, return_tensors="pt").to(self.model.device)
        max_tokens = min(kwargs.get("max_tokens", self.max_output_tokens), self.max_output_tokens)

        def _generate():
            return self.model.generate(
                input_ids,
                max_new_tokens=max_tokens,
                temperature=kwargs.get("temperature", 0.7),
                top_p=0.95
            )

        output = await asyncio.to_thread(_generate)
        response = self.tokenizer.decode(output[0][input_ids.shape[1]:], skip_special_tokens=True)
        return response

    async def _ollama_chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        total_input_tokens = sum(len(json.dumps(msg)) for msg in messages)
        if total_input_tokens > 100000:
            messages = self._truncate_messages(messages)

        max_tokens = min(kwargs.get("max_tokens", self.max_output_tokens), self.max_output_tokens)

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

        response = await self._client.post(
            f"{self.config.base_url}/api/chat",
            json=payload,
            timeout=self.ollama_timeout,
        )

        if response.status_code == 200:
            content = response.json()["message"]["content"]
            if len(content) > max_tokens * 4:
                content = content[:max_tokens * 4] + "..."
            return content
        else:
            raise AIServiceException(f"AuditWen API error (HTTP {response.status_code}): {response.text}")

    async def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        async with self._semaphore:
            try:
                await self.load_model()
                if self.model_loaded:
                    return await self._local_chat(messages, **kwargs)
                else:
                    try:
                        return await self._ollama_chat(messages, **kwargs)
                    except Exception as ollama_error:
                        logger.error(f"Ollama服务不可用: {ollama_error}")
                        raise AIServiceException("AuditWen服务暂时不可用，请确保Ollama服务已启动或模型已正确配置。")
            except Exception as e:
                logger.error(f"模型推理失败: {e}")
                try:
                    return await self._ollama_chat(messages, **kwargs)
                except Exception as ollama_error:
                    logger.error(f"Ollama服务也不可用: {ollama_error}")
                    raise AIServiceException("AuditWen服务暂时不可用，请确保Ollama服务已启动或模型已正确配置。")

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
    async def stream_chat(self, messages: List[Dict[str, str]], **kwargs) -> AsyncGenerator[str, None]:
        async with self._semaphore:
            try:
                await self.load_model()
                if self.model_loaded:
                    async for token in self._local_stream_chat(messages, **kwargs):
                        yield token
                else:
                    async for token in self._ollama_stream_chat(messages, **kwargs):
                        yield token
            except Exception as e:
                logger.error(f"流式对话失败: {e}")
                async for token in self._ollama_stream_chat(messages, **kwargs):
                    yield token

    async def _local_stream_chat(self, messages: List[Dict[str, str]], **kwargs) -> AsyncGenerator[str, None]:
        audit_prompt = {
            "role": "system",
            "content": "你是AuditWen，一个专业的审计大语言模型，基于通义千问微调。你精通审计法规和实务，能够提供专业、准确的审计分析和建议。请根据审计准则和法规要求，提供详细、准确的分析报告。"
        }
        audit_messages = [audit_prompt] + messages

        im_start = '<|im_start|>'
        im_end = '<|im_end|>'
        prompt = f'{im_start}system\n{audit_prompt["content"]}{im_end}'
        for msg in audit_messages[1:]:
            role = msg["role"]
            content = msg["content"]
            prompt += f'\n{im_start}{role}\n{content}{im_end}'
        prompt += f'\n{im_start}assistant\n'

        input_ids = self.tokenizer.encode(prompt, return_tensors="pt").to(self.model.device)
        max_tokens = min(kwargs.get("max_tokens", self.max_output_tokens), self.max_output_tokens)
        max_chars = max_tokens * 4

        full_response = ""

        def _generate():
            return self.model.generate(
                input_ids,
                max_new_tokens=max_tokens,
                temperature=kwargs.get("temperature", 0.7),
                top_p=0.95,
                streamer=None
            )

        output = await asyncio.to_thread(_generate)
        response = self.tokenizer.decode(output[0][input_ids.shape[1]:], skip_special_tokens=True)
        if len(response) > len(full_response):
            new_text = response[len(full_response):]
            full_response += new_text
            yield new_text
            if len(full_response) > max_chars:
                yield "..."
                return

    async def _ollama_stream_chat(self, messages: List[Dict[str, str]], **kwargs) -> AsyncGenerator[str, None]:
        total_input_tokens = sum(len(json.dumps(msg)) for msg in messages)
        if total_input_tokens > 100000:
            messages = self._truncate_messages(messages)

        max_tokens = min(kwargs.get("max_tokens", self.max_output_tokens), self.max_output_tokens)
        max_chars = max_tokens * 4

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

        timeout = kwargs.get("timeout", self.config.timeout)
        async with self._client.stream("POST", f"{self.config.base_url}/api/chat", json=payload, timeout=timeout) as response:
                if response.status_code != 200:
                    error_body = await response.aread()
                    raise AIServiceException(f"AuditWen API error (HTTP {response.status_code}): {error_body.decode()}")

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
                            logger.debug("AuditWen stream: skipping non-JSON line")
                        except Exception as e:
                            logger.error(f"处理AuditWen流式响应时出错: {e}")

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    async def embed(self, text: str) -> List[float]:
        async with self._semaphore:
            try:
                await self.load_model()
                if self.model_loaded:
                    return await self._local_embed(text)
                else:
                    return await self._ollama_embed(text)
            except Exception as e:
                logger.error(f"嵌入失败: {e}")
                return await self._ollama_embed(text)

    async def _local_embed(self, text: str) -> List[float]:
        max_text_length = 10000
        if len(text) > max_text_length:
            text = text[:max_text_length] + "..."

        if hasattr(self.model, "embed"):
            def _embed():
                return self.model.embed(text)

            embedding = await asyncio.to_thread(_embed)
        else:
            return await self._ollama_embed(text)

        if isinstance(embedding, list) and all(isinstance(x, (int, float)) for x in embedding):
            return embedding
        else:
            raise AIServiceException("Invalid embedding format from AuditWen")

    async def _ollama_embed(self, text: str) -> List[float]:
        max_text_length = 10000
        if len(text) > max_text_length:
            text = text[:max_text_length] + "..."

        payload = {"model": self.config.model_name, "prompt": text}

        response = await self._client.post(
            f"{self.config.base_url}/api/embeddings",
            json=payload,
        )

        if response.status_code == 200:
            embedding = response.json()["embedding"]
            if isinstance(embedding, list) and all(isinstance(x, (int, float)) for x in embedding):
                return embedding
            else:
                raise AIServiceException("Invalid embedding format from AuditWen/Ollama")
        else:
            raise AIServiceException(f"AuditWen API error (HTTP {response.status_code}): {response.text}")
