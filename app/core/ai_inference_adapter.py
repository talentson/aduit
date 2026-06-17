"""R170: AI 服务 ↔ 推理引擎适配器。

作为 AIService 的可选后端,支持:
  - 通过推理引擎(而非 LLMManager)调用本地/远程模型
  - 自动按任务复杂度路由
  - 统计 + 监控
"""
from __future__ import annotations

import threading
import time
from typing import Any

from app.core.inference_engine import (
    InferenceEngine,
    InferenceRequest,
    InferenceResult,
)
from app.core.logging import get_logger
from app.core.model_router import ModelRouter, TaskComplexity

logger = get_logger("audit.inference")


class AIServiceInferenceAdapter:
    """AIService 与 InferenceEngine 的桥接器。

    可作为 AIService.llm 的替代品,提供统一的 chat() 接口。
    """

    def __init__(
        self,
        router: ModelRouter | None = None,
        engine: InferenceEngine | None = None,
    ) -> None:
        self.router = router or ModelRouter()
        self.engine = engine or InferenceEngine(backend="mock")
        self._lock = threading.Lock()
        self._stats = {
            "total_calls": 0,
            "total_tokens": 0,
            "errors": 0,
        }

    async def chat(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.1,
    ) -> str:
        """模仿 LLMManager.chat() 接口。"""
        with self._lock:
            self._stats["total_calls"] += 1
        try:
            # 提取 system + user
            system = ""
            user = ""
            for m in messages:
                if m.get("role") == "system":
                    system = m.get("content", "")
                elif m.get("role") == "user":
                    user = m.get("content", "")
            # 判断复杂度
            complexity = self._classify_complexity(user)
            # 调用
            req = InferenceRequest(
                prompt=user,
                system=system,
                temperature=temperature,
                max_tokens=1024,
            )
            if self.router._profiles:
                result = self.router.generate(
                    req, complexity=complexity,
                )
            else:
                result = self.engine.generate(req)
            with self._lock:
                self._stats["total_tokens"] += result.completion_tokens
            return result.text
        except Exception as e:
            logger.warning(f"InferenceEngine 调用失败: {e}")
            with self._lock:
                self._stats["errors"] += 1
            return ""

    async def chat_stream(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.1,
    ):
        """流式调用。"""
        system = ""
        user = ""
        for m in messages:
            if m.get("role") == "system":
                system = m.get("content", "")
            elif m.get("role") == "user":
                user = m.get("content", "")
        req = InferenceRequest(
            prompt=user, system=system,
            temperature=temperature, max_tokens=1024, stream=True,
        )
        if self.engine is not None:
            for chunk in self.engine.stream_generate(req):
                yield chunk

    def _classify_complexity(self, text: str) -> TaskComplexity:
        """根据文本长度和关键词判断复杂度。"""
        if not text:
            return TaskComplexity.SIMPLE
        n = len(text)
        if n < 100:
            return TaskComplexity.SIMPLE
        if n < 500:
            return TaskComplexity.MEDIUM
        # 复杂关键词
        complex_kw = ["分析", "评估", "推理", "论证", "对比", "综合", "设计", "规划"]
        if any(k in text for k in complex_kw) and n > 800:
            return TaskComplexity.EXPERT
        if n > 1500:
            return TaskComplexity.COMPLEX
        return TaskComplexity.MEDIUM

    def stats(self) -> dict[str, Any]:
        with self._lock:
            base = dict(self._stats)
        base["engine"] = self.engine.stats() if self.engine else None
        if self.router._profiles:
            base["router"] = self.router.stats()
        return base


# 全局适配器(供 AIService 选择性使用)
_global_adapter: AIServiceInferenceAdapter | None = None


def get_inference_adapter() -> AIServiceInferenceAdapter:
    """获取全局推理适配器(单例)。"""
    global _global_adapter
    if _global_adapter is None:
        _global_adapter = AIServiceInferenceAdapter()
    return _global_adapter


def reset_inference_adapter() -> None:
    """重置(测试用)。"""
    global _global_adapter
    _global_adapter = None
