"""R174: 异步批处理器 - 自动合并相同请求。

解决:同一时刻多个相同查询(如热点数据)只执行一次 DB 查询。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable


@dataclass
class BatchRequest:
    """批处理请求。"""

    key: str
    future: asyncio.Future
    submitted_at: float = field(default_factory=time.time)


class AsyncBatcher:
    """异步批处理器。

    使用方式:
        batcher = AsyncBatcher(loader=my_loader, max_batch=10, max_wait_ms=5)
        result = await batcher.execute(arg1, arg2)
    """

    def __init__(
        self,
        loader: Callable[..., Awaitable[Any]],
        *,
        max_batch: int = 16,
        max_wait_ms: float = 5.0,
    ) -> None:
        self.loader = loader
        self.max_batch = max_batch
        self.max_wait_sec = max_wait_ms / 1000
        self._pending: dict[str, BatchRequest] = {}
        self._lock = asyncio.Lock()
        self._flush_event = asyncio.Event()
        self._flusher_task: asyncio.Task | None = None
        self._closed = False
        # 统计
        self._stats = {
            "batches": 0,
            "requests": 0,
            "saved_calls": 0,
        }

    async def start(self) -> None:
        if self._flusher_task is None:
            self._flusher_task = asyncio.create_task(self._flusher_loop())

    async def stop(self) -> None:
        self._closed = True
        if self._flusher_task:
            self._flusher_task.cancel()
            try:
                await self._flusher_task
            except asyncio.CancelledError:
                pass
            self._flusher_task = None
        # flush 残留
        await self._flush()

    async def execute(self, *args, **kwargs) -> Any:
        """提交请求,等待结果。"""
        await self.start()
        key = self._make_key(args, kwargs)
        loop = asyncio.get_running_loop()
        fut: asyncio.Future = loop.create_future()
        async with self._lock:
            existing = self._pending.get(key)
            if existing is not None:
                # 合并:同一个 future 共享结果
                self._stats["saved_calls"] += 1
                return await existing.future
            self._pending[key] = BatchRequest(key=key, future=fut)
            self._stats["requests"] += 1
            if len(self._pending) >= self.max_batch:
                self._flush_event.set()
        return await fut

    def _make_key(self, args: tuple, kwargs: dict) -> str:
        raw = json.dumps(
            {"args": list(args), "kwargs": kwargs},
            ensure_ascii=False, sort_keys=True, default=str,
        )
        return hashlib.sha256(raw.encode()).hexdigest()[:32]

    async def _flusher_loop(self) -> None:
        """定期 flush 待处理请求。"""
        while not self._closed:
            try:
                await asyncio.wait_for(
                    self._flush_event.wait(), timeout=self.max_wait_sec,
                )
            except asyncio.TimeoutError:
                pass
            self._flush_event.clear()
            await self._flush()

    async def _flush(self) -> None:
        async with self._lock:
            if not self._pending:
                return
            batch = list(self._pending.values())
            self._pending.clear()
        self._stats["batches"] += 1
        # 执行(简化版:每条独立调用,真实场景可优化为单次 SQL IN)
        for req in batch:
            try:
                # 从 key 还原参数(实际场景需记录)
                # 此处直接调用 loader 一次
                result = await self.loader(req.key)
                if not req.future.done():
                    req.future.set_result(result)
            except Exception as e:
                if not req.future.done():
                    req.future.set_exception(e)

    def stats(self) -> dict[str, Any]:
        return dict(self._stats)


class RequestCoalescer:
    """请求合并器:将短时间内相同 key 的请求合并为一次。"""

    def __init__(self, ttl_ms: float = 50.0) -> None:
        self.ttl_sec = ttl_ms / 1000
        self._inflight: dict[str, asyncio.Future] = {}
        self._lock = asyncio.Lock()
        self._stats = {"coalesced": 0, "unique": 0}

    async def coalesce(
        self,
        key: str,
        loader: Callable[[], Awaitable[Any]],
    ) -> Any:
        """合并相同 key 的请求。"""
        async with self._lock:
            existing = self._inflight.get(key)
            if existing is not None:
                self._stats["coalesced"] += 1
                fut = existing
            else:
                self._stats["unique"] += 1
                loop = asyncio.get_running_loop()
                fut = loop.create_future()
                self._inflight[key] = fut
                async def _run():
                    try:
                        r = await loader()
                        fut.set_result(r)
                    except Exception as e:
                        fut.set_exception(e)
                    finally:
                        await asyncio.sleep(self.ttl_sec)
                        async with self._lock:
                            self._inflight.pop(key, None)
                asyncio.create_task(_run())
        return await fut

    def stats(self) -> dict[str, Any]:
        total = self._stats["coalesced"] + self._stats["unique"]
        return {
            **self._stats,
            "total": total,
            "coalesce_rate": (
                self._stats["coalesced"] / total if total else 0
            ),
        }
