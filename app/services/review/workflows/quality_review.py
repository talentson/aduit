from app.services.review.notification_orchestrator import WorkflowNotifier


class QualityReviewNotifier(WorkflowNotifier):
    @property
    def workflow_type(self) -> str:
        return "quality_review"