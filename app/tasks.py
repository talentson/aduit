"""Celery task queue configuration."""
from __future__ import annotations

from celery import Celery

from app.core.config import Settings

settings = Settings()

broker_url = getattr(settings, 'redis_url', None) or 'redis://localhost:6379/0'

app = Celery('audit', broker=broker_url)
app.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='Asia/Shanghai',
    enable_utc=True,
    task_track_started=True,
    task_time_limit=30 * 60,
    task_soft_time_limit=25 * 60,
)


@app.task(name='health_check')
def health_check():
    """Basic health check task."""
    return {'status': 'ok', 'service': 'celery'}
