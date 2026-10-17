"""R181: Server-Sent Events 实时推送。

支持:
  - 任务进度推送(报告生成 / 大模型推理)
  - 知识库更新广播
  - 系统通知
  - 心跳保活
  - 自动重连(客户端)
"""
from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections import defaultdict
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from fastapi import Request
from fastapi.responses import StreamingResponse


@dataclass
class SSEMessage:
    """SSE 消息。"""

    data: Any
    event: str = "message"
    id: str = ""
    retry: int | None = None

    def encode(self) -> str:
        lines = []
        if self.id:
            lines.append(f"id: {self.id}")
        if self.event and self.event != "message":
            lines.append(f"event: {self.event}")
        if self.retry is not None:
            lines.append(f"retry: {self.retry}")
        if isinstance(self.data, (dict, list)):
            data_str = json.dumps(self.data, ensure_ascii=False)
        else:
            data_str = str(self.data)
        for line in data_str.splitlines():
            lines.append(f"data: {line}")
        lines.append("")  # 消息结束空行
        lines.append("")
        return "\n".join(lines)


class SSEBroker:
    """SSE 消息代理(Pub/Sub)。"""

    def __init__(self, *, heartbeat_sec: float = 15.0) -> None:
        self._subscribers: dict[str, set[asyncio.Queue]] = defaultdict(set)
        self._user_subs: dict[str, set[str]] = defaultdict(set)  # user_id -> sub_ids
        self._lock = asyncio.Lock()
        self.heartbeat_sec = heartbeat_sec
        self._stats = {
            "messages_published": 0,
            "active_subscribers": 0,
        }

    async def subscribe(
        self,
        channel: str = "default",
        *,
        user_id: str = "",
    ) -> tuple[str, asyncio.Queue]:
        """订阅频道,返回 (sub_id, queue)。"""
        sub_id = uuid.uuid4().hex[:16]
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        async with self._lock:
            self._subscribers[channel].add(q)
            if user_id:
                self._user_subs[user_id].add(sub_id)
        self._stats["active_subscribers"] = sum(
            len(s) for s in self._subscribers.values()
        )
        return sub_id, q

    async def unsubscribe(
        self,
        channel: str,
        sub_id: str,
        q: asyncio.Queue,
        *,
        user_id: str = "",
    ) -> None:
        async with self._lock:
            self._subscribers[channel].discard(q)
            if not self._subscribers[channel]:
                self._subscribers.pop(channel, None)
            if user_id:
                self._user_subs[user_id].discard(sub_id)
        self._stats["active_subscribers"] = sum(
            len(s) for s in self._subscribers.values()
        )

    async def publish(
        self,
        channel: str,
        data: Any,
        *,
        event: str = "message",
    ) -> int:
        """发布消息到频道,返回已发送订阅者数。"""
        msg = SSEMessage(data=data, event=event, id=uuid.uuid4().hex[:8])
        sent = 0
        async with self._lock:
            queues = list(self._subscribers.get(channel, set()))
        for q in queues:
            try:
                q.put_nowait(msg)
                sent += 1
            except asyncio.QueueFull:
                # 队列满,丢弃最老的
                try:
                    q.get_nowait()
                    q.put_nowait(msg)
                    sent += 1
                except Exception:
                    pass
        self._stats["messages_published"] += 1
        return sent

    async def publish_to_user(
        self,
        user_id: str,
        data: Any,
        *,
        event: str = "message",
    ) -> int:
        """发布消息给指定用户。"""
        # user 频道
        return await self.publish(f"user:{user_id}", data, event=event)

    async def stream(
        self,
        channel: str = "default",
        *,
        user_id: str = "",
        request: Request | None = None,
    ) -> AsyncIterator[str]:
        """生成 SSE 流。"""
        sub_id, q = await self.subscribe(channel, user_id=user_id)
        try:
            # 初始连接消息
            yield SSEMessage(
                data={"type": "connected", "sub_id": sub_id, "channel": channel},
                event="connected",
            ).encode()
            last_heartbeat = time.time()
            while True:
                # 检测客户端断开
                if request is not None and await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=1.0)
                    yield msg.encode()
                except TimeoutError:
                    # 心跳
                    if time.time() - last_heartbeat > self.heartbeat_sec:
                        yield SSEMessage(
                            data={"type": "heartbeat", "ts": time.time()},
                            event="heartbeat",
                        ).encode()
                        last_heartbeat = time.time()
        finally:
            await self.unsubscribe(channel, sub_id, q, user_id=user_id)

    def stats(self) -> dict[str, Any]:
        return {
            **self._stats,
            "channels": list(self._subscribers.keys()),
        }


# 全局 broker
_broker: SSEBroker | None = None


def get_sse_broker() -> SSEBroker:
    global _broker
    if _broker is None:
        _broker = SSEBroker()
    return _broker


def sse_response(
    channel: str = "default",
    *,
    user_id: str = "",
) -> StreamingResponse:
    """构造 SSE 响应。"""
    broker = get_sse_broker()
    async def gen(request: Request):
        async for chunk in broker.stream(channel, user_id=user_id, request=request):
            yield chunk
    return StreamingResponse(
        gen({"type": "http"}),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
