"""审批链 - Round 52。

多级审批支持,顺序/并行/或签三种模式。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any


class ApprovalMode(str, Enum):
    """审批模式。"""

    SEQUENTIAL = "sequential"   # 顺序:每个审批人都需通过
    PARALLEL = "parallel"       # 并行:所有审批人同时审
    ANY = "any"                 # 或签:任一审批人通过即可


class ApprovalDecision(str, Enum):
    """审批决定。"""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    ABSTAINED = "abstained"


@dataclass
class Approver:
    """单个审批人。"""

    user_id: str
    role: str = ""
    name: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"user_id": self.user_id, "role": self.role, "name": self.name}


@dataclass
class ApprovalRecord:
    """单个审批记录。"""

    approver: Approver
    decision: ApprovalDecision = ApprovalDecision.PENDING
    comment: str = ""
    decided_at: str = ""

    def decide(self, decision: ApprovalDecision, comment: str = "") -> None:
        self.decision = decision
        self.comment = comment
        self.decided_at = datetime.now(UTC).isoformat()

    def to_dict(self) -> dict[str, Any]:
        return {
            "approver": self.approver.to_dict(),
            "decision": self.decision.value,
            "comment": self.comment,
            "decided_at": self.decided_at,
        }


@dataclass
class ApprovalRequest:
    """审批请求。"""

    request_id: str
    title: str
    description: str = ""
    payload: dict = field(default_factory=dict)
    mode: ApprovalMode = ApprovalMode.SEQUENTIAL
    approvers: list[Approver] = field(default_factory=list)
    records: list[ApprovalRecord] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    completed_at: str = ""
    final_decision: ApprovalDecision = ApprovalDecision.PENDING

    def init_records(self) -> None:
        """根据审批人列表初始化记录。"""
        if not self.records and self.approvers:
            self.records = [ApprovalRecord(approver=a) for a in self.approvers]

    def decide(
        self,
        user_id: str,
        decision: ApprovalDecision,
        comment: str = "",
    ) -> bool:
        """由指定用户做出决定。返回是否成功。"""
        if self.final_decision != ApprovalDecision.PENDING:
            return False
        if not self.records:
            self.init_records()
        if self.mode == ApprovalMode.SEQUENTIAL:
            # 找下一个待审的人
            for r in self.records:
                if r.decision == ApprovalDecision.PENDING:
                    if r.approver.user_id != user_id:
                        return False
                    r.decide(decision, comment)
                    break
        else:
            # 并行/或签:任意人决定即可
            for r in self.records:
                if r.approver.user_id == user_id and r.decision == ApprovalDecision.PENDING:
                    r.decide(decision, comment)
                    break
        self._recompute_final()
        return True

    def _recompute_final(self) -> None:
        """根据模式与各人决定计算最终结果。"""
        if self.mode == ApprovalMode.ANY:
            # 任一通过 → 通过
            if any(r.decision == ApprovalDecision.APPROVED for r in self.records):
                self.final_decision = ApprovalDecision.APPROVED
            elif all(r.decision == ApprovalDecision.REJECTED for r in self.records):
                self.final_decision = ApprovalDecision.REJECTED
        elif self.mode == ApprovalMode.SEQUENTIAL:
            if any(r.decision == ApprovalDecision.REJECTED for r in self.records):
                self.final_decision = ApprovalDecision.REJECTED
            elif all(r.decision == ApprovalDecision.APPROVED for r in self.records):
                self.final_decision = ApprovalDecision.APPROVED
        else:  # PARALLEL
            if all(r.decision == ApprovalDecision.APPROVED for r in self.records):
                self.final_decision = ApprovalDecision.APPROVED
            elif any(r.decision == ApprovalDecision.REJECTED for r in self.records):
                self.final_decision = ApprovalDecision.REJECTED
        if self.final_decision in (ApprovalDecision.APPROVED, ApprovalDecision.REJECTED):
            self.completed_at = datetime.now(UTC).isoformat()

    def progress(self) -> float:
        """审批进度 0.0~1.0。"""
        if not self.records:
            return 0.0
        done = sum(
            1
            for r in self.records
            if r.decision in (ApprovalDecision.APPROVED, ApprovalDecision.REJECTED)
        )
        return done / len(self.records)

    def to_dict(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "title": self.title,
            "description": self.description,
            "mode": self.mode.value,
            "approvers": [a.to_dict() for a in self.approvers],
            "records": [r.to_dict() for r in self.records],
            "final_decision": self.final_decision.value,
            "progress": round(self.progress(), 3),
            "created_at": self.created_at,
            "completed_at": self.completed_at,
        }


@dataclass
class ApprovalChain:
    """审批链注册中心 - 跟踪所有审批请求。"""

    requests: dict[str, ApprovalRequest] = field(default_factory=dict)

    def create(
        self,
        request_id: str,
        title: str,
        approvers: list[Approver],
        mode: ApprovalMode = ApprovalMode.SEQUENTIAL,
        description: str = "",
        payload: dict | None = None,
    ) -> ApprovalRequest:
        """创建审批请求。"""
        req = ApprovalRequest(
            request_id=request_id,
            title=title,
            description=description,
            payload=payload or {},
            mode=mode,
            approvers=approvers,
        )
        req.init_records()
        self.requests[request_id] = req
        return req

    def get(self, request_id: str) -> ApprovalRequest | None:
        return self.requests.get(request_id)

    def decide(
        self,
        request_id: str,
        user_id: str,
        decision: ApprovalDecision,
        comment: str = "",
    ) -> bool:
        req = self.requests.get(request_id)
        if not req:
            return False
        return req.decide(user_id, decision, comment)

    def pending_for_user(self, user_id: str) -> list[ApprovalRequest]:
        """获取某用户待办的审批。"""
        result: list[ApprovalRequest] = []
        for req in self.requests.values():
            if req.final_decision != ApprovalDecision.PENDING:
                continue
            for r in req.records:
                if r.decision != ApprovalDecision.PENDING:
                    continue
                if r.approver.user_id == user_id:
                    result.append(req)
                    break
        return result

    def stats(self) -> dict[str, int]:
        """审批统计。"""
        total = len(self.requests)
        approved = sum(1 for r in self.requests.values() if r.final_decision == ApprovalDecision.APPROVED)
        rejected = sum(1 for r in self.requests.values() if r.final_decision == ApprovalDecision.REJECTED)
        pending = total - approved - rejected
        return {
            "total": total,
            "approved": approved,
            "rejected": rejected,
            "pending": pending,
        }


__all__ = [
    "ApprovalMode",
    "ApprovalDecision",
    "Approver",
    "ApprovalRecord",
    "ApprovalRequest",
    "ApprovalChain",
]
