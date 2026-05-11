from fastapi import APIRouter, Depends, HTTPException
from typing import Dict, Any

from app.auth.jwt import get_current_user
from app.database import User

router = APIRouter()

_sync_import_tasks: list = []
_sync_export_tasks: list = []
_sync_task_status: Dict[str, Dict[str, Any]] = {}


@router.get("/import-tasks")
async def get_import_tasks(current_user: User = Depends(get_current_user)):
    return {"success": True, "data": _sync_import_tasks, "total": len(_sync_import_tasks)}


@router.get("/export-tasks")
async def get_export_tasks(current_user: User = Depends(get_current_user)):
    return {"success": True, "data": _sync_export_tasks, "total": len(_sync_export_tasks)}


@router.get("/stats")
async def get_sync_stats(current_user: User = Depends(get_current_user)):
    return {
        "success": True,
        "data": {
            "import_count": len(_sync_import_tasks),
            "export_count": len(_sync_export_tasks),
            "pending": sum(1 for t in _sync_task_status.values() if t.get("status") == "pending"),
            "running": sum(1 for t in _sync_task_status.values() if t.get("status") == "running"),
            "completed": sum(1 for t in _sync_task_status.values() if t.get("status") == "completed"),
            "failed": sum(1 for t in _sync_task_status.values() if t.get("status") == "failed"),
        }
    }


@router.post("/tasks/{task_id}/cancel")
async def cancel_sync_task(task_id: str, current_user: User = Depends(get_current_user)):
    if task_id in _sync_task_status:
        _sync_task_status[task_id]["status"] = "cancelled"
        return {"success": True, "message": "任务已取消"}
    raise HTTPException(status_code=404, detail="任务不存在")


@router.post("/tasks/{task_id}/retry")
async def retry_sync_task(task_id: str, current_user: User = Depends(get_current_user)):
    if task_id in _sync_task_status:
        _sync_task_status[task_id]["status"] = "pending"
        return {"success": True, "message": "任务已重新排队"}
    raise HTTPException(status_code=404, detail="任务不存在")
