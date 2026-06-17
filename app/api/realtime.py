"""R183: 实时推送 API 路由(SSE + WebSocket)。"""
from __future__ import annotations

import asyncio
import json
import time
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from app.core.sse import get_sse_broker, sse_response
from app.core.task_progress import (
    get_progress_broadcaster, publish_task_progress, publish_task_completion,
)
from app.core.websocket import (
    WSMessage, WebSocketBroker, get_ws_broker,
)


router = APIRouter(tags=["实时推送"])


# ────────────── Schemas ──────────────


class PublishIn(BaseModel):
    channel: str = "default"
    event: str = "message"
    data: Any


class BroadcastIn(BaseModel):
    room: str
    type: str
    data: Any


class TaskProgressIn(BaseModel):
    task_id: str
    progress: float = 0.0
    message: str = ""
    user_id: str = ""


class TaskCompleteIn(BaseModel):
    task_id: str
    result: Any = None
    success: bool = True
    user_id: str = ""


# ────────────── SSE 端点 ──────────────


@router.get("/sse/{channel}")
async def sse_endpoint(
    channel: str,
    request: Request,
    user_id: str = Query(default=""),
):
    """SSE 端点,订阅指定频道。"""
    return sse_response(channel, user_id=user_id)


@router.get("/sse")
async def sse_default(
    request: Request,
    user_id: str = Query(default=""),
):
    """默认 SSE 端点。"""
    return sse_response("default", user_id=user_id)


@router.post("/publish")
async def publish(payload: PublishIn) -> dict[str, Any]:
    """发布消息(管理员/系统内部使用)。"""
    broker = get_sse_broker()
    sent = await broker.publish(payload.channel, payload.data, event=payload.event)
    return {"sent": sent, "channel": payload.channel}


# ────────────── WebSocket 端点 ──────────────


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket 主端点。"""
    await websocket.accept()
    broker = get_ws_broker()
    conn = await broker.connect(websocket)
    try:
        while True:
            raw = await websocket.receive_text()
            response = await broker.handle_message(conn.conn_id, raw)
            if response:
                await websocket.send_text(response.encode())
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        await broker.disconnect(conn.conn_id)


@router.websocket("/ws/task/{task_id}")
async def task_websocket(websocket: WebSocket, task_id: str):
    """任务进度 WebSocket 端点(自动加入 task 房间)。"""
    await websocket.accept()
    broker = get_ws_broker()
    conn = await broker.connect(websocket)
    await broker.join_room(conn.conn_id, f"task:{task_id}")
    try:
        await websocket.send_text(WSMessage(
            type="subscribed",
            data={"task_id": task_id, "room": f"task:{task_id}"},
        ).encode())
        while True:
            raw = await websocket.receive_text()
            response = await broker.handle_message(conn.conn_id, raw)
            if response:
                await websocket.send_text(response.encode())
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        await broker.disconnect(conn.conn_id)


@router.post("/broadcast")
async def broadcast(payload: BroadcastIn) -> dict[str, Any]:
    """广播消息到 WebSocket 房间。"""
    broker = get_ws_broker()
    sent = await broker.broadcast_room(
        payload.room,
        WSMessage(type=payload.type, data=payload.data),
    )
    return {"sent": sent, "room": payload.room}


@router.get("/stats")
async def realtime_stats() -> dict[str, Any]:
    """实时推送统计。"""
    from app.core.realtime_perf import (
        get_connection_pool, get_backpressure_monitor,
    )
    sse = get_sse_broker()
    ws = get_ws_broker()
    return {
        "sse": sse.stats(),
        "ws": ws.stats(),
        "perf": {
            "pool": get_connection_pool().stats(),
            "backpressure": get_backpressure_monitor().stats(),
        },
    }


# ────────────── 任务进度推送 (R188) ──────────────


@router.post("/tasks/progress")
async def report_task_progress(payload: TaskProgressIn) -> dict[str, Any]:
    """上报任务进度(供系统内部服务调用)。"""
    await publish_task_progress(
        payload.task_id,
        payload.progress,
        payload.message,
        user_id=payload.user_id,
    )
    return {
        "task_id": payload.task_id,
        "progress": payload.progress,
        "message": payload.message,
    }


@router.post("/tasks/complete")
async def report_task_completion(payload: TaskCompleteIn) -> dict[str, Any]:
    """上报任务完成。"""
    await publish_task_completion(
        payload.task_id,
        payload.result,
        success=payload.success,
        user_id=payload.user_id,
    )
    return {
        "task_id": payload.task_id,
        "status": "completed" if payload.success else "failed",
    }
