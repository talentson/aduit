"""R183: 实时推送 API 路由(SSE + WebSocket)。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from app.api.deps import require_admin
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.sse import get_sse_broker, sse_response
from app.core.task_progress import (
    publish_task_completion,
    publish_task_progress,
)
from app.core.websocket import (
    WSMessage,
    get_ws_broker,
)

router = APIRouter(tags=["实时推送"])


def _validate_token(token: str) -> dict | None:
    """从token参数验证用户，用于SSE/WS无法传Header的场景。"""
    if not token:
        return None
    from app.core.security import decode_token
    settings = get_settings()
    try:
        payload = decode_token(token, settings.secret_key, expected_type="access")
        return {"id": payload.get("sub"), "role": payload.get("role", "user")}
    except Exception:
        return None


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
    token: str = Query(default=""),
):
    """SSE 端点,订阅指定频道(需要认证)。"""
    user = _validate_token(token)
    if not user:
        raise HTTPException(401, "Authentication required")
    return sse_response(channel, user_id=str(user["id"]))


@router.get("/sse")
async def sse_default(
    request: Request,
    token: str = Query(default=""),
):
    """默认 SSE 端点(需要认证)。"""
    user = _validate_token(token)
    if not user:
        raise HTTPException(401, "Authentication required")
    return sse_response("default", user_id=str(user["id"]))


@router.post("/publish")
async def publish(
    payload: PublishIn,
    admin: dict = Depends(require_admin),
) -> dict[str, Any]:
    """发布消息(管理员使用)。"""
    broker = get_sse_broker()
    sent = await broker.publish(payload.channel, payload.data, event=payload.event)
    return {"sent": sent, "channel": payload.channel}


# ────────────── WebSocket 端点 ──────────────


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str = Query(default="")):
    """WebSocket 主端点(需要认证)。"""
    user = _validate_token(token)
    if not user:
        await websocket.close(code=4001, reason="Authentication required")
        return
    await websocket.accept()
    broker = get_ws_broker()
    conn = await broker.connect(websocket, user_id=str(user["id"]))
    try:
        while True:
            raw = await websocket.receive_text()
            response = await broker.handle_message(conn.conn_id, raw)
            if response:
                await websocket.send_text(response.encode())
    except WebSocketDisconnect:
        pass
    except AppError:
        raise
    except Exception:
        pass
    finally:
        await broker.disconnect(conn.conn_id)


@router.websocket("/ws/task/{task_id}")
async def task_websocket(
    websocket: WebSocket,
    task_id: str,
    token: str = Query(default=""),
):
    """任务进度 WebSocket 端点(自动加入 task 房间，需要认证)。"""
    user = _validate_token(token)
    if not user:
        await websocket.close(code=4001, reason="Authentication required")
        return
    await websocket.accept()
    broker = get_ws_broker()
    conn = await broker.connect(websocket, user_id=str(user["id"]))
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
    except AppError:
        raise
    except Exception:
        pass
    finally:
        await broker.disconnect(conn.conn_id)


@router.post("/broadcast")
async def broadcast(
    payload: BroadcastIn,
    admin: dict = Depends(require_admin),
) -> dict[str, Any]:
    """广播消息到 WebSocket 房间(管理员使用)。"""
    broker = get_ws_broker()
    sent = await broker.broadcast_room(
        payload.room,
        WSMessage(type=payload.type, data=payload.data),
    )
    return {"sent": sent, "room": payload.room}


@router.get("/stats")
async def realtime_stats(
    admin: dict = Depends(require_admin),
) -> dict[str, Any]:
    """实时推送统计(管理员使用)。"""
    from app.core.realtime_perf import (
        get_backpressure_monitor,
        get_connection_pool,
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
