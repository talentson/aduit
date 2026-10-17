"""Tests for Audit Workflow Engine - Batch 6 (Round 60)."""
from __future__ import annotations

import pytest

from app.workflow.approvals import (
    ApprovalChain,
    ApprovalDecision,
    ApprovalMode,
    Approver,
)
from app.workflow.assignments import AssignmentStatus, AssignmentTracker
from app.workflow.audit_log import WorkflowAuditLog
from app.workflow.checklist import (
    get_standard_checklist,
    list_checklists,
)
from app.workflow.engine import DEFAULT_DEFINITION, WorkflowEngine
from app.workflow.notifications import (
    get_notification_center,
)
from app.workflow.states import InvalidTransitionError, StateMachine
from app.workflow.types import (
    AuditStage,
    AuditState,
    StageStatus,
    Transition,
    WorkflowDefinition,
    WorkflowInstance,
)


# ─── Types ───
class TestTypes:
    def test_stage_enum(self):
        assert AuditStage.PROPOSAL.value == "proposal"
        assert AuditStage.CLOSED.value == "closed"
        assert len(list(AuditStage)) >= 10

    def test_transition(self):
        t = Transition(
            from_stage=AuditStage.PROPOSAL,
            to_stage=AuditStage.PREPARATION,
            required_role="lead",
        )
        d = t.to_dict()
        assert d["from"] == "proposal"
        assert d["to"] == "preparation"
        assert d["required_role"] == "lead"

    def test_workflow_definition(self):
        assert DEFAULT_DEFINITION.initial_stage == AuditStage.PROPOSAL
        assert AuditStage.CLOSED in DEFAULT_DEFINITION.terminal_stages
        assert len(DEFAULT_DEFINITION.transitions) >= 10

    def test_workflow_instance_progress(self):
        inst = WorkflowInstance(
            instance_id="i1",
            definition_id="standard_audit",
            project_name="测试",
        )
        assert inst.progress_percent() == 0.0
        from app.workflow.types import StageRecord
        rec = StageRecord(stage=AuditStage.PROPOSAL, status=StageStatus.COMPLETED)
        inst.add_record(rec)
        assert inst.progress_percent() == 1.0

    def test_find_path(self):
        # BFS 寻找 proposal → drafting
        path = DEFAULT_DEFINITION.find_path(AuditStage.DRAFTING)
        assert path is not None
        assert path[0].from_stage == AuditStage.PROPOSAL
        assert path[-1].to_stage == AuditStage.DRAFTING


# ─── States ───
class TestStates:
    def test_initial_transition(self):
        sm = StateMachine(definition=DEFAULT_DEFINITION)
        inst = WorkflowInstance(
            instance_id="i1", definition_id="standard_audit",
            current_stage=AuditStage.PROPOSAL,
        )
        assert sm.can_transition(inst, AuditStage.PREPARATION, role="auditor_lead")[0]

    def test_invalid_transition(self):
        sm = StateMachine(definition=DEFAULT_DEFINITION)
        inst = WorkflowInstance(
            instance_id="i1", definition_id="standard_audit",
            current_stage=AuditStage.PROPOSAL,
        )
        # 直接从 proposal 跳到 drafting 不允许
        assert not sm.can_transition(inst, AuditStage.DRAFTING, role="auditor_lead")[0]

    def test_role_required(self):
        sm = StateMachine(definition=DEFAULT_DEFINITION)
        inst = WorkflowInstance(
            instance_id="i1", definition_id="standard_audit",
            current_stage=AuditStage.PROPOSAL,
        )
        # 没有角色时,可以看到所有候选
        candidates = sm.available_transitions(inst)
        assert len(candidates) >= 1
        # 错误角色过滤
        candidates_filt = sm.available_transitions(inst, role="auditor")
        for t in candidates_filt:
            assert t.required_role in ("", "auditor")

    def test_transition_advance(self):
        sm = StateMachine(definition=DEFAULT_DEFINITION)
        inst = WorkflowInstance(
            instance_id="i1", definition_id="standard_audit",
            current_stage=AuditStage.PROPOSAL,
        )
        sm.transition(inst, AuditStage.PREPARATION, role="auditor_lead", actor="u1")
        assert inst.current_stage == AuditStage.PREPARATION

    def test_transition_raises(self):
        sm = StateMachine(definition=DEFAULT_DEFINITION)
        inst = WorkflowInstance(
            instance_id="i1", definition_id="standard_audit",
            current_stage=AuditStage.PROPOSAL,
        )
        with pytest.raises(InvalidTransitionError):
            sm.transition(inst, AuditStage.ISSUANCE)

    def test_terminal_mark(self):
        sm = StateMachine(definition=DEFAULT_DEFINITION)
        inst = WorkflowInstance(
            instance_id="i1", definition_id="standard_audit",
            current_stage=AuditStage.FOLLOW_UP,
        )
        assert inst.state != AuditState.COMPLETED
        # FOLLOW_UP → ARCHIVE 后,ARCHIVE 是终态,state 会自动置为 COMPLETED
        sm.transition(inst, AuditStage.ARCHIVE, role="auditor_lead")
        assert inst.state == AuditState.COMPLETED

    def test_guard(self):
        # 自定义带 guard 的工作流
        defn = WorkflowDefinition(
            id="custom", name="C", initial_stage=AuditStage.DRAFTING,
            terminal_stages=[AuditStage.ARCHIVE],
            transitions=[
                Transition(
                    from_stage=AuditStage.DRAFTING, to_stage=AuditStage.REVIEW,
                    required_role="auditor_lead", guard="has_findings",
                ),
            ],
        )
        sm = StateMachine(definition=defn)
        sm.register_guard("has_findings", lambda inst: len(inst.metadata.get("findings", [])) > 0)
        inst = WorkflowInstance(
            instance_id="i1", definition_id="custom",
            current_stage=AuditStage.DRAFTING,
        )
        # 没有 findings → 守卫拒绝
        ok, reason = sm.can_transition(inst, AuditStage.REVIEW, role="auditor_lead")
        assert not ok
        assert "不通过" in reason or "guard" in reason.lower()
        # 加上 findings → 通过
        inst.metadata["findings"] = [{"id": "f1"}]
        ok, _ = sm.can_transition(inst, AuditStage.REVIEW, role="auditor_lead")
        assert ok


# ─── Approvals ───
class TestApprovals:
    def test_create_sequential(self):
        chain = ApprovalChain()
        req = chain.create(
            request_id="R1", title="T",
            approvers=[Approver("u1"), Approver("u2")],
            mode=ApprovalMode.SEQUENTIAL,
        )
        assert len(req.records) == 2
        assert req.final_decision == ApprovalDecision.PENDING

    def test_sequential_approve(self):
        chain = ApprovalChain()
        chain.create(
            "R1", "T",
            approvers=[Approver("u1"), Approver("u2")],
            mode=ApprovalMode.SEQUENTIAL,
        )
        assert chain.decide("R1", "u1", ApprovalDecision.APPROVED)
        assert chain.decide("R1", "u2", ApprovalDecision.APPROVED)
        assert chain.get("R1").final_decision == ApprovalDecision.APPROVED

    def test_sequential_reject_short_circuit(self):
        chain = ApprovalChain()
        chain.create(
            "R1", "T",
            approvers=[Approver("u1"), Approver("u2")],
            mode=ApprovalMode.SEQUENTIAL,
        )
        chain.decide("R1", "u1", ApprovalDecision.REJECTED, "数据有误")
        req = chain.get("R1")
        assert req.final_decision == ApprovalDecision.REJECTED
        assert req.records[1].decision == ApprovalDecision.PENDING  # 第二人未触及

    def test_any_mode(self):
        chain = ApprovalChain()
        chain.create(
            "R1", "T",
            approvers=[Approver("u1"), Approver("u2")],
            mode=ApprovalMode.ANY,
        )
        chain.decide("R1", "u1", ApprovalDecision.APPROVED)
        req = chain.get("R1")
        assert req.final_decision == ApprovalDecision.APPROVED

    def test_parallel(self):
        chain = ApprovalChain()
        chain.create(
            "R1", "T",
            approvers=[Approver("u1"), Approver("u2")],
            mode=ApprovalMode.PARALLEL,
        )
        chain.decide("R1", "u1", ApprovalDecision.APPROVED)
        assert chain.get("R1").final_decision == ApprovalDecision.PENDING
        chain.decide("R1", "u2", ApprovalDecision.APPROVED)
        assert chain.get("R1").final_decision == ApprovalDecision.APPROVED

    def test_pending_for_user(self):
        chain = ApprovalChain()
        chain.create(
            "R1", "T1",
            approvers=[Approver("u1"), Approver("u2")],
            mode=ApprovalMode.SEQUENTIAL,
        )
        chain.create(
            "R2", "T2",
            approvers=[Approver("u1")],
        )
        u1_tasks = chain.pending_for_user("u1")
        assert len(u1_tasks) == 2  # R1 当前是 u1 待办;R2 也是

    def test_stats(self):
        chain = ApprovalChain()
        chain.create("R1", "T", approvers=[Approver("u1")])
        chain.create("R2", "T", approvers=[Approver("u1")])
        chain.decide("R1", "u1", ApprovalDecision.APPROVED)
        s = chain.stats()
        assert s["total"] == 2
        assert s["approved"] == 1
        assert s["pending"] == 1


# ─── Assignments ───
class TestAssignments:
    def test_assign_and_complete(self):
        t = AssignmentTracker()
        a = t.assign("A1", "现场取证", assignee="u1", workload=2)
        a.start()
        a.complete("完成")
        assert a.status == AssignmentStatus.COMPLETED

    def test_overdue(self):
        t = AssignmentTracker()
        t.assign("A1", "T", assignee="u1", deadline="2000-01-01T00:00:00Z")
        assert len(t.overdue()) == 1

    def test_workload_by_user(self):
        t = AssignmentTracker()
        t.assign("A1", "T", assignee="u1", workload=1)
        t.assign("A2", "T", assignee="u1", workload=2)
        t.assign("A3", "T", assignee="u2", workload=3)
        w = t.workload_by_user()
        assert w["u1"] == 3
        assert w["u2"] == 3

    def test_suggest_assignee(self):
        t = AssignmentTracker()
        # u1 已经 4 个工作量,u2 0,u3 2
        t.assign("A1", "T", assignee="u1", workload=4)
        t.assign("A2", "T", assignee="u3", workload=2)
        sug = t.suggest_assignee(
            role="auditor",
            candidates=[("u1", "User 1", 10), ("u2", "User 2", 10), ("u3", "User 3", 10)],
        )
        assert sug == "u2"  # 负载最低

    def test_stats(self):
        t = AssignmentTracker()
        t.assign("A1", "T")
        t.assign("A2", "T", deadline="2000-01-01T00:00:00Z")
        s = t.stats()
        assert s["total"] == 2
        assert s["overdue"] == 1


# ─── Notifications ───
class TestNotifications:
    def setup_method(self):
        # 每个测试前重置全局
        import app.workflow.notifications as mod
        mod._global_center = None

    def test_send_and_fetch(self):
        c = get_notification_center()
        c.send("T", "B", target_user="u1", event="e1")
        items = c.for_user("u1")
        assert len(items) == 1
        assert items[0].title == "T"

    def test_mark_read(self):
        c = get_notification_center()
        n = c.send("T", target_user="u1")
        assert c.mark_read(n.notification_id)
        assert c.unread_count("u1") == 0

    def test_subscribe(self):
        c = get_notification_center()
        received = []
        c.subscribe("evt", lambda n: received.append(n))
        c.send("T", event="evt")
        assert len(received) == 1

    def test_expired(self):
        c = get_notification_center()
        c.send("T", target_user="u1", ttl_seconds=-1)
        c.cleanup_expired()
        assert c.for_user("u1") == []


# ─── Audit Log ───
class TestAuditLog:
    def test_record_and_query(self):
        log = WorkflowAuditLog()
        e1 = log.record("u1", "login", target="t1")
        log.record("u2", "login", target="t2")
        items = log.query(actor="u1")
        assert len(items) == 1
        assert items[0].entry_id == e1.entry_id

    def test_stats(self):
        log = WorkflowAuditLog()
        log.record("u1", "login")
        log.record("u1", "login")
        log.record("u2", "export", success=False, error="perm")
        s = log.stats()
        assert s["total"] == 3
        assert s["failure"] == 1


# ─── Checklist ───
class TestChecklist:
    def test_standard(self):
        cl = get_standard_checklist()
        assert cl.id == "standard"
        assert len(cl.items) >= 10

    def test_by_category(self):
        cl = get_standard_checklist()
        cats = cl.by_category()
        assert "财务" in cats
        assert "合规" in cats

    def test_required(self):
        cl = get_standard_checklist()
        req = cl.required()
        assert all(r.required for r in req)

    def test_list(self):
        lst = list_checklists()
        assert len(lst) >= 1
        assert any(item["id"] == "standard" for item in lst)


# ─── Engine ───
class TestEngine:
    def setup_method(self):
        # 重置全局引擎
        import app.workflow.engine as mod
        mod._engine = None

    def test_create_instance(self):
        eng = WorkflowEngine()
        inst = eng.create_instance("P1", "项目1")
        assert inst.current_stage == AuditStage.PROPOSAL
        assert len(inst.history) == 1

    def test_full_lifecycle(self):
        eng = WorkflowEngine()
        inst = eng.create_instance("P1", "项目1")
        # proposal → preparation → fieldwork → drafting → review → approval → issuance → archive
        path = [
            (AuditStage.PREPARATION, "auditor_lead"),
            (AuditStage.FIELDWORK, "auditor_lead"),
            (AuditStage.DRAFTING, "auditor"),
            (AuditStage.REVIEW, "auditor_lead"),
            (AuditStage.APPROVAL, "reviewer"),
            (AuditStage.ISSUANCE, "approver"),
            (AuditStage.ARCHIVE, "auditor_lead"),
        ]
        for stage, role in path:
            eng.advance(inst.instance_id, stage, role=role, actor="u1")
        assert inst.current_stage == AuditStage.ARCHIVE
        assert inst.state == AuditState.COMPLETED
        assert len(inst.history) == 1 + len(path)  # 初始记录 + 推进记录

    def test_cancel(self):
        eng = WorkflowEngine()
        inst = eng.create_instance("P1", "项目1")
        eng.cancel(inst.instance_id, actor="admin", role="admin", reason="业务调整")
        assert inst.current_stage == AuditStage.CANCELLED

    def test_request_and_decide_approval(self):
        eng = WorkflowEngine()
        inst = eng.create_instance("P1")
        req_id = eng.request_approval(
            inst.instance_id, "立项审批",
            [Approver("u1"), Approver("u2")],
            mode=ApprovalMode.SEQUENTIAL,
        )
        eng.decide_approval(req_id, "u1", ApprovalDecision.APPROVED)
        eng.decide_approval(req_id, "u2", ApprovalDecision.APPROVED)
        req = eng.approvals.get(req_id)
        assert req.final_decision == ApprovalDecision.APPROVED

    def test_assign_task(self):
        eng = WorkflowEngine()
        inst = eng.create_instance("P1")
        asg_id = eng.assign_task(
            inst.instance_id, "现场取证", assignee="u1", deadline="2026-12-31T00:00:00Z",
        )
        assert eng.assignments.get(asg_id) is not None

    def test_summary(self):
        eng = WorkflowEngine()
        eng.create_instance("P1")
        s = eng.summary()
        assert s["instances"] == 1
        assert "approvals" in s


# ─── Imports ───
class TestImports:
    def test_all_imports(self):
        from app.workflow import (
            STANDARD_CHECKLIST,
            ApprovalChain,
            AssignmentTracker,
            AuditLogEntry,
            AuditStage,
            AuditState,
            ChecklistItem,
            ChecklistTemplate,
            InvalidTransitionError,
            Notification,
            NotificationCenter,
            NotificationLevel,
            StateMachine,
            WorkflowAuditLog,
            WorkflowEngine,
            get_standard_checklist,
            get_workflow_engine,
        )
        assert all([
            AuditStage, AuditState, ApprovalChain, AssignmentTracker,
            Notification, NotificationCenter, NotificationLevel,
            AuditLogEntry, WorkflowAuditLog,
            ChecklistItem, ChecklistTemplate,
            STANDARD_CHECKLIST, get_standard_checklist,
            StateMachine, InvalidTransitionError,
            WorkflowEngine, get_workflow_engine,
        ])
