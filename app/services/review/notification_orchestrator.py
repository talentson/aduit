from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, Any, List
from enum import Enum
from app.services.notification.dispatcher import notification_dispatcher
from app.services.notification.base import Message, Priority
from app.core.logger import logger


class ReviewEventType(str, Enum):
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    REJECTED = "rejected"
    ESCALATED = "escalated"


@dataclass
class ReviewEvent:
    event_type: ReviewEventType
    review_id: str
    review_type: str
    assignee: str = ""
    reviewer: str = ""
    task_name: str = ""
    deadline: str = ""
    context: Dict[str, Any] = field(default_factory=dict)


class WorkflowNotifier(ABC):
    @property
    @abstractmethod
    def workflow_type(self) -> str:
        ...

    async def on_assigned(self, event: ReviewEvent) -> None:
        await notification_dispatcher.dispatch(Message(
            title=f"审查分配: {event.task_name}",
            content=f"审查ID: {event.review_id}\n分配: {event.assignee}\n截止: {event.deadline}",
            recipients=[event.assignee],
            priority=Priority.NORMAL,
            template="review_assigned",
            template_vars={"task_name": event.task_name, "assignee": event.assignee, "deadline": event.deadline},
        ))

    async def on_completed(self, event: ReviewEvent) -> None:
        await notification_dispatcher.dispatch(Message(
            title=f"审查完成: {event.task_name}",
            content=f"审查ID: {event.review_id} 已完成",
            priority=Priority.NORMAL,
        ))

    async def on_rejected(self, event: ReviewEvent) -> None:
        await notification_dispatcher.dispatch(Message(
            title=f"审查驳回: {event.task_name}",
            content=f"审查ID: {event.review_id} 已驳回",
            priority=Priority.HIGH,
        ))

    async def on_escalated(self, event: ReviewEvent) -> None:
        await notification_dispatcher.dispatch(Message(
            title=f"审查升级: {event.task_name}",
            content=f"审查ID: {event.review_id} 已升级处理",
            priority=Priority.HIGH,
            channel_hints=["email", "webhook"],
        ))


class NotificationOrchestrator:
    def __init__(self):
        self._workflows: Dict[str, WorkflowNotifier] = {}
        self._ensure_workflows()

    def _ensure_workflows(self):
        from app.services.review.workflows import AuditReviewNotifier, BidReviewNotifier, QualityReviewNotifier
        for cls in [AuditReviewNotifier, BidReviewNotifier, QualityReviewNotifier]:
            try:
                wf = cls()
                self._workflows[wf.workflow_type] = wf
                logger.info(f"Registered review workflow: {wf.workflow_type}")
            except Exception as e:
                logger.warning(f"Failed to register {cls.__name__}: {e}")

    async def handle_event(self, event: ReviewEvent) -> None:
        wf = self._workflows.get(event.review_type)
        if not wf:
            wf = self._workflows.get("audit_review", None)
            if not wf:
                return
        handler_map = {
            ReviewEventType.ASSIGNED: wf.on_assigned,
            ReviewEventType.COMPLETED: wf.on_completed,
            ReviewEventType.REJECTED: wf.on_rejected,
            ReviewEventType.ESCALATED: wf.on_escalated,
        }
        handler = handler_map.get(event.event_type)
        if handler:
            try:
                await handler(event)
            except Exception as e:
                logger.error(f"Workflow handler failed: {e}")


review_orchestrator = NotificationOrchestrator()