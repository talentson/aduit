"""R168: 多模型路由 + 智能选择。

支持:
  - 多个模型实例并存
  - 根据任务类型/复杂度/成本选择模型
  - 降级链(主 → 备 → mock)
  - 负载均衡
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from app.core.inference_engine import (
    InferenceEngine,
    InferenceRequest,
    InferenceResult,
)


class TaskComplexity(str, Enum):
    """任务复杂度。"""

    SIMPLE = "simple"           # 简单分类/抽取
    MEDIUM = "medium"           # 摘要/重写
    COMPLEX = "complex"         # 推理/分析
    EXPERT = "expert"           # 多步推理/创造性


@dataclass
class ModelProfile:
    """模型能力画像。"""

    name: str
    backend: str
    model_path: str
    max_context: int = 4096
    # 能力分(0-1)
    capability_score: float = 0.8
    # 平均 tokens/s
    speed: float = 50.0
    # 单千 token 成本(元)
    cost_per_1k: float = 0.01
    # 适用复杂度
    complexity_levels: list[TaskComplexity] = field(
        default_factory=lambda: list(TaskComplexity)
    )
    # 是否启用
    enabled: bool = True


class ModelRouter:
    """多模型路由器。"""

    def __init__(self) -> None:
        self._engines: dict[str, InferenceEngine] = {}
        self._profiles: dict[str, ModelProfile] = {}
        self._lock = threading.RLock()
        self._request_count: dict[str, int] = {}
        self._error_count: dict[str, int] = {}
        self._default_profile = ""

    def register(
        self,
        profile: ModelProfile,
        *,
        engine: InferenceEngine | None = None,
    ) -> None:
        """注册模型。"""
        with self._lock:
            self._profiles[profile.name] = profile
            if engine is None:
                engine = InferenceEngine(
                    model_path=profile.model_path,
                    backend=profile.backend,
                    n_ctx=profile.max_context,
                )
            self._engines[profile.name] = engine
            self._request_count[profile.name] = 0
            self._error_count[profile.name] = 0
            if not self._default_profile:
                self._default_profile = profile.name

    def select_model(
        self,
        complexity: TaskComplexity = TaskComplexity.MEDIUM,
        *,
        prefer_speed: bool = False,
        max_cost: float = 1.0,
    ) -> str:
        """根据任务特征选择最合适的模型。"""
        with self._lock:
            candidates: list[tuple[str, float]] = []
            for name, prof in self._profiles.items():
                if not prof.enabled:
                    continue
                if complexity not in prof.complexity_levels:
                    continue
                if prof.cost_per_1k > max_cost:
                    continue
                # 评分
                score = prof.capability_score
                if prefer_speed:
                    score = score * 0.5 + (prof.speed / 100) * 0.5
                candidates.append((name, score))
            if not candidates:
                return self._default_profile
            candidates.sort(key=lambda x: -x[1])
            return candidates[0][0]

    def generate(
        self,
        req: InferenceRequest,
        *,
        complexity: TaskComplexity = TaskComplexity.MEDIUM,
        prefer_speed: bool = False,
        max_cost: float = 1.0,
    ) -> InferenceResult:
        """智能路由 + 降级。"""
        model_name = self.select_model(
            complexity, prefer_speed=prefer_speed, max_cost=max_cost,
        )
        # 降级链
        tried: set[str] = set()
        chain = self._build_fallback_chain(model_name, complexity)
        last_error: str = ""
        for name in chain:
            if name in tried:
                continue
            tried.add(name)
            engine = self._engines.get(name)
            if engine is None:
                continue
            with self._lock:
                self._request_count[name] = self._request_count.get(name, 0) + 1
            try:
                result = engine.generate(req)
                return result
            except Exception as e:
                with self._lock:
                    self._error_count[name] = self._error_count.get(name, 0) + 1
                last_error = str(e)
                continue
        # 全部失败 → 返回 mock
        mock_engine = self._engines.get("mock")
        if mock_engine is None:
            mock_engine = InferenceEngine(backend="mock")
            self._engines["mock"] = mock_engine
        return mock_engine.generate(req)

    def _build_fallback_chain(
        self, primary: str, complexity: TaskComplexity,
    ) -> list[str]:
        """构建降级链。"""
        chain = [primary]
        # 按能力降序添加其他同复杂度模型
        others = sorted(
            ((n, p) for n, p in self._profiles.items()
             if p.enabled and n != primary and complexity in p.complexity_levels),
            key=lambda x: -x[1].capability_score,
        )
        for name, _ in others:
            chain.append(name)
        chain.append("mock")
        return chain

    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "models": {
                    name: {
                        "requests": self._request_count.get(name, 0),
                        "errors": self._error_count.get(name, 0),
                        "profile": {
                            "backend": p.backend,
                            "capability": p.capability_score,
                            "speed": p.speed,
                        },
                        "engine": self._engines[name].stats() if name in self._engines else None,
                    }
                    for name, p in self._profiles.items()
                },
                "default": self._default_profile,
            }
