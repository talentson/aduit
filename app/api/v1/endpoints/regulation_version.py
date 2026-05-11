"""
法规版本管理API
"""

from typing import List, Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Query
from datetime import datetime

from app.services.regulation_version_service import regulation_version_service

router = APIRouter(prefix="/regulation-versions", tags=["regulation_versions"])


@router.get("/{regulation_id}/versions", response_model=List[Dict[str, Any]])
def get_regulation_versions(regulation_id: str):
    """
    获取法规的所有版本
    """
    try:
        versions = regulation_version_service.get_all_versions(regulation_id)
        return [version.to_dict() for version in versions]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取法规版本失败: {str(e)}")


@router.get("/{regulation_id}/latest", response_model=Dict[str, Any])
def get_latest_version(regulation_id: str):
    """
    获取法规的最新版本
    """
    try:
        version = regulation_version_service.get_latest_version(regulation_id)
        if not version:
            raise HTTPException(status_code=404, detail="法规不存在")
        return version.to_dict()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取最新版本失败: {str(e)}")


@router.get("/version/{version_id}", response_model=Dict[str, Any])
def get_version(version_id: str):
    """
    获取指定版本
    """
    try:
        version = regulation_version_service.get_version(version_id)
        if not version:
            raise HTTPException(status_code=404, detail="版本不存在")
        return version.to_dict()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取版本失败: {str(e)}")


@router.get("/{regulation_id}/compare", response_model=Dict[str, Any])
def compare_versions(
    regulation_id: str,
    version_id1: str = Query(..., description="第一个版本ID"),
    version_id2: str = Query(..., description="第二个版本ID")
):
    """
    比较两个版本
    """
    try:
        result = regulation_version_service.compare_versions(version_id1, version_id2)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"比较版本失败: {str(e)}")


@router.post("/{regulation_id}/repeal")
def repeal_regulation(regulation_id: str, reason: str):
    """
    废止法规
    """
    try:
        success = regulation_version_service.repeal_regulation(regulation_id, reason)
        if not success:
            raise HTTPException(status_code=404, detail="法规不存在")
        return {"message": "法规废止成功"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"废止法规失败: {str(e)}")


@router.get("/{regulation_id}/changes", response_model=List[Dict[str, Any]])
def get_regulation_changes(regulation_id: str):
    """
    获取法规变更记录
    """
    try:
        changes = regulation_version_service.get_changes(regulation_id)
        return [change.to_dict() for change in changes]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取变更记录失败: {str(e)}")


@router.get("/{regulation_id}/status", response_model=Dict[str, Any])
def get_regulation_status(regulation_id: str):
    """
    获取法规状态
    """
    try:
        status = regulation_version_service.get_regulation_status(regulation_id)
        return status
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取法规状态失败: {str(e)}")


@router.get("/updates/check", response_model=List[Dict[str, Any]])
def check_regulation_updates():
    """
    检查需要更新的法规
    """
    try:
        updates = regulation_version_service.check_updates()
        return updates
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"检查法规更新失败: {str(e)}")
