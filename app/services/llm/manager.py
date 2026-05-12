import asyncio
import concurrent.futures
import os
import queue
import threading
import time
from typing import Dict, List, Optional, AsyncGenerator

import httpx

from app.core.logger import logger
from app.core.secret_manager import get_secret_manager
from app.exceptions import AIServiceException
from app.services.llm.providers import (
    AuditWenService,
    AlibabaService,
    AzureOpenAIService,
    BaiduService,
    DeepSeekService,
    MockLLMService,
    ModelConfig,
    OllamaService,
    OpenAIService,
    _get_ssl_verify,
)
from app.services.llm.providers.base import LLMService
from app.services.llm.provider_health_tracker import provider_health_tracker


class ModelRegistry:

    def __init__(self):
        self.models = {}
        self.lock = threading.RLock()

    def register_model(self, name: str, service: LLMService):
        with self.lock:
            self.models[name] = service

    def get_model(self, name: str) -> LLMService:
        with self.lock:
            return self.models.get(name)

    def list_models(self) -> List[str]:
        with self.lock:
            return list(self.models.keys())


class LLMTaskQueue:

    def __init__(self, max_workers: int = 4):
        self.queue = queue.Queue()
        self.workers = []
        self.max_workers = max_workers
        self.running = False
        self._shutdown_sentinel = object()

    def start(self):
        self.running = True
        for i in range(self.max_workers):
            worker = threading.Thread(target=self._worker, daemon=True)
            worker.start()
            self.workers.append(worker)

    def stop(self, timeout: float = 2.0):
        self.running = False
        for _ in self.workers:
            self.queue.put(self._shutdown_sentinel)
        for worker in self.workers:
            worker.join(timeout=timeout)
        self.workers.clear()

    def _worker(self):
        while self.running:
            try:
                task = self.queue.get(timeout=1)
                if task is self._shutdown_sentinel:
                    break
                try:
                    task()
                except Exception as e:
                    logger.error(f"LLM任务队列工作线程执行失败: {e}", exc_info=True)
                finally:
                    self.queue.task_done()
            except queue.Empty as exc:
                logger.warning(f"[services.llm.manager] Silent Attribute(value=Name(id='queue', ctx=Load()), attr='Empty', ctx=Load()): {exc}", exc_info=True)
                continue
            except Exception as e:
                logger.error(f"LLM任务队列工作线程异常: {e}", exc_info=True)

    def add_task(self, task):
        if self.running:
            self.queue.put(task)


class LLMManager:

    def __init__(self):
        self.registry = ModelRegistry()
        self.task_queue = LLMTaskQueue()
        self.task_queue.start()
        self.models_loaded = False
        self._cache = None
        self._cache_enabled = settings.CACHE_ENABLED
        self._fallback_order: List[str] = []
        from app.core.settings import settings as _s
        self._primary_timeout = _s.LLM_PRIMARY_TIMEOUT
        self._fallback_timeout = _s.LLM_FALLBACK_TIMEOUT

    def _get_cache(self):
        if self._cache is None:
            try:
                from app.services.ai_cache import ai_response_cache
                self._cache = ai_response_cache
            except ImportError:
                self._cache = None
        return self._cache

    def _get_fallback_models(self, primary_model: str) -> List[str]:
        from app.core.settings import settings
        fallback_str = settings.LLM_FALLBACK_PROVIDERS
        fallbacks = [f.strip() for f in fallback_str.split(",") if f.strip()]
        return [f for f in fallbacks if f != primary_model]

    async def chat(self, model_name: str, messages: List[Dict[str, str]], **kwargs) -> str:
        cache = self._get_cache()
        use_cache = kwargs.pop("use_cache", self._cache_enabled)
        temperature = kwargs.get("temperature", 0.7)
        max_tokens = kwargs.get("max_tokens", 1000)

        if cache and use_cache:
            cached_response = cache.get(model_name, messages, temperature, max_tokens)
            if cached_response:
                logger.debug(f"LLM缓存命中: {model_name}")
                return cached_response

        model = self.get_model(model_name)
        if not model:
            raise AIServiceException(f"Model {model_name} not found")

        start_time = time.time()
        try:
            response = await asyncio.wait_for(
                model.chat(messages, **kwargs), timeout=self._primary_timeout
            )
            elapsed = time.time() - start_time
            provider_health_tracker.record(model_name, True, elapsed)
        except asyncio.TimeoutError:
            elapsed = time.time() - start_time
            provider_health_tracker.record(model_name, False, elapsed)
            logger.warning(f"主提供者 {model_name} 超时 ({elapsed:.2f}秒)，开始降级")
            response = await self._fallback_chat(model_name, messages, kwargs, cache, use_cache, temperature, max_tokens)
            return response
        except Exception as primary_error:
            elapsed = time.time() - start_time
            provider_health_tracker.record(model_name, False, elapsed)
            logger.warning(
                f"主提供者 {model_name} 调用失败 ({elapsed:.2f}秒): {primary_error}"
            )
            response = await self._fallback_chat(model_name, messages, kwargs, cache, use_cache, temperature, max_tokens)
            return response

        if elapsed > 1.0:
            logger.info(f"LLM响应时间较长 ({elapsed:.2f}秒): {model_name}")

        if cache and use_cache and response:
            cache.set(model_name, messages, response, temperature, max_tokens)

        return response

    async def _fallback_chat(
        self,
        primary_model: str,
        messages: List[Dict[str, str]],
        kwargs: dict,
        cache,
        use_cache: bool,
        temperature: float,
        max_tokens: int,
    ) -> str:
        fallback_names = self._get_fallback_models(primary_model)
        healthy_fallbacks = provider_health_tracker.get_healthy_providers(fallback_names)

        for fallback_name in healthy_fallbacks:
            fallback_model = self.get_model(fallback_name)
            if fallback_model is None:
                continue
            try:
                logger.warning(f"尝试降级到 {fallback_name}...")
                fb_start = time.time()
                response = await asyncio.wait_for(
                    fallback_model.chat(messages, **kwargs), timeout=self._fallback_timeout
                )
                fb_elapsed = time.time() - fb_start
                provider_health_tracker.record(fallback_name, True, fb_elapsed)
                logger.warning(f"降级到 {fallback_name} 成功")
                if cache and use_cache and response:
                    cache.set(primary_model, messages, response, temperature, max_tokens)
                return response
            except asyncio.TimeoutError:
                provider_health_tracker.record(fallback_name, False, time.time() - fb_start)
                logger.warning(f"降级到 {fallback_name} 超时")
                continue
            except Exception as fb_error:
                provider_health_tracker.record(fallback_name, False, time.time() - fb_start)
                logger.warning(f"降级到 {fallback_name} 也失败: {fb_error}")
                continue

        all_models = self.registry.list_models()
        non_mock = [m for m in all_models if m != "mock" and m != primary_model and m not in fallback_names]
        for alt_name in non_mock:
            alt_model = self.get_model(alt_name)
            if alt_model and not provider_health_tracker.is_demoted(alt_name):
                try:
                    logger.warning(f"尝试备选模型 {alt_name}...")
                    alt_start = time.time()
                    response = await asyncio.wait_for(
                        alt_model.chat(messages, **kwargs), timeout=self._fallback_timeout
                    )
                    alt_elapsed = time.time() - alt_start
                    provider_health_tracker.record(alt_name, True, alt_elapsed)
                    if cache and use_cache and response:
                        cache.set(primary_model, messages, response, temperature, max_tokens)
                    return response
                except Exception:
                    provider_health_tracker.record(alt_name, False, time.time() - alt_start)
                    continue

        logger.error("所有AI服务不可用")
        raise AIServiceException("所有AI服务不可用")

    async def _load_default_models(self):
        from app.core.settings import settings
        secret_mgr = get_secret_manager()

        openai_api_key = secret_mgr.get_api_key("OPENAI_API_KEY")
        if openai_api_key:
            config = ModelConfig(
                model_name=settings.OPENAI_MODEL, api_key=openai_api_key, base_url=settings.OPENAI_BASE_URL
            )
            self.registry.register_model("openai-gpt4o", OpenAIService(config))

            config_mini = ModelConfig(
                model_name=settings.OPENAI_MINI_MODEL,
                api_key=openai_api_key,
                base_url=settings.OPENAI_BASE_URL,
            )
            self.registry.register_model("openai-gpt4o-mini", OpenAIService(config_mini))

        deepseek_api_key = secret_mgr.get_api_key("DEEPSEEK_API_KEY")
        if deepseek_api_key:
            config = ModelConfig(
                model_name=settings.DEEPSEEK_MODEL,
                api_key=deepseek_api_key,
                base_url=settings.DEEPSEEK_BASE_URL,
            )
            self.registry.register_model("deepseek-chat", DeepSeekService(config))

            config_code = ModelConfig(
                model_name=settings.DEEPSEEK_CODER_MODEL,
                api_key=deepseek_api_key,
                base_url=settings.DEEPSEEK_BASE_URL,
            )
            self.registry.register_model("deepseek-coder", DeepSeekService(config_code))

        moonshot_api_key = secret_mgr.get_api_key("MOONSHOT_API_KEY")
        if moonshot_api_key:
            config = ModelConfig(
                model_name=settings.MOONSHOT_MODEL,
                api_key=moonshot_api_key,
                base_url=settings.MOONSHOT_BASE_URL,
            )
            self.registry.register_model("moonshot-v1-8k", MoonshotService(config))

            config_32k = ModelConfig(
                model_name=settings.MOONSHOT_32K_MODEL,
                api_key=moonshot_api_key,
                base_url=settings.MOONSHOT_BASE_URL,
            )
            self.registry.register_model("moonshot-v1-32k", MoonshotService(config_32k))

        baidu_api_key = secret_mgr.get_api_key("BAIDU_API_KEY")
        baidu_secret_key = secret_mgr.get_api_key("BAIDU_SECRET_KEY")
        if baidu_api_key and baidu_secret_key:
            config = ModelConfig(
                model_name=settings.BAIDU_MODEL, api_key=baidu_api_key, base_url=settings.BAIDU_BASE_URL
            )
            self.registry.register_model("ernie-bot", BaiduService(config))

        alibaba_api_key = secret_mgr.get_api_key("ALIBABA_API_KEY")
        if alibaba_api_key:
            config = ModelConfig(
                model_name=settings.ALIBABA_MODEL,
                api_key=alibaba_api_key,
                base_url=settings.ALIBABA_BASE_URL,
            )
            self.registry.register_model("qwen-turbo", AlibabaService(config))

            config_plus = ModelConfig(
                model_name=settings.ALIBABA_PLUS_MODEL,
                api_key=alibaba_api_key,
                base_url=settings.ALIBABA_BASE_URL,
            )
            self.registry.register_model("qwen-plus", AlibabaService(config_plus))

        ollama_host = settings.OLLAMA_BASE_URL
        ollama_available = False

        try:
            def _check_ollama():
                with httpx.Client(verify=_get_ssl_verify(), timeout=5) as client:
                    return client.get(f"{ollama_host}/api/tags")

            try:
                loop = asyncio.get_running_loop()
                response = await loop.run_in_executor(None, _check_ollama)
            except RuntimeError:
                response = _check_ollama()

            if response.status_code == 200:
                ollama_available = True
                models = response.json().get("models", [])
                model_names = [m.get("name", "") for m in models]
                logger.info(f"Ollama服务可用，已安装模型: {model_names}")
        except Exception as e:
            logger.warning(f"Ollama服务不可用: {e}")

        config_auditwen = ModelConfig(
            model_name=settings.OLLAMA_AUDITWEN_MODEL, api_key="", base_url=ollama_host
        )
        self.registry.register_model("auditwen", AuditWenService(config_auditwen))

        if ollama_available:
            try:
                default_ollama_model = settings.OLLAMA_MODEL

                config_default = ModelConfig(
                    model_name=default_ollama_model, api_key="", base_url=ollama_host
                )
                self.registry.register_model(default_ollama_model, OllamaService(config_default))

                config_qwen = ModelConfig(
                    model_name=settings.OLLAMA_AUDITWEN_MODEL, api_key="", base_url=ollama_host
                )
                self.registry.register_model("ollama-qwen3-8b", OllamaService(config_qwen))

                config = ModelConfig(
                    model_name=settings.OLLAMA_LLAMA_MODEL, api_key="", base_url=ollama_host
                )
                self.registry.register_model("ollama-llama3", OllamaService(config))

                config_phi = ModelConfig(
                    model_name=settings.OLLAMA_PHI_MODEL, api_key="", base_url=ollama_host
                )
                self.registry.register_model("ollama-phi3", OllamaService(config_phi))

                config_gemma = ModelConfig(
                    model_name=settings.OLLAMA_GEMMA_MODEL, api_key="", base_url=ollama_host
                )
                self.registry.register_model("ollama-gemma", OllamaService(config_gemma))

                if settings.OLLAMA_FINETUNED_MODEL:
                    config_ft = ModelConfig(
                        model_name=settings.OLLAMA_FINETUNED_MODEL,
                        api_key="",
                        base_url=ollama_host,
                    )
                    self.registry.register_model(
                        "audit-qwen-3b-finetuned", OllamaService(config_ft)
                    )
                    logger.info(
                        f"已注册微调模型: audit-qwen-3b-finetuned ({settings.OLLAMA_FINETUNED_MODEL})"
                    )

                logger.info(f"Ollama服务已连接，已注册模型: {self.list_models()}")
            except Exception as e:
                logger.error(f"Ollama模型注册失败: {e}")
                ollama_available = False

        if not ollama_available and not openai_api_key and not deepseek_api_key and not moonshot_api_key:
            logger.warning("没有可用的LLM服务，启用Mock服务作为降级方案")
            self.registry.register_model("mock", MockLLMService())
            if not settings.OLLAMA_MODEL:
                os.environ["DEFAULT_LLM_MODEL"] = "mock"
        else:
            if ollama_available and not settings.OLLAMA_MODEL:
                os.environ["DEFAULT_LLM_MODEL"] = settings.OLLAMA_MODEL
                logger.info(f"已设置默认模型为: {settings.OLLAMA_MODEL}")
            logger.info(f"LLM服务已就绪，可用模型: {self.list_models()}")

    def get_model(self, model_name: str) -> Optional[LLMService]:
        if not self.models_loaded:
            try:
                loop = asyncio.get_running_loop()
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                    future = pool.submit(asyncio.run, self._load_default_models())
                    future.result(timeout=30)
            except RuntimeError:
                asyncio.run(self._load_default_models())
            self.models_loaded = True
        return self.registry.get_model(model_name)

    async def stream_chat(self, model_name: str, messages: List[Dict[str, str]], **kwargs) -> AsyncGenerator[str, None]:
        model = self.get_model(model_name)
        if not model:
            raise AIServiceException(f"Model {model_name} not found")

        async for token in model.stream_chat(messages, **kwargs):
            yield token

    async def embed(self, model_name: str, text: str) -> List[float]:
        model = self.get_model(model_name)
        if not model:
            raise AIServiceException(f"Model {model_name} not found")
        return await model.embed(text)

    async def batch_chat(self, model_name: str, batch_messages: List[List[Dict[str, str]]]) -> List[str]:
        model = self.get_model(model_name)
        if not model:
            raise AIServiceException(f"Model {model_name} not found")
        return await model.batch_chat(batch_messages)

    def list_models(self) -> List[str]:
        if not self.models_loaded:
            try:
                loop = asyncio.get_running_loop()
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                    future = pool.submit(asyncio.run, self._load_default_models())
                    future.result(timeout=30)
            except RuntimeError:
                asyncio.run(self._load_default_models())
            self.models_loaded = True
        return self.registry.list_models()

    def generate(
        self, model: str, prompt: str, temperature: float = 0.7, max_tokens: int = 4096
    ) -> str:
        """同步调用 LLM 生成文本（内部桥接 async chat 方法）"""
        async def _do_chat():
            return await self.chat(
                model,
                [{"role": "user", "content": prompt}],
                temperature=temperature,
                max_tokens=max_tokens,
            )

        try:
            loop = asyncio.get_running_loop()
            future = asyncio.run_coroutine_threadsafe(_do_chat(), loop)
            return future.result(timeout=120)
        except RuntimeError:
            return asyncio.run(_do_chat())

    def register_model(self, name: str, config: ModelConfig, model_type: str = "openai"):
        if model_type == "openai":
            service = OpenAIService(config)
        elif model_type == "azure":
            service = AzureOpenAIService(config)
        elif model_type == "ollama":
            service = OllamaService(config)
        elif model_type == "auditwen":
            service = AuditWenService(config)
        elif model_type == "deepseek":
            from app.services.llm.providers.deepseek import DeepSeekService
            service = DeepSeekService(config)
        elif model_type == "moonshot":
            from app.services.llm.providers.moonshot import MoonshotService
            service = MoonshotService(config)
        elif model_type == "alibaba":
            from app.services.llm.providers.alibaba import AlibabaService
            service = AlibabaService(config)
        else:
            raise ValueError(f"Unknown model type: {model_type}. Supported types: openai, azure, ollama, auditwen, deepseek, moonshot, alibaba")

        self.registry.register_model(name, service)


_llm_manager_instance: Optional[LLMManager] = None
_llm_manager_lock = threading.Lock()


def create_llm_manager() -> LLMManager:
    return LLMManager()


def get_llm_manager() -> LLMManager:
    global _llm_manager_instance
    if _llm_manager_instance is None:
        with _llm_manager_lock:
            if _llm_manager_instance is None:
                _llm_manager_instance = LLMManager()
    return _llm_manager_instance


def get_llm_service(model_name: Optional[str] = None) -> LLMService:
    manager = get_llm_manager()
    if model_name:
        model = manager.get_model(model_name)
        if model is not None:
            return model
    from app.core.settings import settings as _app_settings
    default_model = _app_settings.OLLAMA_MODEL
    model = manager.get_model(default_model)
    if model is None:
        return MockLLMService()
    return model


class _LazyLLMManagerProxy:

    def __init__(self):
        self._real_manager: Optional[LLMManager] = None
        self._lock = threading.Lock()

    def _ensure_manager(self) -> LLMManager:
        if self._real_manager is None:
            with self._lock:
                if self._real_manager is None:
                    self._real_manager = get_llm_manager()
        return self._real_manager

    def __getattr__(self, name):
        return getattr(self._ensure_manager(), name)


llm_manager = _LazyLLMManagerProxy()
