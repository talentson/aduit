"""工作台操作留痕：只保存对象标识、动作、结果和受控元数据。"""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.models import CaseOperation

_SENSITIVE_PARTS = (
    "password", "passwd", "token", "secret", "authorization", "cookie",
    "body", "content", "text", "prompt", "response", "document", "file_data",
    "idempotency_key", "api_key", "apikey",
)
_MAX_STRING = 300


def _is_sensitive_key(key: str) -> bool:
    lowered = key.lower()
    return any(part in lowered for part in _SENSITIVE_PARTS) or lowered in {"key", "request", "payload"}


def sanitize_metadata(value: Any, *, _depth: int = 0) -> Any:
    """递归移除可能含口令、令牌、请求正文或案卷正文的字段。"""
    if _depth > 5:
        return "[TRUNCATED]"
    if isinstance(value, dict):
        clean: dict[str, Any] = {}
        for raw_key, item in value.items():
            key = str(raw_key)
            if _is_sensitive_key(key):
                clean[key] = "[REDACTED]"
            else:
                clean[key] = sanitize_metadata(item, _depth=_depth + 1)
        return clean
    if isinstance(value, (list, tuple)):
        return [sanitize_metadata(item, _depth=_depth + 1) for item in value[:50]]
    if isinstance(value, str):
        return value[:_MAX_STRING]
    if value is None or isinstance(value, (int, float, bool)):
        return value
    return str(value)[:_MAX_STRING]


async def record_operation(
    session: AsyncSession,
    *,
    actor: str,
    action: str,
    result: str,
    project_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> CaseOperation:
    row = CaseOperation(
        actor=str(actor),
        action=action[:100],
        result=result[:40],
        project_id=str(project_id) if project_id else None,
        metadata_json=json.dumps(
            sanitize_metadata(metadata or {}), ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ),
    )
    session.add(row)
    await session.flush()
    return row
