"""
系统管理API端点
提供健康检查、监控、配置等系统级接口

v5.0.0 新增模块
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from typing import Dict, Any

from app.api.deps import get_current_active_user

router = APIRouter(

    dependencies=[Depends(get_current_active_user)]

)


class HealthResponse(BaseModel):
    """健康检查响应"""
    status: str
    service: str
    version: str
    ai_services: Dict[str, Any]


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """
    系统健康检查
    
    Returns:
        系统健康状态
    """
    from app.core.version import VERSION
    from app.services.model_health_checker import check_model_health
    
    # 检查AI服务健康状态
    ai_health = await check_model_health()
    
    # 判断整体状态
    all_healthy = all(status.healthy for status in ai_health.values())
    overall_status = "healthy" if all_healthy else "degraded"
    
    return HealthResponse(
        status=overall_status,
        service="audit-ai-system",
        version=VERSION,
        ai_services={
            name: {
                "healthy": status.healthy,
                "message": status.message
            }
            for name, status in ai_health.items()
        }
    )


@router.get("/ai-status")
async def get_ai_status():
    """
    获取AI服务详细状态
    
    Returns:
        AI服务详细状态
    """
    from app.services.model_health_checker import check_model_health
    
    ai_health = await check_model_health()
    
    return {
        "services": {
            name: {
                "healthy": status.healthy,
                "message": status.message,
                "last_check": status.last_check
            }
            for name, status in ai_health.items()
        },
        "summary": {
            "total": len(ai_health),
            "healthy": sum(1 for s in ai_health.values() if s.healthy),
            "unhealthy": sum(1 for s in ai_health.values() if not s.healthy)
        }
    }


@router.get("/monitoring")
async def get_monitoring():
    """
    获取系统监控数据
    
    Returns:
        监控数据
    """
    from app.core.bootstrap import get_monitoring_data
    
    return get_monitoring_data()


@router.get("/services")
async def get_services():
    """
    获取所有注册的服务
    
    Returns:
        服务列表
    """
    from app.core.registry import service_registry
    
    return service_registry.list_services()
