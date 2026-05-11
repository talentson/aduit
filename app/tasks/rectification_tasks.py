"""
整改跟踪任务模块
包含预警检查、提醒发送等异步任务
"""

from typing import Dict, Any, List
from datetime import datetime

from app.core.logger import logger

from app.tasks.celery_app import celery_app
from app.database import SessionLocal
from app.services.rectification_service import RectificationService
from app.database.models import RectificationAlert


@celery_app.task(
    bind=True,
    name="rectification.check_alerts",
    max_retries=3,
    default_retry_delay=300,
    time_limit=300,
    soft_time_limit=240,
    queue="default",
)
def check_rectification_alerts_task(self) -> Dict[str, Any]:
    """
    检查并生成整改预警任务
    
    Returns:
        生成的预警统计信息
    """
    logger.info("开始检查整改预警")
    
    try:
        self.update_state(
            state="PROCESSING",
            meta={"stage": "starting", "progress": 0.1},
        )
        
        db = SessionLocal()
        try:
            service = RectificationService(db)
            
            self.update_state(
                state="PROCESSING",
                meta={"stage": "checking", "progress": 0.5},
            )
            
            alerts = service.check_and_generate_alerts()
            
            self.update_state(
                state="PROCESSING",
                meta={"stage": "completed", "progress": 1.0},
            )
            
            result = {
                "status": "success",
                "alerts_generated": len(alerts),
                "checked_at": datetime.now().isoformat(),
                "alert_details": [
                    {
                        "alert_id": alert.alert_id,
                        "type": alert.alert_type,
                        "level": alert.level,
                        "message": alert.message,
                    }
                    for alert in alerts
                ] if alerts else [],
            }
            
            logger.success(f"整改预警检查完成，生成 {len(alerts)} 条预警")
            return result
            
        finally:
            db.close()
            
    except Exception as e:
        logger.error(f"整改预警检查失败: {e}")
        raise self.retry(exc=e)


@celery_app.task(
    bind=True,
    name="rectification.send_reminders",
    max_retries=3,
    default_retry_delay=600,
    time_limit=600,
    soft_time_limit=540,
    queue="low",
)
def send_rectification_reminders_task(self) -> Dict[str, Any]:
    """
    发送整改提醒任务
    
    Returns:
        发送的提醒统计信息
    """
    logger.info("开始发送整改提醒")
    
    try:
        self.update_state(
            state="PROCESSING",
            meta={"stage": "starting", "progress": 0.1},
        )
        
        db = SessionLocal()
        try:
            service = RectificationService(db)
            
            self.update_state(
                state="PROCESSING",
                meta={"stage": "sending", "progress": 0.5},
            )
            
            alerts = db.query(RectificationAlert).filter(
                RectificationAlert.is_resolved == False,
                RectificationAlert.is_read == False,
            ).all()
            
            reminder_count = len(alerts)
            
            self.update_state(
                state="PROCESSING",
                meta={"stage": "completed", "progress": 1.0},
            )
            
            result = {
                "status": "success",
                "reminders_sent": reminder_count,
                "sent_at": datetime.now().isoformat(),
            }
            
            logger.success(f"整改提醒发送完成，共 {reminder_count} 条提醒")
            return result
            
        finally:
            db.close()
            
    except Exception as e:
        logger.error(f"整改提醒发送失败: {e}")
        raise self.retry(exc=e)