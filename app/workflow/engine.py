"""工作流引擎主入口 - Round 57。

聚合状态机、审批、分配、通知、审计日志,
提供高层 API 驱动审计项目从立项到归档的全过程。
"""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from typing import Any

from app.workflow.approvals import (
    ApprovalChain,
    ApprovalDecision,
    ApprovalMode,
    Approver,
)
from app.workflow.assignments import AssignmentTracker
from app.workflow.audit_log import WorkflowAuditLog
from app.workflow.notifications import (
    NotificationCenter,
    NotificationLevel,
    get_notification_center,
)
from app.workflow.states import StateMachine
from app.workflow.types import (
    AuditStage,
    AuditState,
    StageRecord,
    StageStatus,
    Transition,
    WorkflowDefinition,
    WorkflowInstance,
)


# 默认标准审计工作流定义
DEFAULT_DEFINITION = WorkflowDefinition(
    id="standard_audit",
    name="标准审计工作流",
    description="覆盖立项→审前→实施→报告→复核→审批→下达→跟踪→归档全流程",
    initial_stage=AuditStage.PROPOSAL,
    terminal_stages=[AuditStage.CLOSED, AuditStage.CANCELLED, AuditStage.ARCHIVE],
    transitions=[
        Transition(
            from_stage=AuditStage.PROPOSAL, to_stage=AuditStage.PREPARATION,
            required_role="auditor_lead", event="approve_proposal",
            description="立项审批通过,进入审前准备",
        ),
        Transition(
            from_stage=AuditStage.PREPARATION, to_stage=AuditStage.FIELDWORK,
            required_role="auditor_lead", event="start_fieldwork",
            description="审前准备完成,启动现场实施",
        ),
        Transition(
            from_stage=AuditStage.FIELDWORK, to_stage=AuditStage.DRAFTING,
            required_role="auditor", event="submit_draft",
            description="现场实施结束,提交报告草稿",
        ),
        Transition(
            from_stage=AuditStage.DRAFTING, to_stage=AuditStage.REVIEW,
            required_role="auditor_lead", event="submit_review",
            description="报告草稿提交复核",
        ),
        Transition(
            from_stage=AuditStage.REVIEW, to_stage=AuditStage.APPROVAL,
            required_role="reviewer", event="pass_review",
            description="复核通过,提交审批",
        ),
        Transition(
            from_stage=AuditStage.REVIEW, to_stage=AuditStage.DRAFTING,
            required_role="reviewer", event="reject_review",
            description="复核不通过,退回起草",
        ),
        Transition(
            from_stage=AuditStage.APPROVAL, to_stage=AuditStage.ISSUANCE,
            required_role="approver", event="approve",
            description="审批通过,出具报告",
        ),
        Transition(
            from_stage=AuditStage.APPROVAL, to_stage=AuditStage.DRAFTING,
            required_role="approver", event="reject",
            description="审批不通过,退回修改",
        ),
        Transition(
            from_stage=AuditStage.ISSUANCE, to_stage=AuditStage.FOLLOW_UP,
            required_role="auditor_lead", event="open_followup",
            description="下达后开启跟踪审计",
        ),
        Transition(
            from_stage=AuditStage.ISSUANCE, to_stage=AuditStage.ARCHIVE,
            required_role="auditor_lead", event="archive",
            description="直接归档(无需跟踪)",
        ),
        Transition(
            from_stage=AuditStage.FOLLOW_UP, to_stage=AuditStage.ARCHIVE,
            required_role="auditor_lead", event="archive",
            description="跟踪审计完成,归档",
        ),
        # 任意阶段允许取消
        *[
            Transition(
                from_stage=s, to_stage=AuditStage.CANCELLED,
                required_role="admin", event="cancel",
                description="取消审计项目",
            )
            for s in AuditStage
            if s not in (AuditStage.CLOSED, AuditStage.CANCELLED, AuditStage.ARCHIVE)
        ],
    ],
)


@dataclass
class WorkflowEngine:
    """审计工作流引擎。

    组件:
      - state_machine: 状态机实例
      - approvals: 审批链
      - assignments: 任务分配
      - notifications: 通知中心
      - audit_log: 审计日志
    """

    state_machine: StateMachine = field(
        default_factory=lambda: StateMachine(definition=DEFAULT_DEFINITION)
    )
    approvals: ApprovalChain = field(default_factory=ApprovalChain)
    assignments: AssignmentTracker = field(default_factory=AssignmentTracker)
    notifications: NotificationCenter = field(default_factory=get_notification_center)
    audit_log: WorkflowAuditLog = field(default_factory=WorkflowAuditLog)
    _instances: dict[str, WorkflowInstance] = field(default_factory=dict)
    _lock: threading.RLock = field(default_factory=threading.RLock)

    def create_instance(
        self,
        project_id: str,
        project_name: str = "",
        definition_id: str = "standard_audit",
    ) -> WorkflowInstance:
        """创建新的工作流实例。"""
        inst = WorkflowInstance(
            instance_id=str(uuid.uuid4()),
            definition_id=definition_id,
            project_id=project_id,
            project_name=project_name,
            current_stage=self.state_machine.definition.initial_stage,
        )
        inst.add_record(StageRecord(stage=inst.current_stage, status=StageStatus.IN_PROGRESS))
        with self._lock:
            self._instances[inst.instance_id] = inst
        self.audit_log.record(
            actor="system", action="workflow.create",
            target=inst.instance_id,
            metadata={"project_id": project_id, "stage": inst.current_stage.value},
        )
        return inst

    def get_instance(self, instance_id: str) -> WorkflowInstance | None:
        return self._instances.get(instance_id)

    def list_instances(self) -> list[WorkflowInstance]:
        return list(self._instances.values())

    def advance(
        self,
        instance_id: str,
        target: AuditStage,
        actor: str = "",
        role: str = "",
        note: str = "",
    ) -> WorkflowInstance:
        """推进到目标阶段。"""
        inst = self._instances.get(instance_id)
        if not inst:
            raise KeyError(f"实例不存在: {instance_id}")
        prev = inst.current_stage
        t = self.state_machine.transition(inst, target, role=role, actor=actor)
        # 关闭前一阶段记录
        if inst.history:
            last = inst.history[-1]
            if last.stage == prev and last.status == StageStatus.IN_PROGRESS:
                last.mark_completed(note=f"→ {target.value}")
        # 添加新阶段记录
        rec = StageRecord(stage=target, status=StageStatus.IN_PROGRESS, assignee=actor)
        inst.add_record(rec)
        self.audit_log.record(
            actor=actor or "system",
            action="workflow.advance",
            target=instance_id,
            metadata={"from": prev.value, "to": target.value, "event": t.event},
        )
        self.notifications.send(
            title=f"项目 {inst.project_name} 推进到 {target.value}",
            body=note or t.description,
            level=NotificationLevel.INFO,
            target_user=inst.metadata.get("owner", ""),
            event="workflow.advance",
            metadata={"instance_id": instance_id, "from": prev.value, "to": target.value},
        )
        return inst

    def cancel(
        self,
        instance_id: str,
        actor: str = "",
        role: str = "admin",
        reason: str = "",
    ) -> WorkflowInstance:
        """取消实例。"""
        return self.advance(
            instance_id, AuditStage.CANCELLED,
            actor=actor, role=role, note=reason or "取消",
        )

    def request_approval(
        self,
        instance_id: str,
        title: str,
        approvers: list[Approver],
        mode: ApprovalMode = ApprovalMode.SEQUENTIAL,
        actor: str = "",
    ) -> str:
        """为实例创建一条审批请求。返回 request_id。"""
        req_id = f"AR-{uuid.uuid4().hex[:8]}"
        self.approvals.create(
            request_id=req_id,
            title=f"[{instance_id[:8]}] {title}",
            approvers=approvers,
            mode=mode,
            description=f"审计工作流 {instance_id} 触发的审批",
            payload={"instance_id": instance_id, "actor": actor},
        )
        self.audit_log.record(
            actor=actor or "system",
            action="approval.create",
            target=req_id,
            metadata={"instance_id": instance_id, "mode": mode.value, "approvers": [a.user_id for a in approvers]},
        )
        for a in approvers:
            self.notifications.send(
                title=f"待审批: {title}",
                body=f"来自审计项目 {instance_id}",
                level=NotificationLevel.WARNING,
                target_user=a.user_id,
                event="approval.requested",
                metadata={"request_id": req_id, "instance_id": instance_id},
            )
        return req_id

    def decide_approval(
        self,
        request_id: str,
        user_id: str,
        decision: ApprovalDecision,
        comment: str = "",
    ) -> bool:
        ok = self.approvals.decide(request_id, user_id, decision, comment)
        if ok:
            self.audit_log.record(
                actor=user_id,
                action=f"approval.{decision.value}",
                target=request_id,
                metadata={"comment": comment},
            )
        return ok

    def assign_task(
        self,
        instance_id: str,
        task: str,
        assignee: str = "",
        role: str = "",
        deadline: str = "",
        actor: str = "",
    ) -> str:
        """分配任务并通知。"""
        assignment_id = f"AS-{uuid.uuid4().hex[:8]}"
        self.assignments.assign(
            assignment_id=assignment_id,
            task=task,
            assignee=assignee,
            role=role,
            deadline=deadline,
            metadata={"instance_id": instance_id, "actor": actor},
        )
        self.audit_log.record(
            actor=actor or "system",
            action="task.assign",
            target=assignment_id,
            metadata={"instance_id": instance_id, "assignee": assignee},
        )
        if assignee:
            self.notifications.send(
                title=f"新任务: {task}",
                body=f"截止:{deadline or '无'}",
                level=NotificationLevel.INFO,
                target_user=assignee,
                event="task.assigned",
                metadata={"assignment_id": assignment_id, "instance_id": instance_id},
            )
        return assignment_id

    def summary(self) -> dict[str, Any]:
        """引擎整体摘要。"""
        return {
            "instances": len(self._instances),
            "approvals": self.approvals.stats(),
            "assignments": self.assignments.stats(),
            "notifications": self.notifications.stats(),
            "audit_log": self.audit_log.stats(),
        }


# 全局单例
_engine: WorkflowEngine | None = None
_engine_lock = threading.Lock()


def get_workflow_engine() -> WorkflowEngine:
    """获取全局工作流引擎。"""
    global _engine
    with _engine_lock:
        if _engine is None:
            _engine = WorkflowEngine()
        return _engine


__all__ = [
    "DEFAULT_DEFINITION",
    "WorkflowEngine",
    "get_workflow_engine",
]
