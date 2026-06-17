"""异步任务调度 - Round 99。"""
from __future__ import annotations

import asyncio
import functools
import inspect
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any


logger = logging.getLogger(__name__)


@dataclass(slots=True)
class ScheduledTask:
    """调度任务定义。"""
    name: str
    func: Callable[..., Awaitable[Any]]
    args: tuple[Any, ...] = ()
    kwargs: dict[str, Any] = field(default_factory=dict)
    delay: float = 0.0
    interval: float | None = None
    task_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    cancelled: bool = False
    _handle: asyncio.TimerHandle | None = None
    _asyncio_task: asyncio.Task | None = None


class AsyncScheduler:
    """轻量级异步任务调度器。

    - 支持延迟执行
    - 支持周期执行(interval)
    - 跟踪任务状态与历史
    - 优雅关闭
    """

    def __init__(self, max_concurrent: int = 100) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._tasks: dict[str, ScheduledTask] = {}
        self._completed: list[ScheduledTask] = []
        self._max_concurrent = max_concurrent
        self._running = 0
        self._lock = asyncio.Lock()
        self._closed = False

    @property
    def running_count(self) -> int:
        return self._running

    @property
    def pending_count(self) -> int:
        return sum(1 for t in self._tasks.values() if not t.cancelled)

    def list_tasks(self) -> list[ScheduledTask]:
        return list(self._tasks.values())

    async def schedule(
        self,
        func: Callable[..., Awaitable[Any]],
        *args: Any,
        delay: float = 0.0,
        interval: float | None = None,
        name: str | None = None,
        **kwargs: Any,
    ) -> ScheduledTask:
        if self._closed:
            raise RuntimeError("AsyncScheduler 已关闭")
        if self._loop is None:
            self._loop = asyncio.get_running_loop()
        task = ScheduledTask(
            name=name or getattr(func, "__name__", "task"),
            func=func,
            args=args,
            kwargs=kwargs,
            delay=delay,
            interval=interval,
        )
        async with self._lock:
            self._tasks[task.task_id] = task
        self._enqueue(task)
        return task

    def _enqueue(self, task: ScheduledTask) -> None:
        if self._loop is None:
            return
        if task.delay > 0:
            task._handle = self._loop.call_later(
                task.delay, lambda: asyncio.ensure_future(self._run(task))
            )
        else:
            asyncio.ensure_future(self._run(task))

    async def _run(self, task: ScheduledTask) -> None:
        if task.cancelled:
            return
        # 并发上限控制
        while self._running >= self._max_concurrent:
            await asyncio.sleep(0.01)
        if task.cancelled:
            return
        self._running += 1
        task._asyncio_task = asyncio.current_task()
        try:
            await task.func(*task.args, **task.kwargs)
        except asyncio.CancelledError:
            task.cancelled = True
        except Exception as e:
            logger.exception("调度任务 %s 失败: %s", task.name, e)
        finally:
            self._running -= 1
            async with self._lock:
                self._tasks.pop(task.task_id, None)
                self._completed.append(task)
            if task.interval and not task.cancelled:
                # 周期性:再次入队
                task.delay = task.interval
                self._enqueue(task)
                async with self._lock:
                    self._tasks[task.task_id] = task

    async def cancel(self, task_id: str) -> bool:
        async with self._lock:
            task = self._tasks.get(task_id)
        if task is None:
            return False
        task.cancelled = True
        if task._handle is not None:
            task._handle.cancel()
        if task._asyncio_task is not None and not task._asyncio_task.done():
            task._asyncio_task.cancel()
        return True

    async def shutdown(self, wait: bool = True) -> None:
        self._closed = True
        async with self._lock:
            tasks = list(self._tasks.values())
        for t in tasks:
            t.cancelled = True
            if t._handle is not None:
                t._handle.cancel()
        if wait:
            # 等待所有运行中的完成
            while self._running > 0:
                await asyncio.sleep(0.01)


# 顶层便捷函数
_scheduler: AsyncScheduler | None = None
_scheduler_lock = asyncio.Lock()


async def get_scheduler() -> AsyncScheduler:
    global _scheduler
    if _scheduler is None:
        async with _scheduler_lock:
            if _scheduler is None:
                _scheduler = AsyncScheduler()
    return _scheduler


async def schedule_delayed(
    func: Callable[..., Awaitable[Any]],
    *args: Any,
    delay: float = 0.0,
    **kwargs: Any,
) -> ScheduledTask:
    sch = await get_scheduler()
    return await sch.schedule(func, *args, delay=delay, **kwargs)


async def schedule_periodic(
    func: Callable[..., Awaitable[Any]],
    interval: float,
    *args: Any,
    **kwargs: Any,
) -> ScheduledTask:
    sch = await get_scheduler()
    return await sch.schedule(func, *args, interval=interval, **kwargs)


def background(
    func: Callable[..., Awaitable[Any]],
) -> Callable[..., Awaitable[ScheduledTask]]:
    """装饰器:把异步函数注册为后台任务。"""

    @functools.wraps(func)
    async def wrapper(*args: Any, **kwargs: Any) -> ScheduledTask:
        return await schedule_delayed(func, *args, **kwargs)

    return wrapper


__all__ = [
    "ScheduledTask",
    "AsyncScheduler",
    "get_scheduler",
    "schedule_delayed",
    "schedule_periodic",
    "background",
]
