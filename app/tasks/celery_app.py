"""
Celery应用配置
基于Redis的分布式任务调度系统
"""

from celery import Celery
from celery.schedules import crontab
from kombu import Queue
from typing import Dict, Any
import os

from app.core.config import settings

# 从环境变量获取Redis配置
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

# 创建Celery应用
celery_app = Celery(
    "audit_system",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=[
        "app.tasks.audit_tasks",
        "app.tasks.report_tasks",
        "app.tasks.index_tasks",
        "app.tasks.document_tasks",
        "app.tasks.rectification_tasks",
    ],
)

# Celery核心配置
celery_app.conf.update(
    # 序列化配置
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=True,
    
    # 结果后端配置
    result_expires=86400,  # 24小时
    result_backend_transport_options={
        "master_name": "mymaster",
    },
    
    # 任务执行配置
    task_acks_late=True,  # 任务完成后才确认
    task_reject_on_worker_lost=True,
    task_track_started=True,
    
    # 重试策略
    task_default_retry_delay=60,  # 1分钟
    task_max_retries=3,
    
    # Worker配置
    worker_prefetch_multiplier=1,  # 每个worker一次只处理一个任务
    worker_concurrency=4,  # 并发worker数量
    worker_max_tasks_per_child=100,  # 处理100个任务后重启worker
    
    # 优先级队列配置
    task_queues=(
        Queue("high", routing_key="high.priority"),
        Queue("default", routing_key="default.priority"),
        Queue("low", routing_key="low.priority"),
    ),
    
    task_default_queue="default",
    task_default_routing_key="default.priority",
    
    # 任务路由配置
    task_routes={
        "app.tasks.audit_tasks.*": {"queue": "high"},
        "app.tasks.report_tasks.*": {"queue": "default"},
        "app.tasks.index_tasks.*": {"queue": "low"},
        "app.tasks.document_tasks.*": {"queue": "default"},
    },
    
    # 队列优先级 (0-9, 数字越大优先级越高)
    task_queue_max_priority={
        "high": 9,
        "default": 5,
        "low": 1,
    },
    
    # 定时任务配置
    beat_schedule={
        "cleanup-expired-data": {
            "task": "app.tasks.index_tasks.cleanup_expired_data_task",
            "schedule": crontab(hour=2, minute=0),  # 每天凌晨2点
        },
        "rebuild-vector-index": {
            "task": "app.tasks.index_tasks.rebuild_vector_index_task",
            "schedule": crontab(hour=3, minute=0),  # 每天凌晨3点
        },
        "check-rectification-alerts": {
            "task": "app.tasks.rectification_tasks.check_rectification_alerts_task",
            "schedule": crontab(minute=0, hour="*/1"),
        },
        "send-rectification-reminders": {
            "task": "app.tasks.rectification_tasks.send_rectification_reminders_task",
            "schedule": crontab(hour=9, minute=0),
        },
    },
)


class BaseTask(celery_app.Task):
    """
    基础任务类
    提供重试、日志和错误处理功能
    """
    
    def on_retry(self, exc, task_id, args, kwargs, einfo):
        """任务重试时调用"""
        from app.core.logger import logger
        logger.warning(
            f"任务重试: {self.name} "
            f"(第{self.request.retries + 1}次/{self.max_retries}次)",
            task_id=task_id,
            error=str(exc),
        )
    
    def on_failure(self, exc, task_id, args, kwargs, einfo):
        """任务失败时调用"""
        from app.core.logger import logger
        logger.error(
            f"任务失败: {self.name}",
            task_id=task_id,
            error=str(exc),
            traceback=str(einfo),
        )
    
    def on_success(self, retval, task_id, args, kwargs):
        """任务成功时调用"""
        from app.core.logger import logger
        logger.info(
            f"任务成功: {self.name}",
            task_id=task_id,
        )


# 设置基础任务类
celery_app.Task = BaseTask
