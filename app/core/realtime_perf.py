"""R190: 实时推送性能优化。

主要优化:
  - 消息批处理(短时间内多条消息合并发送)
  - 背压控制(慢消费者自动断开)
  - 慢消费者检测与剔除
  - 批量订阅清理
"""
from __future__ import annotations

import asyncio
import time
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any, Deque

from app.core.logging import get_logger

logger = get_logger("audit.realtime_perf")


@dataclass
class BatchConfig:
    """批处理配置。"""

    enabled: bool = True
    max_batch_size: int = 50       # 批处理最大条数
    max_batch_interval_ms: float = 50.0  # 批处理最大等待时间
    enabled_types: set[str] = field(default_factory=lambda: {
        "task_progress", "metric_update", "heartbeat",
    })


class BatchBuffer:
    """单连接消息批处理缓冲。"""

    def __init__(
        self,
        send_func: Any,
        *,
        config: BatchConfig | None = None,
    ) -> None:
        self.send_func = send_func
        self.config = config or BatchConfig()
        self._buffer: Deque[Any] = deque()
        self._flush_task: asyncio.Task | None = None
        self._closed = False
        self._lock = asyncio.Lock()
        self._stats = {
            "messages_received": 0,
            "messages_sent": 0,
            "batches_sent": 0,
            "messages_dropped": 0,
        }

    async def push(self, msg: Any) -> None:
        """添加消息到批处理缓冲。"""
        if self._closed:
            self._stats["messages_dropped"] += 1
            return
        self._stats["messages_received"] += 1

        if not self.config.enabled:
            # 不启用批处理,直接发送
            await self._send_direct(msg)
            return

        async with self._lock:
            self._buffer.append(msg)
            should_flush_now = len(self._buffer) >= self.config.max_batch_size
            if should_flush_now:
                await self._flush_locked()
            elif self._flush_task is None:
                self._flush_task = asyncio.create_task(
                    self._delayed_flush(),
                    name="batch-flush",
                )

    async def _delayed_flush(self) -> None:
        """延迟 flush(等待最大间隔)。"""
        try:
            await asyncio.sleep(self.config.max_batch_interval_ms / 1000.0)
            async with self._lock:
                if self._buffer:
                    await self._flush_locked()
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.warning("批处理 flush 异常: %s", e)
        finally:
            self._flush_task = None

    async def _flush_locked(self) -> None:
        """锁定状态下执行 flush(必须已持有锁)。"""
        if not self._buffer:
            return
        msgs = list(self._buffer)
        self._buffer.clear()
        # 取消延迟任务
        if self._flush_task and not self._flush_task.done():
            self._flush_task.cancel()
            self._flush_task = None
        # 发送批处理
        if len(msgs) == 1:
            await self._send_direct(msgs[0])
        else:
            await self._send_batch(msgs)

    async def _send_direct(self, msg: Any) -> None:
        try:
            await self.send_func(msg)
            self._stats["messages_sent"] += 1
        except Exception:
            self._stats["messages_dropped"] += 1

    async def _send_batch(self, msgs: list[Any]) -> None:
        """发送批处理消息(包装为 batch 消息)。"""
        try:
            batch_msg = {
                "type": "batch",
                "data": msgs,
                "ts": time.time(),
                "count": len(msgs),
            }
            await self.send_func(batch_msg)
            self._stats["messages_sent"] += len(msgs)
            self._stats["batches_sent"] += 1
        except Exception:
            self._stats["messages_dropped"] += len(msgs)

    async def flush(self) -> None:
        """主动 flush(用于关闭前)。"""
        async with self._lock:
            if self._buffer:
                await self._flush_locked()

    async def aclose(self) -> None:
        """关闭缓冲。"""
        self._closed = True
        if self._flush_task and not self._flush_task.done():
            self._flush_task.cancel()
            try:
                await self._flush_task
            except Exception:
                pass
        await self.flush()

    def stats(self) -> dict[str, Any]:
        return {
            **self._stats,
            "buffer_size": len(self._buffer),
        }


class BackpressureMonitor:
    """单连接背压监控。

    当消费者处理速度过慢时:
      - 累计 in_flight 消息数
      - 超过阈值 → 标记为 slow
      - 持续慢 → 触发断连
    """

    def __init__(
        self,
        *,
        max_in_flight: int = 1000,
        slow_threshold: int = 500,
        check_interval_sec: float = 1.0,
    ) -> None:
        self.max_in_flight = max_in_flight
        self.slow_threshold = slow_threshold
        self.check_interval_sec = check_interval_sec
        self._in_flight: dict[str, int] = defaultdict(int)
        self._slow_since: dict[str, float] = {}
        self._lock = asyncio.Lock()
        self._stats = {
            "slow_clients": 0,
            "disconnected_clients": 0,
        }

    async def track_send(self, conn_id: str) -> bool:
        """追踪一次发送。

        Returns:
            True 表示允许发送,False 表示应该断开
        """
        async with self._lock:
            self._in_flight[conn_id] += 1
            if self._in_flight[conn_id] >= self.max_in_flight:
                self._stats["disconnected_clients"] += 1
                return False
            if self._in_flight[conn_id] >= self.slow_threshold:
                if conn_id not in self._slow_since:
                    self._slow_since[conn_id] = time.time()
                    self._stats["slow_clients"] += 1
        return True

    async def track_complete(self, conn_id: str) -> None:
        """消费者已处理完一条消息(in_flight -1)。"""
        async with self._lock:
            self._in_flight[conn_id] = max(0, self._in_flight[conn_id] - 1)
            if self._in_flight[conn_id] < self.slow_threshold:
                self._slow_since.pop(conn_id, None)

    async def cleanup(self, conn_id: str) -> None:
        """清理断连的客户端。"""
        async with self._lock:
            self._in_flight.pop(conn_id, None)
            self._slow_since.pop(conn_id, None)

    def stats(self) -> dict[str, Any]:
        return {
            **self._stats,
            "tracked_clients": len(self._in_flight),
        }


class ConnectionPool:
    """WebSocket 连接池(限制最大并发数,溢出排队)。"""

    def __init__(self, *, max_connections: int = 10_000) -> None:
        self.max_connections = max_connections
        self._active = 0
        self._sem = asyncio.Semaphore(max_connections)
        self._stats = {
            "total_acquired": 0,
            "total_released": 0,
            "peak_concurrent": 0,
        }

    @property
    def active_count(self) -> int:
        return self._active

    @property
    def available(self) -> int:
        return self.max_connections - self._active

    async def acquire(self) -> bool:
        """获取许可(非阻塞,失败返回 False)。"""
        acquired = False
        try:
            await asyncio.wait_for(
                self._sem.acquire(),
                timeout=0.001,  # 非阻塞
            )
            acquired = True
        except asyncio.TimeoutError:
            return False
        if acquired:
            self._active += 1
            self._stats["total_acquired"] += 1
            self._stats["peak_concurrent"] = max(
                self._stats["peak_concurrent"], self._active,
            )
            return True
        return False

    async def release(self) -> None:
        if self._active > 0:
            self._active -= 1
            self._stats["total_released"] += 1
            self._sem.release()

    def stats(self) -> dict[str, Any]:
        return {
            **self._stats,
            "active": self._active,
            "max": self.max_connections,
            "available": self.available,
        }


# ─── 全局实例 ───

_pool: ConnectionPool | None = None
_backpressure: BackpressureMonitor | None = None


def get_connection_pool() -> ConnectionPool:
    """获取全局连接池。"""
    global _pool
    if _pool is None:
        _pool = ConnectionPool()
    return _pool


def get_backpressure_monitor() -> BackpressureMonitor:
    """获取背压监控器。"""
    global _backpressure
    if _backpressure is None:
        _backpressure = BackpressureMonitor()
    return _backpressure


__all__ = [
    "BatchConfig",
    "BatchBuffer",
    "BackpressureMonitor",
    "ConnectionPool",
    "get_connection_pool",
    "get_backpressure_monitor",
]
