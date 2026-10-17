"""审计技能智能融合Agent - 增强执行上下文

扩展SkillContext，支持Agent执行所需的调用栈、执行追踪、子任务队列等功能。
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.skills.base import SkillContext, SkillResult


@dataclass
class ExecutionTraceEntry:
    trace_id: str
    skill_id: str
    skill_name: str = ""
    parent_trace_id: str | None = None
    depth: int = 0
    started_at: str = field(default_factory=lambda: datetime.now().isoformat())
    completed_at: str | None = None
    duration_ms: int = 0
    success: bool = False
    confidence: float = 0.0
    input_summary: str = ""
    output_summary: str = ""
    error: str | None = None
    requested_sub_skills: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "skill_id": self.skill_id,
            "skill_name": self.skill_name,
            "parent_trace_id": self.parent_trace_id,
            "depth": self.depth,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "duration_ms": self.duration_ms,
            "success": self.success,
            "confidence": self.confidence,
            "input_summary": self.input_summary,
            "output_summary": self.output_summary,
            "error": self.error,
            "requested_sub_skills": self.requested_sub_skills,
            "metadata": self.metadata,
        }


@dataclass
class SkillTask:
    task_id: str
    skill_id: str
    query: str = ""
    reason: str = ""
    depends_on: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    result: SkillResult | None = None
    completed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "skill_id": self.skill_id,
            "query": self.query,
            "reason": self.reason,
            "depends_on": self.depends_on,
            "completed": self.completed,
        }


@dataclass
class ExecutionPlan:
    plan_id: str
    goal: str = ""
    tasks: list[SkillTask] = field(default_factory=list)
    current_index: int = 0
    completed_count: int = 0
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def add_task(self, skill_id: str, query: str = "", reason: str = "", depends_on: list[str] | None = None) -> SkillTask:
        task = SkillTask(
            task_id=str(uuid.uuid4())[:8],
            skill_id=skill_id,
            query=query,
            reason=reason,
            depends_on=depends_on or [],
        )
        self.tasks.append(task)
        return task

    def add_sub_tasks(self, sub_skills: list[dict[str, Any]], parent_task_id: str | None = None) -> list[SkillTask]:
        added = []
        for sub in sub_skills:
            task = self.add_task(
                skill_id=sub.get("skill_id", ""),
                query=sub.get("query", ""),
                reason=sub.get("reason", "子技能请求"),
                depends_on=[parent_task_id] if parent_task_id else [],
            )
            task.metadata.update(sub.get("metadata", {}))
            added.append(task)
        return added

    def get_next_task(self) -> SkillTask | None:
        for task in self.tasks:
            if not task.completed:
                deps_met = all(
                    any(t.task_id == dep and t.completed for t in self.tasks)
                    for dep in task.depends_on
                )
                if deps_met:
                    return task
        return None

    def is_complete(self) -> bool:
        return all(t.completed for t in self.tasks)

    def mark_completed(self, task_id: str, result: SkillResult) -> None:
        for task in self.tasks:
            if task.task_id == task_id:
                task.completed = True
                task.result = result
                self.completed_count += 1
                break


@dataclass
class ExecutionContext(SkillContext):
    max_depth: int = 5
    total_timeout: int = 120
    skill_timeout: int = 30
    call_stack: list[str] = field(default_factory=list)
    execution_trace: list[ExecutionTraceEntry] = field(default_factory=list)
    collected_results: list[SkillResult] = field(default_factory=list)
    plan: ExecutionPlan | None = None
    agent: Any = None
    scene: str = "chat"
    event_type: str = ""
    auto_trigger: bool = True
    expert_perspective: str | None = None
    start_time: float = field(default_factory=time.time)
    skill_execution_counts: dict[str, int] = field(default_factory=dict)

    def __post_init__(self):
        if not self.plan:
            self.plan = ExecutionPlan(plan_id=str(uuid.uuid4())[:8])

    def push_call(self, skill_id: str) -> bool:
        if len(self.call_stack) >= self.max_depth:
            return False
        if self.skill_execution_counts.get(skill_id, 0) >= 2:
            return False
        if skill_id in self.call_stack:
            return False
        self.call_stack.append(skill_id)
        self.skill_execution_counts[skill_id] = self.skill_execution_counts.get(skill_id, 0) + 1
        return True

    def pop_call(self) -> str | None:
        if self.call_stack:
            return self.call_stack.pop()
        return None

    def current_depth(self) -> int:
        return len(self.call_stack)

    def add_trace(self, entry: ExecutionTraceEntry) -> None:
        self.execution_trace.append(entry)

    def get_elapsed_ms(self) -> int:
        return int((time.time() - self.start_time) * 1000)

    def is_timed_out(self) -> bool:
        return self.get_elapsed_ms() > self.total_timeout * 1000

    def add_result(self, result: SkillResult) -> None:
        self.collected_results.append(result)

    def request_sub_skill(self, skill_id: str, query: str = "", reason: str = "") -> None:
        if self.plan:
            self.plan.add_task(skill_id=skill_id, query=query, reason=reason)

    def get_issues(self) -> list[dict[str, Any]]:
        issues = []
        seen = set()
        for result in self.collected_results:
            for issue in result.data.get("issues", []):
                key = str(issue.get("issue", ""))[:50]
                if key and key not in seen:
                    seen.add(key)
                    issues.append(issue)
            for enhance_key, enhance_data in result.data.items():
                if enhance_key.startswith("_enhance_") and isinstance(enhance_data, dict):
                    for issue in enhance_data.get("issues", []):
                        key = str(issue.get("issue", ""))[:50]
                        if key and key not in seen:
                            seen.add(key)
                            issues.append(issue)
        return issues

    def get_execution_trace_dicts(self) -> list[dict[str, Any]]:
        return [e.to_dict() for e in self.execution_trace]

    def to_dict(self) -> dict[str, Any]:
        base = super().to_dict()
        base.update({
            "max_depth": self.max_depth,
            "current_depth": self.current_depth(),
            "scene": self.scene,
            "event_type": self.event_type,
            "auto_trigger": self.auto_trigger,
            "expert_perspective": self.expert_perspective,
            "call_stack": list(self.call_stack),
            "skills_used": list({e.skill_id for e in self.execution_trace if e.success}),
            "total_duration_ms": self.get_elapsed_ms(),
            "execution_trace": self.get_execution_trace_dicts(),
            "plan": self.plan.to_dict() if self.plan else None,
        })
        return base

    @classmethod
    def from_skill_context(
        cls,
        context: SkillContext,
        scene: str = "chat",
        event_type: str = "",
        auto_trigger: bool = True,
        max_depth: int = 5,
        agent: Any = None,
    ) -> ExecutionContext:
        return cls(
            query=context.query,
            documents=list(context.documents),
            metadata=dict(context.metadata),
            user_id=context.user_id,
            project_id=context.project_id,
            session_id=context.session_id,
            shared_data=dict(context.shared_data),
            container=context.container,
            created_at=context.created_at,
            scene=scene,
            event_type=event_type,
            auto_trigger=auto_trigger,
            max_depth=max_depth,
            agent=agent,
        )
