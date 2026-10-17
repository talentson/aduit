"""R201-R210: 流式响应支持 (SSE / NDJSON) + 缓存预热。

设计:
  - SSE 端点(text/event-stream)
  - NDJSON 流式(更适合内部 API)
  - 缓存预热:启动后异步预热热点数据
"""
from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncGenerator

from fastapi.responses import StreamingResponse


async def sse_stream(
    generator: AsyncGenerator[dict, None],
    ping_interval: float = 15.0,
) -> AsyncGenerator[str, None]:
    """R201: SSE 格式化 — 每个事件 yield 一条 `data: ...\\n\\n`。
    周期性发送 ping 防止代理超时。
    """
    last_ping = time.time()
    async for item in generator:
        yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"
        # 周期性心跳
        if time.time() - last_ping > ping_interval:
            yield ": ping\n\n"
            last_ping = time.time()


async def ndjson_stream(
    generator: AsyncGenerator[dict, None],
) -> AsyncGenerator[bytes, None]:
    """R202: NDJSON 流式 — 适合大型数据集导出。"""
    async for item in generator:
        yield (json.dumps(item, ensure_ascii=False) + "\n").encode("utf-8")


def make_sse_response(generator: AsyncGenerator[dict, None]) -> StreamingResponse:
    """R203: 构造 SSE 响应。"""
    return StreamingResponse(
        sse_stream(generator),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # 禁用 nginx 缓冲
            "Connection": "keep-alive",
        },
    )


# ─── 缓存预热 ───
class CacheWarmer:
    """R204: 启动后异步预热热点数据,避免冷启动抖动。"""

    def __init__(self):
        self._warmed_keys: set[str] = set()
        self._tasks: set[asyncio.Task] = set()

    def register_warmer(
        self,
        name: str,
        loader: callable,
        ttl: float = 300.0,
        warm_at_startup: bool = True,
    ) -> None:
        """R205: 注册预热任务。"""
        from app.infrastructure.cache import get_cache
        cache = get_cache()

        async def warm():
            try:
                data = await loader()
                if data is not None:
                    await cache.set(name, data, ttl=ttl)
                    self._warmed_keys.add(name)
            except Exception as e:
                # 预热失败不致命
                from app.core.logging import get_logger
                logger = get_logger("audit.warm")
                logger.debug("Cache warm failed: %s: %s", name, e)

        if warm_at_startup:
            task = asyncio.create_task(warm())
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

    async def warm_all_now(self) -> int:
        """R206: 同步等待所有预热完成。"""
        if not self._tasks:
            return 0
        await asyncio.gather(*self._tasks, return_exceptions=True)
        return len(self._warmed_keys)

    def stats(self) -> dict:
        return {
            "warmed_keys": list(self._warmed_keys),
            "in_flight": len(self._tasks),
        }


_warmer: CacheWarmer | None = None


def get_cache_warmer() -> CacheWarmer:
    global _warmer
    if _warmer is None:
        _warmer = CacheWarmer()
    return _warmer


__all__ = [
    "sse_stream",
    "ndjson_stream",
    "make_sse_response",
    "CacheWarmer",
    "get_cache_warmer",
]
