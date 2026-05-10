from app.services.review.notification_orchestrator import review_orchestrator, ReviewEvent, ReviewEventType


async def trigger_assigned(review_id: str, review_type: str, assignee: str, task_name: str = "", deadline: str = ""):
    await review_orchestrator.handle_event(ReviewEvent(
        event_type=ReviewEventType.ASSIGNED,
        review_id=review_id,
        review_type=review_type,
        assignee=assignee,
        task_name=task_name or review_id,
        deadline=deadline,
    ))


async def trigger_completed(review_id: str, review_type: str, reviewer: str = "", task_name: str = ""):
    await review_orchestrator.handle_event(ReviewEvent(
        event_type=ReviewEventType.COMPLETED,
        review_id=review_id,
        review_type=review_type,
        reviewer=reviewer,
        task_name=task_name or review_id,
    ))