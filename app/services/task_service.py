"""
任务调度服务
提供任务提交、查询、取消等功能
"""

from typing import Dict, Any, Optional, List
from datetime import datetime
from enum import Enum

from celery.result import AsyncResult
from app.core.logger import logger

from app.tasks.celery_app import celery_app


class TaskStatus(str, Enum):
    """任务状态枚举"""
    PENDING = "PENDING"
    STARTED = "STARTED"
    PROCESSING = "PROCESSING"
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    RETRY = "RETRY"
    REVOKED = "REVOKED"


class TaskService:
    """
    任务调度服务
    管理Celery任务的提交、查询、取消等操作
    """
    
    @staticmethod
    def submit_task(
        task_name: str,
        args: tuple = (),
        kwargs: Optional[Dict[str, Any]] = None,
        queue: Optional[str] = None,
        priority: Optional[int] = None,
        countdown: Optional[int] = None,
        eta: Optional[datetime] = None,
        expires: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        提交任务
        
        Args:
            task_name: 任务名称
            args: 任务位置参数
            kwargs: 任务关键字参数
            queue: 队列名称
            priority: 优先级 (0-9)
            countdown: 延迟执行秒数
            eta: 定时执行时间
            expires: 过期时间（秒）
            
        Returns:
            任务提交结果
        """
        try:
            # 获取任务函数
            task_func = celery_app.tasks.get(task_name)
            if not task_func:
                raise ValueError(f"任务不存在: {task_name}")
            
            # 准备任务选项
            task_options = {}
            if queue:
                task_options["queue"] = queue
            if priority is not None:
                task_options["priority"] = priority
            if countdown:
                task_options["countdown"] = countdown
            if eta:
                task_options["eta"] = eta
            if expires:
                task_options["expires"] = expires
            
            # 提交任务
            result = task_func.apply_async(
                args=args,
                kwargs=kwargs or {},
                **task_options
            )
            
            logger.info(f"任务已提交: {task_name}, ID: {result.id}")
            
            return {
                "task_id": result.id,
                "task_name": task_name,
                "status": TaskStatus.PENDING.value,
                "submitted_at": datetime.now().isoformat(),
                "queue": queue or "default",
            }
            
        except Exception as exc:
            logger.error(f"任务提交失败: {task_name}, 错误: {exc}")
            raise
    
    @staticmethod
    def get_task_status(task_id: str) -> Dict[str, Any]:
        """
        查询任务状态
        
        Args:
            task_id: 任务ID
            
        Returns:
            任务状态信息
        """
        try:
            result = AsyncResult(task_id, app=celery_app)
            
            status_info = {
                "task_id": task_id,
                "status": result.status,
                "ready": result.ready(),
                "successful": result.successful() if result.ready() else None,
                "failed": result.failed() if result.ready() else None,
            }
            
            # 添加任务结果或异常信息
            if result.ready():
                if result.successful():
                    status_info["result"] = result.result
                else:
                    status_info["error"] = str(result.result)
            
            # 添加任务状态元数据
            if result.state == "PROCESSING":
                status_info["meta"] = result.info
            
            # 添加任务信息
            if result.task_name:
                status_info["task_name"] = result.task_name
            
            return status_info
            
        except Exception as exc:
            logger.error(f"查询任务状态失败: {task_id}, 错误: {exc}")
            raise
    
    @staticmethod
    def cancel_task(
        task_id: str,
        terminate: bool = False,
        signal: str = "SIGTERM"
    ) -> Dict[str, Any]:
        """
        取消任务
        
        Args:
            task_id: 任务ID
            terminate: 是否强制终止正在执行的任务
            signal: 终止信号
            
        Returns:
            取消结果
        """
        try:
            # 撤销任务
            celery_app.control.revoke(
                task_id,
                terminate=terminate,
                signal=signal
            )
            
            logger.info(f"任务已取消: {task_id}, 强制终止: {terminate}")
            
            return {
                "task_id": task_id,
                "status": "REVOKED",
                "terminated": terminate,
                "cancelled_at": datetime.now().isoformat(),
            }
            
        except Exception as exc:
            logger.error(f"取消任务失败: {task_id}, 错误: {exc}")
            raise
    
    @staticmethod
    def get_task_result(task_id: str, timeout: Optional[float] = None) -> Dict[str, Any]:
        """
        获取任务结果
        
        Args:
            task_id: 任务ID
            timeout: 等待超时时间（秒）
            
        Returns:
            任务结果
        """
        try:
            result = AsyncResult(task_id, app=celery_app)
            
            # 等待任务完成
            if not result.ready():
                result.get(timeout=timeout)
            
            if result.successful():
                return {
                    "task_id": task_id,
                    "status": "SUCCESS",
                    "result": result.result,
                    "completed_at": datetime.now().isoformat(),
                }
            else:
                return {
                    "task_id": task_id,
                    "status": "FAILURE",
                    "error": str(result.result),
                    "traceback": result.traceback,
                }
                
        except Exception as exc:
            logger.error(f"获取任务结果失败: {task_id}, 错误: {exc}")
            raise
    
    @staticmethod
    def list_tasks(
        status: Optional[str] = None,
        limit: int = 100,
        offset: int = 0
    ) -> Dict[str, Any]:
        """
        列出任务
        
        Args:
            status: 过滤状态
            limit: 返回数量限制
            offset: 偏移量
            
        Returns:
            任务列表
        """
        try:
            # 获取活跃任务
            inspect = celery_app.control.inspect()
            
            active_tasks = inspect.active() or {}
            scheduled_tasks = inspect.scheduled() or {}
            reserved_tasks = inspect.reserved() or {}
            
            # 合并所有任务
            all_tasks = []
            
            for worker, tasks in active_tasks.items():
                for task in tasks:
                    all_tasks.append({
                        "task_id": task["id"],
                        "task_name": task["name"],
                        "status": "ACTIVE",
                        "worker": worker,
                        "args": task.get("args", []),
                        "kwargs": task.get("kwargs", {}),
                    })
            
            for worker, tasks in scheduled_tasks.items():
                for task in tasks:
                    all_tasks.append({
                        "task_id": task["request"]["id"],
                        "task_name": task["request"]["name"],
                        "status": "SCHEDULED",
                        "worker": worker,
                        "eta": task.get("eta"),
                    })
            
            for worker, tasks in reserved_tasks.items():
                for task in tasks:
                    all_tasks.append({
                        "task_id": task["id"],
                        "task_name": task["name"],
                        "status": "RESERVED",
                        "worker": worker,
                    })
            
            # 过滤状态
            if status:
                all_tasks = [t for t in all_tasks if t["status"] == status.upper()]
            
            # 分页
            total = len(all_tasks)
            paginated_tasks = all_tasks[offset:offset + limit]
            
            return {
                "tasks": paginated_tasks,
                "total": total,
                "limit": limit,
                "offset": offset,
            }
            
        except Exception as exc:
            logger.error(f"列出任务失败: {exc}")
            raise


# 创建全局实例
task_service = TaskService()
