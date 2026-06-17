"""工作流数据类型 - Round 51。

定义审计工作流涉及的阶段、状态、转换、实例等核心数据结构。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any


class AuditStage(str, Enum):
    """审计项目阶段。

    完整生命周期:立案 → 准备 → 实施 → 报告 → 归档
    """

    PROPOSAL = "proposal"          # 立项 / 提案
    PREPARATION = "preparation"    # 审前准备
    FIELDWORK = "fieldwork"        # 现场实施
    DRAFTING = "drafting"          # 报告起草
    REVIEW = "review"              # 复核 / 审理
    APPROVAL = "approval"          # 审批
    ISSUANCE = "issuance"          # 出具 / 下达
    FOLLOW_UP = "follow_up"        # 跟踪审计
    ARCHIVE = "archive"            # 归档
    CLOSED = "closed"              # 关闭
    CANCELLED = "cancelled"        # 取消


class StageStatus(str, Enum):
    """阶段执行状态。"""

    PENDING = "pending"            # 未开始
    IN_PROGRESS = "in_progress"    # 进行中
    BLOCKED = "blocked"            # 阻塞
    COMPLETED = "completed"        # 已完成
    SKIPPED = "skipped"            # 已跳过


class AuditState(str, Enum):
    """工作流实例状态(粗粒度)。"""

    ACTIVE = "active"              # 进行中
    PAUSED = "paused"              # 暂停
    COMPLETED = "completed"        # 完成
    CANCELLED = "cancelled"        # 取消


@dataclass
class Transition:
    """阶段之间的合法转换。

    包含守卫条件与触发事件。
    """

    from_stage: AuditStage
    to_stage: AuditStage
    required_role: str = ""        # 触发该转换所需的角色
    guard: str = ""                # 守卫条件表达式(描述性)
    event: str = ""                # 触发事件名
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "from": self.from_stage.value,
            "to": self.to_stage.value,
            "required_role": self.required_role,
            "guard": self.guard,
            "event": self.event,
            "description": self.description,
        }


@dataclass
class WorkflowDefinition:
    """工作流定义 - 描述阶段流转图。"""

    id: str
    name: str
    description: str = ""
    initial_stage: AuditStage = AuditStage.PROPOSAL
    terminal_stages: list[AuditStage] = field(
        default_factory=lambda: [AuditStage.CLOSED, AuditStage.CANCELLED]
    )
    transitions: list[Transition] = field(default_factory=list)
    version: str = "1.0"

    def find_transitions(self, stage: AuditStage) -> list[Transition]:
        """查找从给定阶段出发的所有转换。"""
        return [t for t in self.transitions if t.from_stage == stage]

    def find_path(self, target: AuditStage) -> list[Transition] | None:
        """BFS 寻找到目标阶段的路径(简单实现,小图够用)。"""
        if target == self.initial_stage:
            return []
        from collections import deque
        visited: set[AuditStage] = {self.initial_stage}
        queue: deque[list[Transition]] = deque([[]])
        while queue:
            path = queue.popleft()
            cur = path[-1].to_stage if path else self.initial_stage
            for t in self.find_transitions(cur):
                if t.to_stage in visited:
                    continue
                new_path = path + [t]
                if t.to_stage == target:
                    return new_path
                visited.add(t.to_stage)
                queue.append(new_path)
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "initial_stage": self.initial_stage.value,
            "terminal_stages": [s.value for s in self.terminal_stages],
            "transitions": [t.to_dict() for t in self.transitions],
        }


@dataclass
class StageRecord:
    """单阶段执行记录。"""

    stage: AuditStage
    status: StageStatus = StageStatus.PENDING
    entered_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    completed_at: str = ""
    assignee: str = ""
    note: str = ""
    metadata: dict = field(default_factory=dict)

    def mark_in_progress(self, assignee: str = "") -> None:
        self.status = StageStatus.IN_PROGRESS
        if assignee:
            self.assignee = assignee

    def mark_completed(self, note: str = "") -> None:
        self.status = StageStatus.COMPLETED
        self.completed_at = datetime.now(UTC).isoformat()
        if note:
            self.note = note

    def mark_blocked(self, reason: str = "") -> None:
        self.status = StageStatus.BLOCKED
        if reason:
            self.note = reason

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage.value,
            "status": self.status.value,
            "entered_at": self.entered_at,
            "completed_at": self.completed_at,
            "assignee": self.assignee,
            "note": self.note,
            "metadata": self.metadata,
        }


@dataclass
class WorkflowInstance:
    """工作流实例 - 对应一个具体审计项目。"""

    instance_id: str
    definition_id: str
    project_id: str = ""
    project_name: str = ""
    state: AuditState = AuditState.ACTIVE
    current_stage: AuditStage = AuditStage.PROPOSAL
    history: list[StageRecord] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    metadata: dict = field(default_factory=dict)

    def add_record(self, record: StageRecord) -> None:
        self.history.append(record)
        self.updated_at = datetime.now(UTC).isoformat()

    def progress_percent(self) -> float:
        """粗略进度 = 已完成阶段 / 总阶段。"""
        if not self.history:
            return 0.0
        done = sum(1 for r in self.history if r.status == StageStatus.COMPLETED)
        # 加上当前进行中的视为部分完成
        in_prog = sum(1 for r in self.history if r.status == StageStatus.IN_PROGRESS)
        return min(1.0, (done + in_prog * 0.5) / max(len(self.history), 1))

    def to_dict(self) -> dict[str, Any]:
        return {
            "instance_id": self.instance_id,
            "definition_id": self.definition_id,
            "project_id": self.project_id,
            "project_name": self.project_name,
            "state": self.state.value,
            "current_stage": self.current_stage.value,
            "progress": round(self.progress_percent(), 3),
            "history": [r.to_dict() for r in self.history],
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


__all__ = [
    "AuditStage",
    "StageStatus",
    "AuditState",
    "Transition",
    "WorkflowDefinition",
    "StageRecord",
    "WorkflowInstance",
]
