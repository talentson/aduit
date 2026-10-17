"""批处理与并发 - Round 95。"""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterable, Iterator, Sequence
from typing import TypeVar

T = TypeVar("T")
R = TypeVar("R")


def chunked(seq: Sequence[T], size: int) -> Iterator[Sequence[T]]:
    """将序列按 size 切分为子序列。"""
    if size <= 0:
        raise ValueError("size 必须为正数")
    for i in range(0, len(seq), size):
        yield seq[i : i + size]


async def gather_with_limit(
    coros: Iterable[Awaitable[T]],
    limit: int = 10,
) -> list[T]:
    """限制并发上限的 gather。

    使用信号量控制同时运行的协程数,避免一次性启动过多任务。
    """
    if limit <= 0:
        raise ValueError("limit 必须为正数")
    sem = asyncio.Semaphore(limit)
    results: list[T | None] = [None] * len(coros) if isinstance(coros, Sequence) else []

    async def _wrap(idx: int, c: Awaitable[T]) -> None:
        async with sem:
            result = await c
        if isinstance(coros, Sequence):
            results[idx] = result
        else:
            results.append(result)

    tasks = [_wrap(i, c) for i, c in enumerate(coros)]
    await asyncio.gather(*tasks, return_exceptions=False)
    return results  # type: ignore[return-value]


async def run_in_batches(
    items: Sequence[T],
    handler: Callable[[T], Awaitable[R]],
    batch_size: int = 20,
    concurrency: int = 4,
) -> list[R]:
    """分批并发处理。"""
    if batch_size <= 0 or concurrency <= 0:
        raise ValueError("batch_size 和 concurrency 必须为正数")
    out: list[R] = []
    for batch in chunked(items, batch_size):
        results = await gather_with_limit(
            (handler(item) for item in batch),
            limit=concurrency,
        )
        out.extend(results)
    return out


class BatchExecutor:
    """通用批执行器。

    - 累积任务到阈值后批量触发
    - 支持 flush_now 强制立即处理
    - 可选最大延迟(到点自动 flush)
    """

    def __init__(
        self,
        handler: Callable[[list[T]], Awaitable[list[R]]],
        batch_size: int = 32,
        max_delay: float = 0.5,
    ) -> None:
        self._handler = handler
        self._batch_size = batch_size
        self._max_delay = max_delay
        self._buffer: list[T] = []
        self._lock = asyncio.Lock()
        self._timer_handle: asyncio.TimerHandle | None = None
        self._closed = False
        self._pending_results: list[asyncio.Future[list[R]]] = []
        self._loop: asyncio.AbstractEventLoop | None = None

    async def submit(self, item: T) -> R:
        if self._closed:
            raise RuntimeError("BatchExecutor 已关闭")
        if self._loop is None:
            self._loop = asyncio.get_running_loop()
        future: asyncio.Future[R] = asyncio.get_running_loop().create_future()
        async with self._lock:
            self._buffer.append(item)
            if len(self._pending_results) == len(self._buffer) - 1:
                # 同步创建对应 future
                pass
            # 简化:对每个 item 创建一个 future,但 handler 返回的是批量结果
            # 用一个简单办法:为每个 item 创建 future,在 flush 时填充
            self._pending_results.append(future)  # type: ignore[arg-type]
            if len(self._buffer) >= self._batch_size:
                await self._flush()
            else:
                self._schedule_timer()
        return await future

    def _schedule_timer(self) -> None:
        if self._loop is None:
            return
        if self._timer_handle is not None:
            self._timer_handle.cancel()
        self._timer_handle = self._loop.call_later(
            self._max_delay, lambda: asyncio.ensure_future(self._flush())
        )

    async def _flush(self) -> None:
        async with self._lock:
            if not self._buffer:
                return
            items = self._buffer
            futures = self._pending_results
            self._buffer = []
            self._pending_results = []
            if self._timer_handle is not None:
                self._timer_handle.cancel()
                self._timer_handle = None
        try:
            results = await self._handler(items)
        except Exception as e:
            for f in futures:
                if not f.done():
                    f.set_exception(e)
            return
        if len(results) != len(futures):
            err = RuntimeError(
                f"BatchExecutor 结果数量 {len(results)} 与提交 {len(futures)} 不一致"
            )
            for f in futures:
                if not f.done():
                    f.set_exception(err)
            return
        for f, r in zip(futures, results, strict=False):
            if not f.done():
                f.set_result(r)

    async def flush(self) -> None:
        await self._flush()

    async def close(self) -> None:
        self._closed = True
        await self._flush()


__all__ = [
    "chunked",
    "gather_with_limit",
    "run_in_batches",
    "BatchExecutor",
]
