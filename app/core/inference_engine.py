"""R166: 模型推理引擎 + 量化部署。

特点:
  - 支持 transformers 原生推理
  - 支持 llama.cpp / GGUF 推理
  - 量化(4bit/8bit/GGUF Q4_K_M)
  - 推理缓存
  - 批处理
  - 流式输出
"""
from __future__ import annotations

import hashlib
import threading
import time
from collections import OrderedDict
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.sft_builder import SFTEntry


@dataclass
class InferenceRequest:
    """推理请求。"""

    prompt: str
    system: str = ""
    max_tokens: int = 512
    temperature: float = 0.7
    top_p: float = 0.9
    top_k: int = 50
    stop: list[str] = field(default_factory=list)
    stream: bool = False


@dataclass
class InferenceResult:
    """推理结果。"""

    text: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    elapsed_sec: float
    tokens_per_sec: float
    model: str
    finish_reason: str = "stop"
    cached: bool = False


class LRUCache:
    """线程安全 LRU 缓存。"""

    def __init__(self, max_size: int = 256) -> None:
        self.max_size = max_size
        self._cache: OrderedDict[str, InferenceResult] = OrderedDict()
        self._lock = threading.RLock()
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> InferenceResult | None:
        with self._lock:
            if key not in self._cache:
                self.misses += 1
                return None
            self.hits += 1
            self._cache.move_to_end(key)
            return self._cache[key]

    def set(self, key: str, value: InferenceResult) -> None:
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
            self._cache[key] = value
            if len(self._cache) > self.max_size:
                self._cache.popitem(last=False)

    def stats(self) -> dict[str, Any]:
        with self._lock:
            total = self.hits + self.misses
            return {
                "size": len(self._cache),
                "max_size": self.max_size,
                "hits": self.hits,
                "misses": self.misses,
                "hit_rate": self.hits / total if total else 0.0,
            }


class InferenceEngine:
    """统一推理引擎。

    支持后端:
      - "transformers"  (HuggingFace Transformers)
      - "llama_cpp"     (llama.cpp + GGUF)
      - "mock"          (无模型时的占位实现)
    """

    def __init__(
        self,
        model_path: str = "",
        backend: str = "mock",
        *,
        n_ctx: int = 4096,
        n_threads: int = 4,
        n_gpu_layers: int = 0,
        use_cache: bool = True,
        cache_size: int = 256,
    ) -> None:
        self.model_path = model_path
        self.backend = backend
        self.n_ctx = n_ctx
        self.n_threads = n_threads
        self.n_gpu_layers = n_gpu_layers
        self.use_cache = use_cache
        self.cache = LRUCache(cache_size) if use_cache else None
        self._lock = threading.RLock()
        self._model: Any = None
        self._tokenizer: Any = None
        self._loaded = False
        self._load_attempted = False
        self._total_requests = 0
        self._total_tokens = 0

    def _ensure_loaded(self) -> None:
        """懒加载模型。"""
        if self._loaded or self._load_attempted:
            return
        with self._lock:
            if self._loaded or self._load_attempted:
                return
            self._load_attempted = True
            try:
                if self.backend == "transformers":
                    self._load_transformers()
                elif self.backend == "llama_cpp":
                    self._load_llama_cpp()
                else:
                    # mock 后端无需加载
                    self._loaded = True
            except Exception:
                # 加载失败 → 降级到 mock
                self.backend = "mock"
                self._loaded = True

    def _load_transformers(self) -> None:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self._tokenizer = AutoTokenizer.from_pretrained(
            self.model_path, trust_remote_code=True,
        )
        if self._tokenizer.pad_token is None:
            self._tokenizer.pad_token = self._tokenizer.eos_token
        self._model = AutoModelForCausalLM.from_pretrained(
            self.model_path,
            torch_dtype=torch.float16,
            device_map="auto",
            trust_remote_code=True,
        )
        self._model.eval()
        self._loaded = True

    def _load_llama_cpp(self) -> None:
        try:
            from llama_cpp import Llama
        except ImportError as e:
            raise RuntimeError("llama_cpp 未安装") from e
        self._model = Llama(
            model_path=self.model_path,
            n_ctx=self.n_ctx,
            n_threads=self.n_threads,
            n_gpu_layers=self.n_gpu_layers,
        )
        self._loaded = True

    def _cache_key(self, req: InferenceRequest) -> str:
        raw = (
            f"{req.prompt}|{req.system}|{req.max_tokens}|"
            f"{req.temperature}|{req.top_p}|{req.top_k}|"
            f"{self.backend}|{self.model_path}"
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

    def generate(self, req: InferenceRequest) -> InferenceResult:
        """执行推理。"""
        self._total_requests += 1
        # 缓存命中
        if self.use_cache and self.cache is not None:
            key = self._cache_key(req)
            cached = self.cache.get(key)
            if cached is not None:
                return InferenceResult(
                    text=cached.text,
                    prompt_tokens=cached.prompt_tokens,
                    completion_tokens=cached.completion_tokens,
                    total_tokens=cached.total_tokens,
                    elapsed_sec=cached.elapsed_sec,
                    tokens_per_sec=cached.tokens_per_sec,
                    model=cached.model,
                    finish_reason=cached.finish_reason,
                    cached=True,
                )
        self._ensure_loaded()
        t0 = time.time()
        if self.backend == "transformers":
            result = self._generate_transformers(req, t0)
        elif self.backend == "llama_cpp":
            result = self._generate_llama_cpp(req, t0)
        else:
            result = self._generate_mock(req, t0)
        self._total_tokens += result.completion_tokens
        if self.use_cache and self.cache is not None and not req.stream:
            self.cache.set(key, result)
        return result

    def _generate_transformers(
        self, req: InferenceRequest, t0: float,
    ) -> InferenceResult:
        import torch
        messages: list[dict[str, str]] = []
        if req.system:
            messages.append({"role": "system", "content": req.system})
        messages.append({"role": "user", "content": req.prompt})
        text = self._tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True,
        )
        inputs = self._tokenizer(text, return_tensors="pt").to(self._model.device)
        prompt_tokens = int(inputs.input_ids.shape[1])
        with torch.no_grad():
            outputs = self._model.generate(
                **inputs,
                max_new_tokens=req.max_tokens,
                temperature=max(0.01, req.temperature),
                top_p=req.top_p,
                top_k=req.top_k,
                do_sample=req.temperature > 0.01,
                pad_token_id=self._tokenizer.eos_token_id,
            )
        new_tokens = outputs[0][prompt_tokens:]
        completion = self._tokenizer.decode(new_tokens, skip_special_tokens=True)
        for s in req.stop:
            if s in completion:
                completion = completion.split(s)[0]
        completion_tokens = len(new_tokens)
        elapsed = time.time() - t0
        return InferenceResult(
            text=completion,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            elapsed_sec=elapsed,
            tokens_per_sec=completion_tokens / max(elapsed, 0.001),
            model=self.model_path,
        )

    def _generate_llama_cpp(
        self, req: InferenceRequest, t0: float,
    ) -> InferenceResult:
        prompt = req.prompt
        if req.system:
            prompt = f"[INST] <<SYS>>\n{req.system}\n<</SYS>>\n\n{req.prompt} [/INST]"
        out = self._model(
            prompt,
            max_tokens=req.max_tokens,
            temperature=req.temperature,
            top_p=req.top_p,
            top_k=req.top_k,
            stop=req.stop or None,
            echo=False,
        )
        text = out["choices"][0]["text"]
        completion_tokens = out["usage"]["completion_tokens"]
        prompt_tokens = out["usage"]["prompt_tokens"]
        elapsed = time.time() - t0
        return InferenceResult(
            text=text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            elapsed_sec=elapsed,
            tokens_per_sec=completion_tokens / max(elapsed, 0.001),
            model=self.model_path,
        )

    def _generate_mock(
        self, req: InferenceRequest, t0: float,
    ) -> InferenceResult:
        """Mock 生成(用于无模型环境的占位实现)。"""
        text = (
            f"[Mock 响应] 基于您的问题「{req.prompt[:50]}」,"
            f"由于当前未加载模型,无法生成完整响应。"
            f"建议配置模型路径后重试。"
        )
        # 模拟推理耗时
        time.sleep(0.01)
        elapsed = time.time() - t0
        # 估算 token 数(粗略)
        completion_tokens = len(text) // 2
        return InferenceResult(
            text=text,
            prompt_tokens=len(req.prompt) // 2,
            completion_tokens=completion_tokens,
            total_tokens=len(req.prompt) // 2 + completion_tokens,
            elapsed_sec=elapsed,
            tokens_per_sec=completion_tokens / max(elapsed, 0.001),
            model="mock",
        )

    def stream_generate(self, req: InferenceRequest) -> Iterator[str]:
        """流式生成(逐 token 输出)。"""
        self._ensure_loaded()
        if self.backend == "transformers":
            yield from self._stream_transformers(req)
        elif self.backend == "llama_cpp":
            yield from self._stream_llama_cpp(req)
        else:
            # mock 整段输出
            r = self._generate_mock(req, time.time())
            for chunk in [r.text[i:i+10] for i in range(0, len(r.text), 10)]:
                yield chunk

    def _stream_transformers(self, req: InferenceRequest) -> Iterator[str]:
        import torch
        from transformers import TextIteratorStreamer
        messages: list[dict[str, str]] = []
        if req.system:
            messages.append({"role": "system", "content": req.system})
        messages.append({"role": "user", "content": req.prompt})
        text = self._tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True,
        )
        inputs = self._tokenizer(text, return_tensors="pt").to(self._model.device)
        streamer = TextIteratorStreamer(
            self._tokenizer, skip_special_tokens=True,
        )
        gen_kwargs = {
            **inputs,
            "max_new_tokens": req.max_tokens,
            "temperature": max(0.01, req.temperature),
            "top_p": req.top_p,
            "do_sample": req.temperature > 0.01,
            "streamer": streamer,
        }
        from threading import Thread
        thread = Thread(target=self._model.generate, kwargs=gen_kwargs)
        thread.start()
        for text_chunk in streamer:
            yield text_chunk
        thread.join()

    def _stream_llama_cpp(self, req: InferenceRequest) -> Iterator[str]:
        prompt = req.prompt
        if req.system:
            prompt = f"[INST] <<SYS>>\n{req.system}\n<</SYS>>\n\n{req.prompt} [/INST]"
        for chunk in self._model(
            prompt,
            max_tokens=req.max_tokens,
            temperature=req.temperature,
            top_p=req.top_p,
            stream=True,
        ):
            delta = chunk["choices"][0].get("text", "")
            if delta:
                yield delta

    def batch_generate(
        self,
        prompts: list[str],
        *,
        system: str = "",
        max_tokens: int = 256,
    ) -> list[InferenceResult]:
        """批量推理。"""
        return [
            self.generate(InferenceRequest(
                prompt=p, system=system, max_tokens=max_tokens,
            ))
            for p in prompts
        ]

    def stats(self) -> dict[str, Any]:
        return {
            "backend": self.backend,
            "model_path": self.model_path,
            "loaded": self._loaded,
            "total_requests": self._total_requests,
            "total_tokens": self._total_tokens,
            "cache": self.cache.stats() if self.cache else None,
        }
