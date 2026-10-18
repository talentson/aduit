"""审计结论查询 API（Phase 1 Task 3 / R3）。

GET /api/v1/findings?project_id=&module=&kind=&include_runs=&limit=

过滤维度只有 project_id / module / kind 三个：`audit_findings` 今天没有行级归属
模型（`created_by` 只做留痕，不参与鉴权），任何具备 `DATA.READ` 的角色都能看到
**全部**结论。这与应用其它部分当前的粗粒度授权一致，属于已知债务 —— 这里刻意
不发明行级安全，等 Phase 2 把 project_id/run_id 拆开、并把 owner 校验接上
（`is_owner_or_admin` 目前 0 处引用）再收紧。

`project_id` 这一列还承载"运行/记录 ID"的第二含义（docs/KNOWN_GAPS.md N42），
所以按项目过滤时可能同时列出以运行编号归档的结论。

**默认口径（评审 FIX-2）**：一次检测运行在库里是"1 条 `detection_run` 信封 +
N 条 `detection` 结论"。信封是历史响应的还原载体，不是审计结论，所以**默认
不返回**（`kind` 未点名时排除 `ENVELOPE_KINDS`），否则客户端把本接口当成
"全部结论"时每次检测都会被多算一条，合计也与一直按 kind 过滤的 bid_review 对不上。
要看信封请显式 `include_runs=true` 或 `kind=detection_run`；实际生效的口径同时
写在响应的 `meta` 里，不靠调用方猜。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.api.response import api_success
from app.core.permissions import Action, Resource, require_action
from app.infrastructure.audit_models import AuditFinding
from app.services.finding_service import (
    ENVELOPE_KINDS,
    finding_detail,
    list_findings,
    normalize_filter,
)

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
    kind: str | None = Query(
        None,
        description="结论类别，如 collusion / compliance / detection / detection_run；点名即只给这一类",
    ),
    include_runs: bool = Query(
        False,
        description="默认 false：不返回 detection_run 信封行（它是一次检测运行的响应载体，不是结论）。"
        "置 true 才把信封一起列出。显式指定 kind 时本参数不参与判断。",
    ),
    limit: int = Query(100, ge=1, le=500, description="最多返回多少条（新→旧）"),
    user: dict = Depends(require_action(Resource.DATA, Action.READ)),
    session: AsyncSession = Depends(get_db),
):
    """列出已落库的审计结论。

    默认**只给结论**：`kind` 未点名时排除 `ENVELOPE_KINDS`（目前是
    `detection_run`），所以一次检测的 N 条结论就是 N 条，不会被数成 N+1。
    想看那条形如"检测 {项目名}"的信封行（含 summary / risk_score 的原始响应），
    传 `include_runs=true`，或直接 `kind=detection_run`。生效口径在响应 `meta`
    里也写了一份（`envelopes_excluded` / `excluded_kinds` / `kind_filter`）。

    过滤值先 strip（评审 FIX-R2d）：写入侧 `_normalize_project_id()` 是 strip 后入库的，
    过去只有读取侧不 strip，带空格的 project_id 就永远查不到自己的行。纯空白的过滤
    条件按"没有这个过滤"处理 —— 它不该报错，也不该被当成"过滤出一个空结果"。
    `meta.kind_filter` 回显的是**生效**的那个值，不是客户端原样送回来的串。
    """
    clean_project_id = normalize_filter(project_id)
    clean_module = normalize_filter(module)
    clean_kind = normalize_filter(kind)
    rows = await list_findings(
        session,
        project_id=clean_project_id,
        module=clean_module,
        kind=clean_kind,
        limit=limit,
        include_envelopes=include_runs,
    )
    items = [_serialize(row) for row in rows]
    envelopes_excluded = clean_kind is None and not include_runs
    meta = {
        "envelopes_excluded": envelopes_excluded,
        "excluded_kinds": sorted(ENVELOPE_KINDS) if envelopes_excluded else [],
        "kind_filter": clean_kind,
        "include_runs": include_runs,
    }
    return api_success(data={"items": items, "total": len(items)}, meta=meta)
