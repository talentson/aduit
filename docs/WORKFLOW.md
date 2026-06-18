# 工作流引擎契约（WORKFLOW）

> 版本：v1 (R57) | 来源：QW-7

## 模块清单

```
app/workflow/
├── __init__.py         # 公共导出（AuditStage / StateMachine / WorkflowEngine 等）
├── types.py            # AuditStage / StageStatus / AuditState / Transition / WorkflowDefinition / StageRecord / WorkflowInstance
├── states.py           # StateMachine + InvalidTransitionError
├── engine.py           # WorkflowEngine 全局单例（get_workflow_engine）
├── approvals.py        # ApprovalChain / ApprovalDecision / ApprovalMode / Approver
├── assignments.py      # AssignmentTracker / Assignment
├── notifications.py    # NotificationCenter / Notification / NotificationLevel
├── checklist.py        # ChecklistItem / ChecklistTemplate / STANDARD_CHECKLIST
└── audit_log.py        # WorkflowAuditLog / AuditLogEntry
```

## 状态机

完整生命周期：**11 状态**（`AuditStage`）+ **5 状态值**（`AuditState`）。

### AuditStage（11 个）

| 枚举值 | 中文 | 入口触发 | 出口触发 | 终态 |
|---|---|---|---|---|
| `proposal` | 立项 | 创建项目 / `workflow.create` | `approve_proposal` | 否 |
| `preparation` | 审前准备 | `approve_proposal` | `start_fieldwork` | 否 |
| `fieldwork` | 现场实施 | `start_fieldwork` | `submit_draft` | 否 |
| `drafting` | 报告起草 | `submit_draft` / `reject_review` / `reject` | `submit_review` | 否 |
| `review` | 复核 | `submit_review` | `pass_review` / `reject_review` | 否 |
| `approval` | 审批 | `pass_review` | `approve` / `reject` | 否 |
| `issuance` | 下达 | `approve` | `open_followup` / `archive` | 否 |
| `follow_up` | 跟踪审计 | `open_followup` | `archive` | 否 |
| `archive` | 归档 | `archive` | — | 是 |
| `closed` | 关闭 | — | — | 是 |
| `cancelled` | 取消 | `cancel`（任意非终态） | — | 是 |

终态集（`WorkflowDefinition.terminal_stages`）：`[ARCHIVE, CLOSED, CANCELLED]`。

### StageStatus（5 个）

`pending` / `in_progress` / `blocked` / `completed` / `skipped`。

### AuditState（4 个，粗粒度实例状态）

`active` / `paused` / `completed` / `cancelled`。

## 角色（5 个）

`Transition.required_role` 共 5 种：

| 角色 | 可触发事件 |
|---|---|
| `auditor_lead` | `approve_proposal` / `start_fieldwork` / `submit_review` / `open_followup` / `archive` |
| `auditor` | `submit_draft` |
| `reviewer` | `pass_review` / `reject_review` |
| `approver` | `approve` / `reject` |
| `admin` | `cancel`（任意非终态阶段） |

## 事件（10 个）

`Transition.event` 字段枚举：

`approve_proposal` / `start_fieldwork` / `submit_draft` / `submit_review` / `pass_review` / `reject_review` / `approve` / `reject` / `open_followup` / `archive` / `cancel`（11 个；其中 `archive` 在两处复用，独立事件名 10 + `cancel`）。

## 转换图

```text
                  approve_proposal
   PROPOSAL ────────────────────────► PREPARATION
                                         │
                                start_fieldwork
                                         ▼
                                     FIELDWORK
                                         │
                                submit_draft
                                         ▼
                                     DRAFTING ◄────────────┐
                                         │                  │
                                submit_review               │ reject / reject_review
                                         ▼                  │
                                      REVIEW ───────────────┘
                                         │
                                  pass_review
                                         ▼
                                      APPROVAL
                                         │
                                       approve
                                         ▼
                                      ISSUANCE
                                    │          │
                            open_followup     archive
                                    │          │
                                    ▼          ▼
                                 FOLLOW_UP    ARCHIVE
                                    │          ▲
                                 archive       │
                                    └──────────┘
   （任意非终态）admin → cancel → CANCELLED
```

## 核心数据契约

```python
class AuditStage(str, Enum):        # 11 值，见上表
class StageStatus(str, Enum):       # pending | in_progress | blocked | completed | skipped
class AuditState(str, Enum):        # active | paused | completed | cancelled

@dataclass
class Transition:
    from_stage: AuditStage
    to_stage: AuditStage
    required_role: str = ""        # 触发该转换所需的角色
    guard: str = ""                # 守卫名称（已注册到 StateMachine._guard_registry）
    event: str = ""                # 触发事件名
    description: str = ""

@dataclass
class WorkflowDefinition:
    id: str                        # 默认 "standard_audit"
    name: str
    description: str = ""
    initial_stage: AuditStage = AuditStage.PROPOSAL
    terminal_stages: list[AuditStage] = [ARCHIVE, CLOSED, CANCELLED]
    transitions: list[Transition]
    version: str = "1.0"

@dataclass
class StageRecord:
    stage: AuditStage
    status: StageStatus = PENDING
    entered_at: str                # ISO 8601 UTC
    completed_at: str = ""
    assignee: str = ""
    note: str = ""
    metadata: dict = {}

@dataclass
class WorkflowInstance:
    instance_id: str               # UUID
    definition_id: str             # 默认 "standard_audit"
    project_id: str = ""
    project_name: str = ""
    state: AuditState = ACTIVE
    current_stage: AuditStage = PROPOSAL
    history: list[StageRecord]
    created_at: str
    updated_at: str
    metadata: dict = {}
```

## 引擎 API（`app.workflow.engine.WorkflowEngine`）

```python
def get_workflow_engine() -> WorkflowEngine: ...   # 进程级单例（threading.RLock 保护）

engine.create_instance(project_id, project_name="", definition_id="standard_audit") -> WorkflowInstance
engine.get_instance(instance_id) -> WorkflowInstance | None
engine.list_instances() -> list[WorkflowInstance]
engine.advance(instance_id, target: AuditStage, actor="", role="", note="") -> WorkflowInstance
engine.cancel(instance_id, actor="", role="admin", reason="") -> WorkflowInstance
engine.request_approval(instance_id, title, approvers: list[Approver],
                        mode: ApprovalMode = SEQUENTIAL, actor="") -> str   # 返回 request_id
engine.decide_approval(request_id, user_id, decision: ApprovalDecision, comment="") -> bool
engine.assign_task(instance_id, task, assignee="", role="", deadline="", actor="") -> str
engine.summary() -> dict     # 整体摘要：instances / approvals / assignments / notifications / audit_log
```

## 状态机 API（`app.workflow.states.StateMachine`）

```python
sm = StateMachine(definition=DEFAULT_DEFINITION)
sm.register_guard(name: str, func: Callable[..., bool]) -> None
sm.available_transitions(instance, role="") -> list[Transition]
sm.can_transition(instance, target: AuditStage, role="") -> tuple[bool, str]
sm.transition(instance, target: AuditStage, role="", actor="") -> Transition
sm.is_terminal(stage: AuditStage) -> bool
sm.to_dict() -> dict
```

## 事件流

```text
workflow.create
   └─► audit_log.record (workflow.create)
advance(instance, target, role, actor)
   ├─► state_machine.transition
   ├─► StageRecord.mark_completed (前一阶段)
   ├─► StageRecord (新阶段 IN_PROGRESS)
   ├─► audit_log.record (workflow.advance)
   └─► notifications.send (workflow.advance)
request_approval
   ├─► approvals.create
   ├─► audit_log.record (approval.create)
   └─► notifications.send (approval.requested)
decide_approval
   └─► audit_log.record (approval.{decision})
assign_task
   ├─► assignments.assign
   ├─► audit_log.record (task.assign)
   └─► notifications.send (task.assigned)
```

## 错误码

| 异常 / 失败标识 | 含义 | 抛出位置 |
|---|---|---|
| `InvalidTransitionError` | 非法状态转换 / 守卫失败 / 工作流已完成或已取消 | `states.StateMachine.transition` |
| `KeyError("实例不存在: {id}")` | 实例 ID 不存在 | `engine.WorkflowEngine.advance` |
| `ApprovalDecision` not found | 未知审批人 / 重复决策 | `approvals.ApprovalChain.decide` |
| 角色不匹配 | `Transition.required_role != current_role`（被 `can_transition` 过滤） | `states.StateMachine.can_transition` |

## 单元边界

- 状态机保持**纯内存**；持久化由 `app.workflow.audit_log.WorkflowAuditLog` 承担。
- 审批链 / 任务分配 / 通知均通过 `WorkflowEngine` 协调；组件可直接注入（`StateMachine`/`ApprovalChain`/`AssignmentTracker`/`NotificationCenter`/`WorkflowAuditLog` 全部支持依赖注入）。
- 全局单例 `get_workflow_engine()` 内部使用 `threading.Lock` + `RLock` 保证并发安全。
