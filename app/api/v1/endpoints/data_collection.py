# 数据采集API端点

from fastapi import APIRouter, Depends, HTTPException
from typing import Dict, Any, List
from app.services.audit_data_collector import audit_data_collector
from app.auth.jwt import get_current_user
from app.database import User

router = APIRouter()


@router.post("/collect")
async def collect_audit_data(
    data: Dict[str, Any],
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """采集审计数据
    
    收集审计数据，用于AI模型训练和分析。
    """
    try:
        result = audit_data_collector.collect_data(
            audit_id=data.get("audit_id"),
            project_name=data.get("project_name"),
            audit_target=data.get("audit_target"),
            audit_period=data.get("audit_period"),
            start_date=None,
            end_date=None,
            issues=data.get("issues", [])
        )
        return {
            "success": True,
            "data": result
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/statistics")
async def get_collection_statistics(current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """获取数据采集统计信息
    
    获取数据采集的统计信息。
    """
    try:
        stats = audit_data_collector.get_statistics()
        return {
            "success": True,
            "data": stats
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
