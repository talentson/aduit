"""审计轨迹查询与链校验（Phase 1 Task 4 / 裁定 R8）。

GET  /api/v1/audit-events?limit=&action=&user_id=   → SYSTEM/READ（admin、superadmin）
POST /api/v1/audit-events/verify                    → SYSTEM/EXECUTE（admin、superadmin）

授权用的是 `app/core/permissions.py` 里已有的矩阵行，不新造等级（R8）：
`READ` 给只读型查看，`EXECUTE` 给"重算整条链"这个动作 —— 它不改任何数据，但会把全表
扫一遍（成本随链长度线性增长，见 docs/KNOWN_GAPS.md），所以不给只读角色。

链校验**不往链里写审计**：一次校验如果又落一行，它就不是在验刚才那份数据了，
而是在边验边改。谁执行了校验由应用日志与网关留痕。
"""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.api.response import api_success
from app.core.permissions import Action, Resource, require_action
from app.infrastructure.audit_models import AuditEvent
from app.services.chain_audit import verify_chain

router = APIRouter()


def _payload(row: AuditEvent) -> Any:
    """payload_json 尽量还原成对象给前端；坏 JSON 也要如实呈现，不能吞。"""
    try:
        return json.loads(row.payload_json)
    except (TypeError, ValueError):
        return {"unparsed": row.payload_json}


def _serialize(row: AuditEvent) -> dict[str, Any]:
    """显式投影 —— 绝不把 ORM 对象直接返回给客户端。

    哈希值一并给出，理由与"只回一个 ok=True"相反：审计员要能自己重算、能拿这两串去
    跨系统比对，否则"链没断"这句话仍然只有服务端一家之言。HMAC 摘要不泄露密钥。
    """
    return {
        "seq": row.seq,
        "ts": row.ts.isoformat() if row.ts else None,
        "action": row.action,
        "user_id": row.user_id,
        "username": row.username,
        "resource": row.resource,
        "path": row.path,
        "method": row.method,
        "status_code": row.status_code,
        "payload": _payload(row),
        "prev_hash": row.prev_hash,
        "hash": row.hash,
    }


@router.get("", summary="查询防篡改审计轨迹")
async def list_audit_events(
    limit: int = Query(100, ge=1, le=500, description="最多返回多少条（新→旧，按 seq 倒序）"),
    action: str | None = Query(None, description="按动作精确过滤，如 login / login_mfa"),
    user_id: str | None = Query(None, description="按操作者 ID 精确过滤"),
    user: dict = Depends(require_action(Resource.SYSTEM, Action.READ)),
    session: AsyncSession = Depends(get_db),
):
    """列出已落库的审计事件（含每行的 prev_hash / hash，便于自行重算）。

    过滤值先 strip：与写入侧一致，纯空白按"没有这个过滤"处理。
    """
    stmt = select(AuditEvent).order_by(AuditEvent.seq.desc()).limit(limit)
    clean_action = action.strip() if action and action.strip() else None
    clean_user_id = user_id.strip() if user_id and user_id.strip() else None
    if clean_action:
        stmt = stmt.where(AuditEvent.action == clean_action)
    if clean_user_id:
        stmt = stmt.where(AuditEvent.user_id == clean_user_id)
    rows = list((await session.scalars(stmt)).all())
    items = [_serialize(row) for row in rows]
    return api_success(
        data={"items": items, "total": len(items)},
        meta={"order": "seq_desc", "limit": limit, "action": clean_action, "user_id": clean_user_id},
    )


@router.post("/verify", summary="重算整条审计链")
async def verify_audit_chain_endpoint(
    user: dict = Depends(require_action(Resource.SYSTEM, Action.EXECUTE)),
    session: AsyncSession = Depends(get_db),
):
    """从一次全新的库读取重算整条链，返回 `{ok, broken_at, total}`。

    断链也回 HTTP 200：这里的 200 表示"校验跑完了"，结论在 `data.ok` 里；
    非零退出码那种"失败即红"的语义属于 `scripts/verify_audit_chain.py`（合规门禁与 CI）。
    """
    report = await verify_chain(session)
    return api_success(
        data=report.to_dict(),
        meta={"checked_by": user.get("username"), "scope": "full_table"},
    )
