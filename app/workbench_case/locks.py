"""单后端进程、单 worker 的按项目互斥锁。

不提供跨进程/跨 worker 分布式锁；部署边界由 Task2 说明和后续部署检查保证。
"""
from __future__ import annotations

import asyncio
import threading
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager


class KeyedAsyncLock:
    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._locks: dict[str, asyncio.Lock] = {}

    def for_key(self, key: str) -> asyncio.Lock:
        with self._guard:
            return self._locks.setdefault(key, asyncio.Lock())


class KeyedSyncLock:
    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._locks: dict[str, threading.Lock] = {}

    def for_key(self, key: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(key, threading.Lock())


_PROJECT_ASYNC_LOCKS = KeyedAsyncLock()
_PROJECT_SYNC_LOCKS = KeyedSyncLock()


@asynccontextmanager
async def project_async_lock(project_id: str) -> AsyncIterator[None]:
    async with _PROJECT_ASYNC_LOCKS.for_key(project_id):
        yield


@contextmanager
def project_sync_lock(project_id: str) -> Iterator[None]:
    with _PROJECT_SYNC_LOCKS.for_key(project_id):
        yield
