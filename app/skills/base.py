"""审计AI大模型Skills技能库 - 基础模块

提供技能抽象基类、标准接口、上下文和结果类型。
所有审计分析技能必须继承 BaseSkill 并实现核心方法。
"""
from __future__ import annotations

import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any

from app.core.logging import get_logger

logger = get_logger("audit.skills")


class SkillPriority(StrEnum):
    P0 = "P0"
    P1 = "P1"
    P2 = "P2"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class SkillCategory(StrEnum):
    ANALYSIS = "analysis"
    GENERATION = "generation"
    QUERY = "query"
    OCR = "ocr"
    COLLECTION = "collection"
    PROCESSING = "processing"
    VALIDATION = "validation"
    CROSSREF = "crossref"
    FINANCIAL = "financial"
    RISK = "risk"
    REGULATION = "regulation"


class SkillStatus(StrEnum):
    INITIALIZED = "initialized"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMEOUT = "timeout"
    PAUSED = "paused"


class ExecutionType(StrEnum):
    SEQUENTIAL = "sequential"
    PARALLEL = "parallel"
    CONDITIONAL = "conditional"
    PIPELINE = "pipeline"


@dataclass
class SkillContext:
    query: str = ""
    documents: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    user_id: str | None = None
    project_id: str | None = None
    session_id: str | None = None
    shared_data: dict[str, Any] = field(default_factory=dict)
    container: Any = None
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def get(self, key: str, default: Any = None) -> Any:
        return self.shared_data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.shared_data[key] = value

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "documents": self.documents,
            "metadata": self.metadata,
            "user_id": self.user_id,
            "project_id": self.project_id,
            "session_id": self.session_id,
            "shared_data": self.shared_data,
            "created_at": self.created_at,
        }


@dataclass
class SkillResult:
    success: bool
    data: dict[str, Any] = field(default_factory=dict)
    response: str = ""
    error: str | None = field(default=None)
    metrics: dict[str, Any] = field(default_factory=dict)
    actions: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    skills_used: list[str] = field(default_factory=list)
    confidence: float = 0.0
    duration_ms: int = 0
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {
            "success": self.success,
            "data": self.data,
            "response": self.response,
            "error": self.error,
            "metrics": self.metrics,
            "actions": self.actions,
            "suggestions": self.suggestions,
            "skills_used": self.skills_used,
            "confidence": self.confidence,
            "duration_ms": self.duration_ms,
            "timestamp": self.timestamp,
        }

    @classmethod
    def success(
        cls,
        data: dict[str, Any] | None = None,
        response: str = "",
        actions: list[str] | None = None,
        suggestions: list[str] | None = None,
        confidence: float = 0.8,
    ) -> SkillResult:
        return cls(
            success=True,
            data=data or {},
            response=response,
            actions=actions or [],
            suggestions=suggestions or [],
            confidence=confidence,
        )

    @classmethod
    def fail(cls, message: str, data: dict[str, Any] | None = None) -> SkillResult:
        return cls(success=False, error=message, data=data or {})


class SkillError(Exception):
    pass


class SkillNotFoundError(SkillError):
    pass


class SkillExecutionError(SkillError):
    pass


class SkillValidationError(SkillError):
    pass


class BaseSkill(ABC):
    skill_id: str = ""
    name: str = ""
    description: str = ""
    version: str = "1.0.0"
    priority: SkillPriority = SkillPriority.MEDIUM
    category: SkillCategory = SkillCategory.ANALYSIS
    keywords: list[str] = []
    patterns: list[str] = []
    capabilities: list[str] = []
    expert_perspective: str | None = None
    triggers: list[dict[str, Any]] = []
    applicable_scenes: list[str] = []
    prefers_documents: bool = False

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}
        self.status = SkillStatus.INITIALIZED
        self.last_error: str | None = None
        self.execution_count = 0
        self.success_count = 0
        self.failure_count = 0
        self.total_duration_ms = 0
        self._compiled_patterns: list[re.Pattern] = []
        self._compile_patterns()
        logger.info(f"技能初始化: {self.skill_id} - {self.name}")

    def _compile_patterns(self) -> None:
        for pattern in self.patterns:
            try:
                self._compiled_patterns.append(re.compile(pattern, re.IGNORECASE))
            except re.error as e:
                logger.warning(f"技能 {self.skill_id} 正则编译失败: {pattern}, 错误: {e}")

    @property
    def metadata(self) -> dict[str, Any]:
        return {
            "skill_id": self.skill_id,
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "priority": self.priority.value if isinstance(self.priority, SkillPriority) else self.priority,
            "category": self.category.value if isinstance(self.category, SkillCategory) else self.category,
            "keywords": self.keywords,
            "capabilities": self.capabilities,
            "expert_perspective": self.expert_perspective,
            "applicable_scenes": self.applicable_scenes,
            "prefers_documents": self.prefers_documents,
            "status": self.status.value if isinstance(self.status, SkillStatus) else self.status,
            "execution_count": self.execution_count,
            "success_count": self.success_count,
            "failure_count": self.failure_count,
            "success_rate": round(self.success_count / max(self.execution_count, 1), 4),
        }

    def match_score(self, query: str, context: SkillContext | None = None) -> float:
        if not query:
            return 0.0
        query_lower = query.lower()
        score = 0.0
        for keyword in self.keywords:
            if keyword.lower() in query_lower:
                score += 0.2
        for pattern in self._compiled_patterns:
            if pattern.search(query):
                score += 0.4
        if context and context.documents:
            if self.can_handle(context):
                score += 0.2
        return min(score, 1.0)

    def can_handle(self, context: SkillContext) -> bool:
        return True

    async def execute(self, context: SkillContext) -> SkillResult:
        start_time = time.time()
        self.status = SkillStatus.RUNNING
        self.execution_count += 1
        try:
            if not self.validate_input(context):
                raise SkillValidationError(f"技能 {self.skill_id} 输入验证失败")
            processed_context = self.pre_execute(context)
            result = await self._execute(processed_context)
            result = self.post_execute(result, processed_context)
            result.skills_used.append(self.skill_id)
            result.duration_ms = int((time.time() - start_time) * 1000)
            self.status = SkillStatus.COMPLETED
            self.success_count += 1
            self.total_duration_ms += result.duration_ms
            self.last_error = None
            return result
        except Exception as e:
            self.status = SkillStatus.FAILED
            self.failure_count += 1
            self.last_error = str(e)
            logger.error(f"技能 {self.skill_id} 执行失败: {e}", exc_info=True)
            duration_ms = int((time.time() - start_time) * 1000)
            return SkillResult.fail(str(e), {"duration_ms": duration_ms})

    @abstractmethod
    async def _execute(self, context: SkillContext) -> SkillResult:
        pass

    def validate_input(self, context: SkillContext) -> bool:
        return True

    def pre_execute(self, context: SkillContext) -> SkillContext:
        return context

    def post_execute(self, result: SkillResult, context: SkillContext) -> SkillResult:
        return result

    def get_metrics(self) -> dict[str, Any]:
        return {
            "skill_id": self.skill_id,
            "name": self.name,
            "version": self.version,
            "status": self.status.value if isinstance(self.status, SkillStatus) else self.status,
            "execution_count": self.execution_count,
            "success_count": self.success_count,
            "failure_count": self.failure_count,
            "success_rate": round(self.success_count / max(self.execution_count, 1), 4),
            "avg_duration_ms": round(self.total_duration_ms / max(self.execution_count, 1), 2),
            "last_error": self.last_error,
        }

    def reset_metrics(self) -> None:
        self.execution_count = 0
        self.success_count = 0
        self.failure_count = 0
        self.total_duration_ms = 0
        self.last_error = None
        logger.info(f"重置技能指标: {self.skill_id}")
