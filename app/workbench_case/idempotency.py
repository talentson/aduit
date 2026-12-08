"""持久化幂等请求结果，供 enter 及后续 ZJ/DG 写操作复用。"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.models import IdempotencyRecord


def request_hash(payload: Any = None) -> str:
    """请求体摘要；不把幂等键或 Authorization 纳入业务请求。"""
    canonical = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class IdempotencyConflict(ValueError):
    def __init__(self, message: str = "同一幂等键已用于不同请求，请核对后重试"):
        super().__init__(message)


def fingerprint_request(action: str, payload: Any = None) -> str:
    canonical = json.dumps(
        {"action": action, "payload": payload},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def find_idempotent(
    session: AsyncSession,
    *,
    actor: str,
    key: str,
    action: str,
    request_hash: str,
) -> IdempotencyRecord | None:
    if not key:
        return None
    row = await session.scalar(
        select(IdempotencyRecord).where(
            IdempotencyRecord.actor == str(actor),
            IdempotencyRecord.idempotency_key == key,
            IdempotencyRecord.action == action,
        )
    )
    if row is None:
        return None
    if row.request_hash != request_hash:
        raise IdempotencyConflict()
    return row


async def save_idempotent(
    session: AsyncSession,
    *,
    actor: str,
    key: str,
    action: str,
    request_hash: str,
    response: Any = None,
    status: str = "succeeded",
    project_id: str | None = None,
) -> IdempotencyRecord:
    row = await session.scalar(
        select(IdempotencyRecord).where(
            IdempotencyRecord.actor == str(actor),
            IdempotencyRecord.idempotency_key == key,
            IdempotencyRecord.action == action,
        )
    )
    if row is None:
        row = IdempotencyRecord(
            actor=str(actor), idempotency_key=key, action=action, request_hash=request_hash,
        )
        session.add(row)
    elif row.request_hash != request_hash:
        raise IdempotencyConflict()
    row.response_json = json.dumps(response, ensure_ascii=False, sort_keys=True) if response is not None else None
    row.status = status
    if project_id is not None:
        row.project_id = str(project_id)
    await session.flush()
    return row


def replay_response(row: IdempotencyRecord) -> dict[str, Any] | None:
    if row.status != "succeeded" or not row.response_json:
        return None
    parsed = json.loads(row.response_json)
    return parsed if isinstance(parsed, dict) else {"result": parsed}


async def begin_or_replay(
    session: AsyncSession,
    actor: str,
    key: str,
    action: str,
    digest: str,
    *,
    project_id: str | None = None,
) -> tuple[dict[str, Any] | None, IdempotencyRecord]:
    """在项目锁内调用；同一 key 的成功结果可重放，处理中不重复执行。"""
    row = await session.scalar(
        select(IdempotencyRecord).where(
            IdempotencyRecord.actor == str(actor),
            IdempotencyRecord.idempotency_key == key,
            IdempotencyRecord.action == action,
        )
    )
    if row is None:
        row = IdempotencyRecord(
            actor=str(actor), idempotency_key=key, action=action,
            request_hash=digest, status="in_progress", project_id=project_id,
        )
        session.add(row)
        await session.flush()
        return None, row
    if row.request_hash != digest:
        raise IdempotencyConflict()
    if project_id is not None and row.project_id not in (None, str(project_id)):
        raise IdempotencyConflict("幂等记录属于其他项目，禁止重放")
    replay = replay_response(row)
    if replay is not None:
        if project_id is not None and replay.get("project_id") not in (None, str(project_id)):
            raise IdempotencyConflict("幂等响应与当前项目不一致")
        return replay, row
    raise IdempotencyConflict("同一幂等请求正在处理或未成功完成；请先核对案卷状态，勿直接复用该键")


async def complete(
    session: AsyncSession,
    row: IdempotencyRecord,
    response: dict[str, Any],
) -> None:
    row.status = "succeeded"
    row.response_json = json.dumps(
        response, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str,
    )
    await session.flush()
