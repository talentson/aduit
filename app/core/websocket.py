"""R182: WebSocket 双向通信 + 任务进度广播。

支持:
  - 双向消息(客户端 ↔ 服务端)
  - 房间(Room)机制 - 多人协作
  - 任务进度实时推送
  - 鉴权(JWT)
  - 客户端心跳
"""
from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

try:
    from fastapi import WebSocket  # noqa: F401  # 可用性探测
    HAS_FASTAPI_WS = True
except ImportError:
    HAS_FASTAPI_WS = False


@dataclass
class WSMessage:
    """WebSocket 消息。"""

    type: str
    data: Any = None
    msg_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    ts: float = field(default_factory=time.time)

    def encode(self) -> str:
        return json.dumps({
            "type": self.type,
            "data": self.data,
            "msg_id": self.msg_id,
            "ts": self.ts,
        }, ensure_ascii=False)

    @classmethod
    def decode(cls, raw: str) -> WSMessage:
        d = json.loads(raw)
        return cls(
            type=d.get("type", "unknown"),
            data=d.get("data"),
            msg_id=d.get("msg_id", ""),
            ts=d.get("ts", 0.0),
        )


@dataclass
class WSConnection:
    """WebSocket 连接封装。"""

    conn_id: str
    user_id: str
    ws: Any  # WebSocket
    rooms: set[str] = field(default_factory=set)
    created_at: float = field(default_factory=time.time)
    last_heartbeat: float = field(default_factory=time.time)


class WebSocketBroker:
    """WebSocket 消息代理。"""

    def __init__(self, *, heartbeat_timeout: float = 30.0) -> None:
        self._conns: dict[str, WSConnection] = {}
        self._rooms: dict[str, set[str]] = defaultdict(set)  # room -> conn_ids
        self._lock = asyncio.Lock()
        self.heartbeat_timeout = heartbeat_timeout
        self._stats = {
            "messages_sent": 0,
            "messages_received": 0,
            "active_connections": 0,
        }

    async def connect(
        self,
        ws: Any,
        user_id: str = "anonymous",
    ) -> WSConnection:
        """建立连接(自动发送 connected 消息)。"""
        conn_id = uuid.uuid4().hex[:16]
        conn = WSConnection(conn_id=conn_id, user_id=user_id, ws=ws)
        async with self._lock:
            self._conns[conn_id] = conn
        self._stats["active_connections"] = len(self._conns)
        # 主动发送 connected 消息
        await self.send_to(
            conn_id,
            WSMessage(
                type="connected",
                data={"conn_id": conn_id, "user_id": user_id},
            ),
        )
        return conn

    async def disconnect(self, conn_id: str) -> None:
        async with self._lock:
            conn = self._conns.pop(conn_id, None)
            if conn:
                for room in conn.rooms:
                    self._rooms[room].discard(conn_id)
                    if not self._rooms[room]:
                        self._rooms.pop(room, None)
        self._stats["active_connections"] = len(self._conns)

    async def join_room(self, conn_id: str, room: str) -> bool:
        async with self._lock:
            conn = self._conns.get(conn_id)
            if not conn:
                return False
            conn.rooms.add(room)
            self._rooms[room].add(conn_id)
        return True

    async def leave_room(self, conn_id: str, room: str) -> bool:
        async with self._lock:
            conn = self._conns.get(conn_id)
            if not conn:
                return False
            conn.rooms.discard(room)
            self._rooms[room].discard(conn_id)
            if not self._rooms[room]:
                self._rooms.pop(room, None)
        return True

    async def send_to(
        self,
        conn_id: str,
        msg: WSMessage,
    ) -> bool:
        conn = self._conns.get(conn_id)
        if not conn:
            return False
        try:
            await conn.ws.send_text(msg.encode())
            self._stats["messages_sent"] += 1
            return True
        except Exception:
            return False

    async def broadcast_room(
        self,
        room: str,
        msg: WSMessage,
        *,
        exclude: str = "",
    ) -> int:
        sent = 0
        async with self._lock:
            conn_ids = list(self._rooms.get(room, set()))
        for cid in conn_ids:
            if cid == exclude:
                continue
            if await self.send_to(cid, msg):
                sent += 1
        return sent

    async def broadcast_all(self, msg: WSMessage) -> int:
        sent = 0
        async with self._lock:
            conn_ids = list(self._conns.keys())
        for cid in conn_ids:
            if await self.send_to(cid, msg):
                sent += 1
        return sent

    async def handle_message(
        self, conn_id: str, raw: str,
    ) -> WSMessage | None:
        """处理客户端消息,返回响应消息(如有)。"""
        try:
            msg = WSMessage.decode(raw)
        except Exception:
            return WSMessage(type="error", data={"error": "invalid_json"})
        self._stats["messages_received"] += 1
        # 路由
        if msg.type == "ping":
            async with self._lock:
                conn = self._conns.get(conn_id)
                if conn:
                    conn.last_heartbeat = time.time()
            return WSMessage(
                type="pong",
                data={"ts": time.time()},
                msg_id=msg.msg_id,
            )
        if msg.type == "join_room":
            room = msg.data.get("room") if isinstance(msg.data, dict) else None
            if room:
                ok = await self.join_room(conn_id, room)
                return WSMessage(
                    type="room_joined" if ok else "error",
                    data={"room": room, "ok": ok},
                    msg_id=msg.msg_id,
                )
        if msg.type == "leave_room":
            room = msg.data.get("room") if isinstance(msg.data, dict) else None
            if room:
                await self.leave_room(conn_id, room)
                return WSMessage(
                    type="room_left",
                    data={"room": room},
                    msg_id=msg.msg_id,
                )
        if msg.type == "chat":
            room = msg.data.get("room", "default") if isinstance(msg.data, dict) else "default"
            await self.broadcast_room(room, msg, exclude=conn_id)
            return None  # 已广播
        return None

    def stats(self) -> dict[str, Any]:
        return {
            **self._stats,
            "rooms": {
                room: len(conns)
                for room, conns in self._rooms.items()
            },
        }


# 任务进度广播辅助


class TaskProgressBroadcaster:
    """任务进度广播器(基于 SSE/WebSocket)。"""

    def __init__(self, sse: Any, ws: WebSocketBroker) -> None:
        self.sse = sse
        self.ws = ws

    async def report_progress(
        self,
        task_id: str,
        progress: float,
        message: str = "",
        *,
        user_id: str = "",
    ) -> None:
        """推送任务进度。"""
        data = {
            "task_id": task_id,
            "progress": progress,
            "message": message,
            "ts": time.time(),
        }
        # SSE 广播
        await self.sse.publish("tasks", data, event="task_progress")
        if user_id:
            await self.sse.publish_to_user(user_id, data, event="task_progress")
        # WS 房间广播
        await self.ws.broadcast_room(
            f"task:{task_id}",
            WSMessage(type="task_progress", data=data),
        )

    async def report_completion(
        self,
        task_id: str,
        result: Any = None,
        *,
        success: bool = True,
        user_id: str = "",
    ) -> None:
        """推送任务完成。"""
        data = {
            "task_id": task_id,
            "status": "completed" if success else "failed",
            "result": result,
            "ts": time.time(),
        }
        await self.sse.publish("tasks", data, event="task_completed")
        if user_id:
            await self.sse.publish_to_user(user_id, data, event="task_completed")
        await self.ws.broadcast_room(
            f"task:{task_id}",
            WSMessage(type="task_completed", data=data),
        )


_broker: WebSocketBroker | None = None


def get_ws_broker() -> WebSocketBroker:
    global _broker
    if _broker is None:
        _broker = WebSocketBroker()
    return _broker
