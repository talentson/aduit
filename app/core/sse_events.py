"""SSE 事件类型与编码（QW-4.2）

定义 v1 契约的事件类型枚举和编码器。与 docs/SSE_PROTOCOL.md 同步。
"""
from __future__ import annotations
import json
from enum import Enum
from typing import Any, Optional


class SseEventType(str, Enum):
    TOKEN = "token"
    PROGRESS = "progress"
    FINDING = "finding"
    METRIC = "metric"
    ISSUE = "issue"
    DONE = "done"
    ERROR = "error"
    HEARTBEAT = "heartbeat"


def encode_sse_event(
    event_type: SseEventType,
    payload: dict[str, Any],
    event_id: Optional[str] = None,
) -> str:
    """编码为 SSE wire 格式（双换行结尾）。"""
    lines = [f"event: {event_type.value}"]
    if event_id:
        lines.append(f"id: {event_id}")
    data_str = json.dumps(payload, ensure_ascii=False)
    # SSE 规范要求每行 data: 前缀；多行用多个 data: 行
    for line in data_str.splitlines() or [""]:
        lines.append(f"data: {line}")
    return "\n".join(lines) + "\n\n"


__all__ = ["SseEventType", "encode_sse_event"]
