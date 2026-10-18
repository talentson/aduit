"""审计结论查询 API（Phase 1 Task 3 / R3）。

GET /api/v1/findings?project_id=&module=&kind=&limit=

过滤维度只有 project_id / module / kind 三个：`audit_findings` 今天没有行级归属
模型（`created_by` 只做留痕，不参与鉴权），任何具备 `DATA.READ` 的角色都能看到
**全部**结论。这与应用其它部分当前的粗粒度授权一致，属于已知债务 —— 这里刻意
不发明行级安全，等 Phase 2 把 project_id/run_id 拆开、并把 owner 校验接上
（`is_owner_or_admin` 目前 0 处引用）再收紧。

`project_id` 这一列还承载"运行/记录 ID"的第二含义（docs/KNOWN_GAPS.md N42），
所以按项目过滤时可能同时列出以运行编号归档的结论。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.api.response import api_success
from app.core.permissions import Action, Resource, require_action
from app.infrastructure.audit_models import AuditFinding
from app.services.finding_service import finding_detail, list_findings

router = APIRouter()


def _serialize(row: AuditFinding) -> dict[str, Any]:
    """显式投影 —— 绝不把 ORM 对象直接返回给客户端。"""
    return {
        "id": row.id,
        "project_id": row.project_id,
        "module": row.module,
        "kind": row.kind,
        "title": row.title,
        "severity": row.severity,
        "source": row.source,
        "llm_provider": row.llm_provider,
        "reviewed": bool(row.reviewed),
        "created_by": row.created_by,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "detail": finding_detail(row),
    }


@router.get("", summary="查询已落库的审计结论")
async def list_audit_findings(
    project_id: str | None = Query(None, description="项目 ID；无项目上下文时为运行/记录 ID（N42）"),
    module: str | None = Query(None, description="产生结论的模块，如 bid_review"),
    kind: str | None = Query(None, description="结论类别，如 collusion / compliance / detection / detection_run"),
    limit: int = Query(100, ge=1, le=500, description="最多返回多少条（新→旧）"),
    user: dict = Depends(require_action(Resource.DATA, Action.READ)),
    session: AsyncSession = Depends(get_db),
):
    rows = await list_findings(
        session,
        project_id=project_id,
        module=module,
        kind=kind,
        limit=limit,
    )
    items = [_serialize(row) for row in rows]
    return api_success(data={"items": items, "total": len(items)})
