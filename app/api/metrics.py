"""
指标监控API
提供系统性能和健康指标的访问端点
"""

from fastapi import APIRouter

from app.core.monitoring import system_monitor
from app.core.logger import logger

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get("")
async def get_metrics():
    """获取所有监控指标"""
    try:
        status = system_monitor.get_status()
        return {
            "status": "success",
            "data": status
        }
    except Exception as e:
        logger.error(f"获取指标失败: {e}")
        return {
            "status": "error",
            "message": f"获取指标失败: {str(e)}"
        }


@router.get("/system")
async def get_system_metrics():
    """获取系统资源指标"""
    try:
        metrics = system_monitor.metrics.get_all_metrics()
        return {
            "status": "success",
            "data": metrics
        }
    except Exception as e:
        logger.error(f"获取系统指标失败: {e}")
        return {
            "status": "error",
            "message": f"获取系统指标失败: {str(e)}"
        }


@router.get("/alerts")
async def get_alerts():
    """获取最近的告警"""
    try:
        alerts = system_monitor.alerts.get_alerts(limit=50)
        alert_dicts = [alert.to_dict() for alert in alerts]
        return {
            "status": "success",
            "data": alert_dicts
        }
    except Exception as e:
        logger.error(f"获取告警失败: {e}")
        return {
            "status": "error",
            "message": f"获取告警失败: {str(e)}"
        }


@router.get("/status")
async def get_monitoring_status():
    """获取监控系统状态"""
    try:
        return {
            "status": "success",
            "data": {
                "running": system_monitor._running,
                "metrics_collected": len(system_monitor.metrics._metrics),
                "alerts_count": len(system_monitor.alerts.alerts),
                "rules_count": len(system_monitor.alerts.rules)
            }
        }
    except Exception as e:
        logger.error(f"获取监控状态失败: {e}")
        return {
            "status": "error",
            "message": f"获取监控状态失败: {str(e)}"
        }
