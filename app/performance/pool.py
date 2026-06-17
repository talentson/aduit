"""资源池与并发原语 - Round 96。"""
from __future__ import annotations

import asyncio
import contextlib
import threading
import time
from collections.abc import AsyncIterator, Callable
from typing import Generic, TypeVar


T = TypeVar("T")


class PooledResource(Generic[T]):
    """池化资源包装。"""

    __slots__ = ("_value", "_in_use", "_created_at", "_last_used")

    def __init__(self, value: T) -> None:
        self._value = value
        self._in_use = False
        self._created_at = time.monotonic()
        self._last_used = self._created_at

    @property
    def value(self) -> T:
        return self._value

    @property
    def age(self) -> float:
        return time.monotonic() - self._created_at

    @property
    def idle_time(self) -> float:
        return time.monotonic() - self._last_used

    @property
    def in_use(self) -> bool:
        return self._in_use

    def mark_used(self) -> None:
        self._in_use = True
        self._last_used = time.monotonic()

    def mark_idle(self) -> None:
        self._in_use = False
        self._last_used = time.monotonic()


class AsyncPool(Generic[T]):
    """异步资源池。

    - 维护最多 max_size 个资源
    - 获取时若池空则创建
    - 超过 idle_timeout 的资源在归还时关闭
    """

    def __init__(
        self,
        factory: Callable[[], T],
        max_size: int = 10,
        idle_timeout: float = 300.0,
        close_fn: Callable[[T], None] | None = None,
    ) -> None:
        if max_size <= 0:
            raise ValueError("max_size 必须为正数")
        self._factory = factory
        self._max_size = max_size
        self._idle_timeout = idle_timeout
        self._close_fn = close_fn
        self._resources: list[PooledResource[T]] = []
        self._lock = asyncio.Lock()
        self._waiters: int = 0
        self._closed = False
        self._stats = {
            "created": 0,
            "borrowed": 0,
            "returned": 0,
            "closed": 0,
            "waiters": 0,
        }

    @property
    def size(self) -> int:
        return len(self._resources)

    @property
    def in_use(self) -> int:
        return sum(1 for r in self._resources if r.in_use)

    def stats(self) -> dict[str, int]:
        s = dict(self._stats)
        s["size"] = self.size
        s["in_use"] = self.in_use
        return s

    async def acquire(self) -> T:
        if self._closed:
            raise RuntimeError("AsyncPool 已关闭")
        async with self._lock:
            self._waiters += 1
            self._stats["waiters"] = self._waiters
        try:
            # 等待空闲资源
            while True:
                async with self._lock:
                    for r in self._resources:
                        if not r.in_use:
                            r.mark_used()
                            self._stats["borrowed"] += 1
                            return r.value
                    if self.size < self._max_size:
                        resource = PooledResource(self._factory())
                        self._resources.append(resource)
                        resource.mark_used()
                        self._stats["created"] += 1
                        self._stats["borrowed"] += 1
                        return resource.value
                await asyncio.sleep(0.01)
        finally:
            async with self._lock:
                self._waiters -= 1
                self._stats["waiters"] = self._waiters

    async def release(self, value: T) -> None:
        async with self._lock:
            for r in self._resources:
                if r.value is value:
                    r.mark_idle()
                    self._stats["returned"] += 1
                    if r.idle_time > self._idle_timeout and self._close_fn:
                        try:
                            self._close_fn(r.value)
                        except Exception:
                            pass
                        self._resources.remove(r)
                        self._stats["closed"] += 1
                    return
            # 未找到(可能已被外部释放)

    @contextlib.asynccontextmanager
    async def borrow(self) -> AsyncIterator[T]:
        value = await self.acquire()
        try:
            yield value
        finally:
            await self.release(value)

    async def close(self) -> None:
        self._closed = True
        async with self._lock:
            if self._close_fn:
                for r in self._resources:
                    try:
                        self._close_fn(r.value)
                    except Exception:
                        pass
                    self._stats["closed"] += 1
            self._resources.clear()


class SemaphorePool:
    """信号量池:对一组协程/线程限流。

    用法:
        pool = SemaphorePool(5)
        async with pool:
            await do_work()
    """

    def __init__(self, permits: int) -> None:
        if permits <= 0:
            raise ValueError("permits 必须为正数")
        self._sem = asyncio.Semaphore(permits)
        self._permits = permits

    @contextlib.asynccontextmanager
    async def acquire(self) -> AsyncIterator[None]:
        await self._sem.acquire()
        try:
            yield
        finally:
            self._sem.release()

    async def __aenter__(self) -> "SemaphorePool":
        await self._sem.acquire()
        return self

    async def __aexit__(self, *exc: Any) -> None:
        self._sem.release()


__all__ = [
    "AsyncPool",
    "PooledResource",
    "SemaphorePool",
]
