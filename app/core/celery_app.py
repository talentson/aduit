"""
Celery Configuration for Async Task Processing
Implements task queues with priority support and retry strategies
"""

from celery import Celery
from celery.schedules import crontab
from kombu import Queue

from app.core.config import settings

# Create Celery app
celery_app = Celery(
    "audit_tasks",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=[
        "app.tasks.document_tasks",
        "app.tasks.analysis_tasks",
        "app.tasks.report_tasks",
        "app.tasks.maintenance_tasks",
    ],
)

# Celery configuration
celery_app.conf.update(
    # Task settings
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=True,
    
    # Task result settings
    result_expires=86400,  # 24 hours
    result_backend_transport_options={
        "master_name": "mymaster",
    },
    
    # Task execution settings
    task_acks_late=True,  # Acknowledge after task completes
    task_reject_on_worker_lost=True,
    task_track_started=True,
    
    # Retry settings
    task_default_retry_delay=60,  # 1 minute
    task_max_retries=3,
    
    # Worker settings
    worker_prefetch_multiplier=1,  # One task per worker at a time
    worker_concurrency=4,  # Number of concurrent workers
    worker_max_tasks_per_child=100,  # Restart worker after 100 tasks
    
    # Task routing
    task_queues=(
        Queue("high_priority", routing_key="high"),
        Queue("normal_priority", routing_key="normal"),
        Queue("low_priority", routing_key="low"),
    ),
    
    task_default_queue="normal_priority",
    task_default_routing_key="normal",
    
    # Task routes
    task_routes={
        "app.tasks.analysis_tasks.*": {"queue": "high_priority"},
        "app.tasks.document_tasks.*": {"queue": "normal_priority"},
        "app.tasks.report_tasks.*": {"queue": "normal_priority"},
        "app.tasks.maintenance_tasks.*": {"queue": "low_priority"},
    },
    
    # Task priorities (0-9, higher is more priority)
    task_queue_max_priority={
        "high_priority": 9,
        "normal_priority": 5,
        "low_priority": 1,
    },
    
    # Beat schedule for periodic tasks
    beat_schedule={
        "cleanup-expired-tasks": {
            "task": "app.tasks.maintenance_tasks.cleanup_expired_tasks",
            "schedule": crontab(hour=2, minute=0),  # Daily at 2 AM
        },
        "cache-cleanup": {
            "task": "app.tasks.maintenance_tasks.cache_cleanup",
            "schedule": crontab(minute="*/30"),  # Every 30 minutes
        },
        "health-check": {
            "task": "app.tasks.maintenance_tasks.health_check",
            "schedule": crontab(minute="*/5"),  # Every 5 minutes
        },
    },
)


# Task base class with common functionality
class BaseTask(celery_app.Task):
    """Base task class with retry and logging support"""

    def on_retry(self, exc, task_id, args, kwargs, einfo):
        """Called when task is retried"""
        from app.core.logger import logger
        logger.warning(
            f"Task {self.name} retrying (attempt {self.request.retries + 1}/{self.max_retries})",
            task_id=task_id,
            error=str(exc),
        )

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        """Called when task fails"""
        from app.core.logger import logger
        logger.error(
            f"Task {self.name} failed",
            task_id=task_id,
            error=str(exc),
            traceback=str(einfo),
        )

    def on_success(self, retval, task_id, args, kwargs):
        """Called when task succeeds"""
        from app.core.logger import logger
        logger.info(
            f"Task {self.name} completed successfully",
            task_id=task_id,
        )


# Set base task class
celery_app.Task = BaseTask
