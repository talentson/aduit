"""审计轨迹查询与链校验（Phase 1 Task 4 / 裁定 R8；批 1 F3 校正分页与总数）。

GET  /api/v1/audit-events?limit=&offset=&action=&user_id=  → SYSTEM/READ（admin、superadmin）
POST /api/v1/audit-events/verify                           → SYSTEM/EXECUTE（admin、superadmin）

授权用的是 `app/core/permissions.py` 里已有的矩阵行，不新造等级（R8）：
`READ` 给只读型查看，`EXECUTE` 给"重算整条链"这个动作 —— 它不改任何数据，但会把全表
扫一遍（成本随链长度线性增长，见 docs/KNOWN_GAPS.md），所以不给只读角色。

两条响应的形状以**代码为准**，不在注释里留旧版本：
  - `GET` → `data = {items, total, offset, limit, ...}`，其中 `total` 是**这份过滤条件下
    的总行数**（一次 count 查询），不是本页长度；页长不够用时读侧能自己看出"还有更多"。
  - `POST /verify` → `data = {ok, broken_at, total, empty, reason}`（五个键）。
    `empty` 是"整张表一行都没有"这一独立状态（无留痕 ≠ 链完整，FIX-B），
    `reason` 是断链那一态的细分原因词表，见 `app/services/chain_audit.py`。

链校验**不往链里写审计**：一次校验如果又落一行，它就不是在验刚才那份数据了，
而是在边验边改。谁执行了校验由应用日志与网关留痕。
"""
from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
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


def _ts_utc_iso(ts: datetime | None) -> str | None:
    """时间戳出参：显式打 UTC 标记。

    列类型是不带时区的 `DateTime`，库里存的就是 naive UTC（写入侧规范化见
    `chain_audit._ts_canonical`）。原先这里直接 `ts.isoformat()`，客户端拿到的是
    `2026-10-18T17:24:44.369818` —— 无法区分"这是 UTC"与"这是本地时间"与"这没有时间区信息"，
    而留痕时间是跨系统比对（谁在什么时候动了哪一行）唯一能对齐的键。
    naive 按 UTC 补上 `+00:00`；真带时区的值换算到 UTC 再输出，绝不假装它是本地时间。
    """
    if ts is None:
        return None
    if ts.tzinfo is None:
        return ts.replace(tzinfo=UTC).isoformat()
    return ts.astimezone(UTC).isoformat()


def _serialize(row: AuditEvent) -> dict[str, Any]:
    """显式投影 —— 绝不把 ORM 对象直接返回给客户端。

    哈希值一并给出，理由与"只回一个 ok=True"相反：审计员要能自己重算、能拿这两串去
    跨系统比对，否则"链没断"这句话仍然只有服务端一家之言。HMAC 摘要不泄露密钥。
    """
    return {
        "seq": row.seq,
        "ts": _ts_utc_iso(row.ts),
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
    limit: int = Query(100, ge=1, le=500, description="本页最多返回多少条（新→旧，按 seq 倒序）"),
    offset: int = Query(0, ge=0, description="跳过多少条（与过滤条件同一套谓词）"),
    action: str | None = Query(None, description="按动作精确过滤，如 login / login_mfa"),
    user_id: str | None = Query(None, description="按操作者 ID 精确过滤"),
    user: dict = Depends(require_action(Resource.SYSTEM, Action.READ)),
    session: AsyncSession = Depends(get_db),
):
    """列出已落库的审计事件（含每行的 prev_hash / hash，便于自行重算）。

    过滤值先 strip：与写入侧一致，纯空白按"没有这个过滤"处理。

    `total` 走一次独立的 count 查询，与列表用**同一份谓词**（批 1 F3 / 评审 T4-8）：
    旧实现把 `len(items)` 当 total 返回，于是"我只看到了最近 100 条"被说成"这条链一共
    100 行"—— 一份被截断的读取冒充完整读取，正是本 Phase 要消灭的失效模式，而它长在
    合规审阅者用来翻页的那条端点上。翻页越界返回空列表，不回绕。
    """
    clean_action = action.strip() if action and action.strip() else None
    clean_user_id = user_id.strip() if user_id and user_id.strip() else None
    filters = []
    if clean_action:
        filters.append(AuditEvent.action == clean_action)
    if clean_user_id:
        filters.append(AuditEvent.user_id == clean_user_id)

    total = (
        await session.scalar(
            select(func.count()).select_from(AuditEvent).where(*filters)
        )
        or 0
    )
    stmt = (
        select(AuditEvent)
        .where(*filters)
        .order_by(AuditEvent.seq.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = list((await session.scalars(stmt)).all())
    items = [_serialize(row) for row in rows]
    return api_success(
        data={
            "items": items,
            "total": int(total),
            "offset": offset,
            "limit": limit,
            "returned": len(items),
        },
        meta={
            "order": "seq_desc",
            "limit": limit,
            "offset": offset,
            "action": clean_action,
            "user_id": clean_user_id,
            "has_more": offset + len(items) < int(total),
            # N107：与 `/dashboard/activity-log/*`（进程内易失活动日志）区分。
            # 那一边在响应里声明 `authoritative=false / volatile=true`；这一边是落库的哈希链。
            "source": "audit_events",
            "authoritative": True,
            "volatile": False,
            "tamper_evident": True,
            "note": "已落库、按 seq 串成 HMAC 链的审计轨迹；每行带 prev_hash/hash，可离线重算",
        },
    )


@router.post("/verify", summary="重算整条审计链")
async def verify_audit_chain_endpoint(
    user: dict = Depends(require_action(Resource.SYSTEM, Action.EXECUTE)),
    session: AsyncSession = Depends(get_db),
):
    """从一次全新的库读取重算整条链，返回 `{ok, broken_at, total, empty, reason}`。

    五个键一个都不能少说（批 1 F3）：`empty` 是"整张表没有留痕"这一独立状态 —— 它不是
    `ok=True` 的同义词，把两者混读等于让"删空整张表"过关；`reason` 是断链的细分原因
    （`seq_gap` / `prev_hash_mismatch` / `hash_mismatch` / `suspected_key_change` /
    `chain_head_not_first`），词表定义在 `app/services/chain_audit.py`。

    断链也回 HTTP 200：这里的 200 表示"校验跑完了"，结论在 `data.ok` 里；
    非零退出码那种"失败即红"的语义属于 `scripts/verify_audit_chain.py`（合规门禁与 CI）。
    """
    report = await verify_chain(session)
    return api_success(
        data=report.to_dict(),
        meta={"checked_by": user.get("username"), "scope": "full_table"},
    )
