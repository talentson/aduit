"""任务分配与跟踪 - Round 53。

支持按角色/工作量/技能匹配分配任务。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import Any


class AssignmentStatus(str, Enum):
    """任务分配状态。"""

    PENDING = "pending"          # 待接受
    ACCEPTED = "accepted"        # 已接受
    IN_PROGRESS = "in_progress"  # 进行中
    COMPLETED = "completed"      # 已完成
    REJECTED = "rejected"        # 已拒绝
    EXPIRED = "expired"          # 已过期


@dataclass
class Assignment:
    """单个任务分配。"""

    assignment_id: str
    task: str
    assignee: str = ""
    role: str = ""
    workload: int = 1        # 工作量(0.5 = 半个人天)
    deadline: str = ""
    status: AssignmentStatus = AssignmentStatus.PENDING
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    completed_at: str = ""
    note: str = ""
    priority: int = 5        # 1-10,数字越大越优先
    metadata: dict = field(default_factory=dict)

    def is_overdue(self) -> bool:
        if not self.deadline or self.status in (
            AssignmentStatus.COMPLETED,
            AssignmentStatus.REJECTED,
        ):
            return False
        try:
            dl = datetime.fromisoformat(self.deadline.replace("Z", "+00:00"))
        except Exception:
            return False
        return datetime.now(UTC) > dl

    def remaining_hours(self) -> float | None:
        if not self.deadline:
            return None
        try:
            dl = datetime.fromisoformat(self.deadline.replace("Z", "+00:00"))
        except Exception:
            return None
        delta = dl - datetime.now(UTC)
        return max(0.0, delta.total_seconds() / 3600)

    def accept(self) -> None:
        self.status = AssignmentStatus.ACCEPTED
        self.updated_at = datetime.now(UTC).isoformat()

    def start(self) -> None:
        self.status = AssignmentStatus.IN_PROGRESS
        self.updated_at = datetime.now(UTC).isoformat()

    def complete(self, note: str = "") -> None:
        self.status = AssignmentStatus.COMPLETED
        self.completed_at = datetime.now(UTC).isoformat()
        self.updated_at = self.completed_at
        if note:
            self.note = note

    def reject(self, reason: str = "") -> None:
        self.status = AssignmentStatus.REJECTED
        self.updated_at = datetime.now(UTC).isoformat()
        if reason:
            self.note = reason

    def to_dict(self) -> dict[str, Any]:
        return {
            "assignment_id": self.assignment_id,
            "task": self.task,
            "assignee": self.assignee,
            "role": self.role,
            "workload": self.workload,
            "deadline": self.deadline,
            "status": self.status.value,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "completed_at": self.completed_at,
            "is_overdue": self.is_overdue(),
            "remaining_hours": self.remaining_hours(),
            "priority": self.priority,
            "note": self.note,
        }


@dataclass
class AssignmentTracker:
    """任务分配跟踪器。"""

    items: dict[str, Assignment] = field(default_factory=dict)

    def assign(
        self,
        assignment_id: str,
        task: str,
        assignee: str = "",
        role: str = "",
        workload: int = 1,
        deadline: str = "",
        priority: int = 5,
        metadata: dict | None = None,
    ) -> Assignment:
        a = Assignment(
            assignment_id=assignment_id,
            task=task,
            assignee=assignee,
            role=role,
            workload=workload,
            deadline=deadline,
            priority=priority,
            metadata=metadata or {},
        )
        self.items[assignment_id] = a
        return a

    def get(self, assignment_id: str) -> Assignment | None:
        return self.items.get(assignment_id)

    def of_user(self, user_id: str) -> list[Assignment]:
        return [a for a in self.items.values() if a.assignee == user_id]

    def pending(self) -> list[Assignment]:
        return [a for a in self.items.values() if a.status == AssignmentStatus.PENDING]

    def overdue(self) -> list[Assignment]:
        return [a for a in self.items.values() if a.is_overdue()]

    def workload_by_user(self) -> dict[str, float]:
        """统计各用户当前总工作量(未完成的任务)。"""
        result: dict[str, float] = {}
        for a in self.items.values():
            if a.status in (AssignmentStatus.COMPLETED, AssignmentStatus.REJECTED):
                continue
            if not a.assignee:
                continue
            result[a.assignee] = result.get(a.assignee, 0.0) + a.workload
        return result

    def suggest_assignee(
        self,
        role: str = "",
        candidates: list[tuple[str, str, int]] | None = None,
    ) -> str | None:
        """根据当前工作量为候选人中负载最低者推荐。

        Args:
            role: 任务所需角色(目前仅做记录)
            candidates: 候选列表 [(user_id, name, capacity)];capacity 为最大工作量,None 则视为无限

        Returns:
            推荐的用户 ID,若没有候选返回 None
        """
        if not candidates:
            return None
        loads = self.workload_by_user()
        best_id: str | None = None
        best_score: float = float("inf")
        for user_id, _name, capacity in candidates:
            cap = capacity if capacity > 0 else 10_000
            cur = loads.get(user_id, 0.0)
            score = cur / cap
            if score < best_score:
                best_score = score
                best_id = user_id
        return best_id

    def stats(self) -> dict[str, int]:
        total = len(self.items)
        by_status: dict[str, int] = {}
        for a in self.items.values():
            by_status[a.status.value] = by_status.get(a.status.value, 0) + 1
        return {
            "total": total,
            "by_status": by_status,
            "overdue": len(self.overdue()),
        }


__all__ = [
    "AssignmentStatus",
    "Assignment",
    "AssignmentTracker",
]
