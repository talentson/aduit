"""
任务调度API
提供任务管理的RESTful接口
"""

from typing import Dict, Any, Optional, List
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Body
from pydantic import BaseModel, Field

from app.services.task_service import task_service, TaskStatus

from app.api.deps import get_current_active_user


router = APIRouter(prefix="/tasks", tags=["任务管理"],


    dependencies=[Depends(get_current_active_user)]


)


# 请求模型
class TaskSubmitRequest(BaseModel):
    """任务提交请求"""
    task_name: str = Field(..., description="任务名称")
    args: list = Field(default=[], description="位置参数")
    kwargs: Dict[str, Any] = Field(default={}, description="关键字参数")
    queue: Optional[str] = Field(None, description="队列名称")
    priority: Optional[int] = Field(None, ge=0, le=9, description="优先级(0-9)")
    countdown: Optional[int] = Field(None, description="延迟执行秒数")
    eta: Optional[datetime] = Field(None, description="定时执行时间")
    expires: Optional[int] = Field(None, description="过期时间(秒)")


class TaskCancelRequest(BaseModel):
    """任务取消请求"""
    terminate: bool = Field(default=False, description="是否强制终止")
    signal: str = Field(default="SIGTERM", description="终止信号")


# 响应模型
class TaskSubmitResponse(BaseModel):
    """任务提交响应"""
    task_id: str
    task_name: str
    status: str
    submitted_at: str
    queue: str


class TaskStatusResponse(BaseModel):
    """任务状态响应"""
    task_id: str
    status: str
    ready: bool
    successful: Optional[bool] = None
    failed: Optional[bool] = None
    result: Optional[Any] = None
    error: Optional[str] = None
    meta: Optional[Dict[str, Any]] = None


class TaskListResponse(BaseModel):
    """任务列表响应"""
    tasks: List[Dict[str, Any]]
    total: int
    limit: int
    offset: int


@router.post("/submit", response_model=TaskSubmitResponse)
async def submit_task(request: TaskSubmitRequest) -> Dict[str, Any]:
    """
    提交任务
    
    将任务提交到Celery队列执行
    
    - **task_name**: 任务名称（如 audit.analyze_document）
    - **args**: 位置参数列表
    - **kwargs**: 关键字参数字典
    - **queue**: 指定队列
    - **priority**: 优先级(0-9, 数字越大优先级越高)
    - **countdown**: 延迟执行秒数
    - **eta**: 定时执行时间
    - **expires**: 任务过期时间(秒)
    """
    try:
        result = task_service.submit_task(
            task_name=request.task_name,
            args=tuple(request.args),
            kwargs=request.kwargs,
            queue=request.queue,
            priority=request.priority,
            countdown=request.countdown,
            eta=request.eta,
            expires=request.expires,
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"任务提交失败: {str(e)}")


@router.get("/{task_id}", response_model=TaskStatusResponse)
async def get_task_status(task_id: str) -> Dict[str, Any]:
    """
    查询任务状态
    
    根据任务ID查询任务的执行状态和结果
    
    - **task_id**: 任务ID
    """
    try:
        status = task_service.get_task_status(task_id)
        return status
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"查询任务状态失败: {str(e)}")


@router.post("/{task_id}/cancel")
async def cancel_task(
    task_id: str,
    request: TaskCancelRequest = Body(default=TaskCancelRequest())
) -> Dict[str, Any]:
    """
    取消任务
    
    取消正在执行或等待中的任务
    
    - **task_id**: 任务ID
    - **terminate**: 是否强制终止正在执行的任务
    - **signal**: 终止信号(SIGTERM/SIGKILL)
    """
    try:
        result = task_service.cancel_task(
            task_id=task_id,
            terminate=request.terminate,
            signal=request.signal
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"取消任务失败: {str(e)}")


@router.get("/{task_id}/result")
async def get_task_result(
    task_id: str,
    timeout: Optional[float] = Query(None, description="等待超时时间(秒)")
) -> Dict[str, Any]:
    """
    获取任务结果
    
    获取已完成任务的结果，可选择等待任务完成
    
    - **task_id**: 任务ID
    - **timeout**: 等待超时时间(秒)
    """
    try:
        result = task_service.get_task_result(task_id, timeout=timeout)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取任务结果失败: {str(e)}")


@router.get("/", response_model=TaskListResponse)
async def list_tasks(
    status: Optional[str] = Query(None, description="过滤状态"),
    limit: int = Query(100, ge=1, le=1000, description="返回数量限制"),
    offset: int = Query(0, ge=0, description="偏移量")
) -> Dict[str, Any]:
    """
    列出任务
    
    列出当前活跃、已调度和已保留的任务
    
    - **status**: 过滤状态
    - **limit**: 返回数量限制
    - **offset**: 偏移量
    """
    try:
        result = task_service.list_tasks(
            status=status,
            limit=limit,
            offset=offset
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"列出任务失败: {str(e)}")


@router.get("/stats/summary")
async def get_task_stats() -> Dict[str, Any]:
    """
    获取任务统计摘要
    
    返回各队列的任务统计信息
    """
    try:
        from app.tasks.celery_app import celery_app
        
        inspect = celery_app.control.inspect()
        
        stats = {
            "active": len(inspect.active() or {}),
            "scheduled": len(inspect.scheduled() or {}),
            "reserved": len(inspect.reserved() or {}),
            "workers": list((inspect.stats() or {}).keys()),
        }
        
        return stats
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取任务统计失败: {str(e)}")
