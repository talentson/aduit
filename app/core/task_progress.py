"""R188: 任务进度广播辅助。

提供:
  - 全局 TaskProgressBroadcaster 单例
  - 进度跟踪 context manager / decorator
  - 与 SSE/WebSocket 集成
"""
from __future__ import annotations

import asyncio
import functools
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Callable

from app.core.sse import get_sse_broker
from app.core.websocket import (
    WSMessage, WebSocketBroker, get_ws_broker, TaskProgressBroadcaster,
)


# 全局 broadcaster
_broadcaster: TaskProgressBroadcaster | None = None


def get_progress_broadcaster() -> TaskProgressBroadcaster:
    """获取全局任务进度广播器。"""
    global _broadcaster
    if _broadcaster is None:
        _broadcaster = TaskProgressBroadcaster(
            sse=get_sse_broker(),
            ws=get_ws_broker(),
        )
    return _broadcaster


class TaskProgressTracker:
    """单个任务的进度跟踪器。

    使用示例:
        tracker = TaskProgressTracker("report-123", user_id="u1")
        await tracker.start(total_steps=5)
        await tracker.update(1, "收集数据")
        await tracker.update(2, "AI 分析")
        await tracker.complete({"url": "/reports/123"})
    """

    def __init__(
        self,
        task_id: str | None = None,
        *,
        user_id: str = "",
        total_steps: int = 0,
    ) -> None:
        self.task_id = task_id or f"task-{uuid.uuid4().hex[:12]}"
        self.user_id = user_id
        self.total_steps = total_steps
        self.current_step = 0
        self.started_at: float | None = None
        self.last_reported_progress: float = -1.0

    async def start(self, total_steps: int | None = None) -> None:
        """任务开始。"""
        if total_steps is not None:
            self.total_steps = total_steps
        self.started_at = time.time()
        self.current_step = 0
        await self._report(0.0, "任务开始")

    async def update(
        self,
        step: int | None = None,
        message: str = "",
    ) -> None:
        """更新进度。

        Args:
            step: 当前步骤(1-based),为 None 时自增
            message: 状态消息
        """
        if step is None:
            self.current_step += 1
        else:
            self.current_step = step
        if self.total_steps > 0:
            progress = min(1.0, self.current_step / self.total_steps)
        else:
            progress = 0.0
        await self._report(progress, message)

    async def set_progress(self, progress: float, message: str = "") -> None:
        """直接设置进度 (0-1)。"""
        await self._report(min(1.0, max(0.0, progress)), message)

    async def complete(self, result: Any = None) -> None:
        """任务完成。"""
        await self._report(1.0, "任务完成")
        broadcaster = get_progress_broadcaster()
        await broadcaster.report_completion(
            self.task_id,
            result=result,
            success=True,
            user_id=self.user_id,
        )

    async def fail(self, error: str | Exception) -> None:
        """任务失败。"""
        broadcaster = get_progress_broadcaster()
        await broadcaster.report_completion(
            self.task_id,
            result={"error": str(error)},
            success=False,
            user_id=self.user_id,
        )

    async def _report(self, progress: float, message: str) -> None:
        """内部:推送进度,避免重复推送相同进度。"""
        if abs(progress - self.last_reported_progress) < 0.001 and message == "":
            return
        self.last_reported_progress = progress
        broadcaster = get_progress_broadcaster()
        await broadcaster.report_progress(
            self.task_id,
            progress=progress,
            message=message,
            user_id=self.user_id,
        )


@asynccontextmanager
async def track_task(
    task_id: str | None = None,
    *,
    user_id: str = "",
    total_steps: int = 0,
) -> AsyncIterator[TaskProgressTracker]:
    """进度跟踪 context manager。

    使用示例:
        async with track_task("report-123", user_id="u1", total_steps=3) as t:
            await t.update(1, "步骤1")
            ...
            await t.update(3, "完成")
    """
    tracker = TaskProgressTracker(
        task_id=task_id, user_id=user_id, total_steps=total_steps,
    )
    await tracker.start()
    try:
        yield tracker
        await tracker.complete()
    except Exception as e:
        await tracker.fail(e)
        raise


def with_progress(
    task_id_param: str = "task_id",
    user_id_param: str = "user_id",
    total_steps: int = 0,
) -> Callable:
    """Decorator: 自动为异步函数添加进度跟踪。

    被装饰函数的最后一个参数应当是 TaskProgressTracker(可选)。
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            task_id = kwargs.pop(task_id_param, None)
            user_id = kwargs.pop(user_id_param, "")
            tracker = TaskProgressTracker(
                task_id=task_id, user_id=user_id, total_steps=total_steps,
            )
            await tracker.start()
            try:
                # 把 tracker 注入到 kwargs(若函数接受)
                import inspect
                sig = inspect.signature(func)
                if "progress" in sig.parameters or "_progress" in sig.parameters:
                    kwargs["_progress"] = tracker
                result = await func(*args, **kwargs)
                await tracker.complete(result)
                return result
            except Exception as e:
                await tracker.fail(e)
                raise
        return wrapper
    return decorator


# 便捷函数
async def publish_task_progress(
    task_id: str,
    progress: float,
    message: str = "",
    *,
    user_id: str = "",
) -> None:
    """快捷发布任务进度。"""
    broadcaster = get_progress_broadcaster()
    await broadcaster.report_progress(
        task_id, progress, message, user_id=user_id,
    )


async def publish_task_completion(
    task_id: str,
    result: Any = None,
    *,
    success: bool = True,
    user_id: str = "",
) -> None:
    """快捷发布任务完成。"""
    broadcaster = get_progress_broadcaster()
    await broadcaster.report_completion(
        task_id, result, success=success, user_id=user_id,
    )


__all__ = [
    "TaskProgressBroadcaster",
    "TaskProgressTracker",
    "track_task",
    "with_progress",
    "get_progress_broadcaster",
    "publish_task_progress",
    "publish_task_completion",
]
