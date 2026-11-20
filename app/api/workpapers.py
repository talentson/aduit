"""R36-R45: 审计工作底稿 API。

工作底稿生命周期:
  draft → in_review → approved/rejected → archived
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, get_db_transaction
from app.api.response import api_success
from app.core.errors import bad_request, conflict, not_found
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.permissions import Action, Resource, require_action
from app.core.utils import to_uuid_str
from app.services.workpaper_service import WorkPaperService

logger = get_logger("audit.workpaper_api")

router = APIRouter()


# ──────────────────────────────────────────────────────────
# Pydantic schemas
# ──────────────────────────────────────────────────────────

class CreateWorkPaperRequest(BaseModel):
    """R36: 创建工作底稿请求"""

    project_id: str = Field(..., min_length=1, description="项目 ID")
    title: str = Field(..., min_length=2, max_length=200, description="底稿标题")
    objective: str = Field(default="", max_length=5000, description="审计目标")
    procedures: list[str] = Field(default_factory=list, description="审计程序列表")
    findings: list[dict] = Field(default_factory=list, description="识别问题列表")
    conclusion: str = Field(default="", max_length=10000, description="审计结论")


class WorkPaperResponse(BaseModel):
    """R36: 工作底稿响应"""

    id: str
    project_id: str
    title: str
    objective: str
    procedures: list[str]
    findings: list[dict]
    conclusion: str
    status: str
    prepared_by: str | None = None
    reviewed_by: str | None = None
    review_note: str = ""
    format: str = "markdown"
    content: str = ""
    byte_size: int = 0
    version: int = 1
    created_at: str | None = None
    updated_at: str | None = None

    model_config = {"from_attributes": True}


class ReviewRequest(BaseModel):
    """R40: 审核请求"""

    note: str = Field(default="", max_length=2000, description="审核意见")


class LinkEvidenceRequest(BaseModel):
    """R42: 关联证据"""

    evidence_id: str = Field(..., min_length=1, description="证据 ID")


# ──────────────────────────────────────────────────────────
# ORM/dict → response
# ──────────────────────────────────────────────────────────

def _to_response(wp: Any) -> WorkPaperResponse:
    """统一 ORM/dict → WorkPaperResponse。"""
    import json as _json

    if isinstance(wp, dict):
        procedures = wp.get("procedures", [])
        findings = wp.get("findings", [])
        if isinstance(procedures, str):
            try:
                procedures = _json.loads(procedures)
            except AppError:
                raise
            except Exception:
                procedures = []
        if isinstance(findings, str):
            try:
                findings = _json.loads(findings)
            except AppError:
                raise
            except Exception:
                findings = []
        return WorkPaperResponse(
            id=str(wp.get("id", "")),
            project_id=str(wp.get("project_id", "")),
            title=wp.get("title", ""),
            objective=wp.get("objective", ""),
            procedures=procedures,
            findings=findings,
            conclusion=wp.get("conclusion", ""),
            status=wp.get("status", "draft"),
            prepared_by=wp.get("prepared_by"),
            reviewed_by=wp.get("reviewed_by"),
            review_note=wp.get("review_note", ""),
            format=wp.get("format", "markdown"),
            content=wp.get("content", ""),
            byte_size=int(wp.get("byte_size", 0)),
            version=int(wp.get("version", 1)),
            created_at=wp.get("created_at"),
            updated_at=wp.get("updated_at"),
        )

    procedures = []
    if getattr(wp, "procedures", None):
        try:
            procedures = _json.loads(wp.procedures)
        except AppError:
            raise
        except Exception:
            procedures = []
    findings = []
    if getattr(wp, "findings", None):
        try:
            findings = _json.loads(wp.findings)
        except AppError:
            raise
        except Exception:
            findings = []
    return WorkPaperResponse(
        id=str(wp.id),
        project_id=str(wp.project_id),
        title=wp.title,
        objective=wp.objective,
        procedures=procedures,
        findings=findings,
        conclusion=wp.conclusion or "",
        status=wp.status,
        prepared_by=wp.prepared_by,
        reviewed_by=wp.reviewed_by,
        review_note=wp.review_note or "",
        format=wp.format or "markdown",
        content=wp.content or "",
        byte_size=int(wp.byte_size or 0),
        version=int(wp.version or 1),
        created_at=wp.created_at.isoformat() if wp.created_at else None,
        updated_at=wp.updated_at.isoformat() if wp.updated_at else None,
    )


# ──────────────────────────────────────────────────────────
# R36: CRUD
# ──────────────────────────────────────────────────────────

@router.post("/", summary="R36 创建工作底稿")
async def create_workpaper(
    request: Request,
    body: CreateWorkPaperRequest,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """创建工作底稿 — 立即渲染 Markdown 内容。"""
    try:
        svc = WorkPaperService()
        wp = await svc.create_workpaper(
            session,
            project_id=to_uuid_str(body.project_id),
            title=body.title,
            objective=body.objective,
            procedures=body.procedures,
            findings=body.findings,
            conclusion=body.conclusion,
            prepared_by=to_uuid_str(user["id"]) if user.get("id") else None,
        )
        return api_success(data=_to_response(wp).model_dump())
    except AppError:
        raise
    except Exception as e:
        logger.error("R36 创建工作底稿失败: %s", e, exc_info=True)
        raise


@router.get("/{work_paper_id}", summary="R36 获取工作底稿")
async def get_workpaper(
    request: Request,
    work_paper_id: str,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """根据 ID 获取工作底稿详情。"""
    svc = WorkPaperService()
    wp = await svc.get_workpaper(session, work_paper_id)
    if not wp:
        raise not_found("工作底稿", work_paper_id)
    return api_success(data=_to_response(wp).model_dump())


@router.get("/", summary="R36 列出项目工作底稿")
async def list_workpapers(
    request: Request,
    project_id: str = Query(..., description="项目 ID"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = Query(None, description="按状态过滤"),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """获取项目的工作底稿列表(分页)。"""
    svc = WorkPaperService()
    items, total = await svc.list_workpapers(
        session,
        project_id=to_uuid_str(project_id),
        limit=page_size,
        offset=(page - 1) * page_size,
        status=status,
    )
    return api_success(data={
        "items": [_to_response(wp).model_dump() for wp in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    })


@router.delete("/{work_paper_id}", summary="R36 删除工作底稿")
async def delete_workpaper(
    request: Request,
    work_paper_id: str,
    user: dict = Depends(require_action(Resource.WORKPAPER, Action.DELETE)),
    session: AsyncSession = Depends(get_db_transaction),
):
    """删除工作底稿(级联删除关联证据链接)。

    状态机收口(走查缺陷 #10):`approved`/`archived` 是审计证据终态,
    硬删会让证据链断且无痕(N43 同族),改为 409 拒绝;要"撤回"应走
    `reject` 留痕或先 `archive`。同时权限升为 `require_action(WORKPAPER, DELETE)`
    = `{auditor, admin, superadmin}`(此前任意登录用户可删)。
    """
    svc = WorkPaperService()
    wp = await svc.get_workpaper(session, work_paper_id)
    if not wp:
        raise not_found("工作底稿", work_paper_id)
    if getattr(wp, "status", None) in ("approved", "archived"):
        raise conflict(
            f"工作底稿处于终态 {wp.status!r}, 不能删除; 如需撤回请走 reject 留痕或先归档",
            details={"work_paper_id": work_paper_id, "status": wp.status},
        )
    ok = await svc.delete_workpaper(session, work_paper_id)
    if not ok:
        raise not_found("工作底稿", work_paper_id)
    return api_success(data={"deleted": True, "id": work_paper_id})


# ──────────────────────────────────────────────────────────
# R36+: 更新工作底稿内容(PUT)
# ──────────────────────────────────────────────────────────

class UpdateWorkPaperRequest(BaseModel):
    """更新工作底稿请求 — 所有字段可选,仅更新提供的字段。"""
    title: str | None = Field(default=None, min_length=2, max_length=200, description="底稿标题")
    objective: str | None = Field(default=None, max_length=5000, description="审计目标")
    procedures: list[str] | None = Field(default=None, description="审计程序列表")
    findings: list[dict] | None = Field(default=None, description="识别问题列表")
    conclusion: str | None = Field(default=None, max_length=10000, description="审计结论")
    content: str | None = Field(default=None, max_length=100000, description="Markdown 内容(直接编辑时使用)")


@router.put("/{work_paper_id}", summary="更新工作底稿")
async def update_workpaper(
    request: Request,
    work_paper_id: str,
    body: UpdateWorkPaperRequest,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """更新工作底稿字段(标题/目标/程序/问题/结论/内容)。

    所有字段可选,仅更新提供的字段。如果提供了 content 字段则直接使用,
    否则根据结构化字段自动重新渲染 Markdown 内容。

    状态机收口(走查缺陷 #10):`approved`/`archived` 是审计证据终态,
    改写会污染已批准内容,改为 409 拒绝;`in_review` 仍允许补内容
    (审核中可能要补充程序/问题)。要改已批准的底稿应先 `reject` 退回。
    """
    svc = WorkPaperService()
    wp = await svc.get_workpaper(session, work_paper_id)
    if not wp:
        raise not_found("工作底稿", work_paper_id)
    if getattr(wp, "status", None) in ("approved", "archived"):
        raise conflict(
            f"工作底稿处于终态 {wp.status!r}, 不能改写; 如需修订请先 reject 退回草稿",
            details={"work_paper_id": work_paper_id, "status": wp.status},
        )

    # 仅更新提供的字段
    if body.title is not None:
        wp.title = body.title
    if body.objective is not None:
        wp.objective = body.objective
    if body.procedures is not None:
        # procedures 存储为 JSON
        import json

        wp.procedures = json.dumps(body.procedures, ensure_ascii=False)
    if body.findings is not None:
        import json
        wp.findings = json.dumps(body.findings, ensure_ascii=False)
    if body.conclusion is not None:
        wp.conclusion = body.conclusion

    # 如果提供了 content,直接使用(支持直接编辑 Markdown)
    if body.content is not None:
        wp.content = body.content
    else:
        # 否则根据结构化字段重新渲染 Markdown 内容
        import json
        try:
            procedures_list = json.loads(wp.procedures) if wp.procedures else []
        except AppError:
            raise
        except Exception:
            procedures_list = []
        try:
            findings_list = json.loads(wp.findings) if wp.findings else []
        except AppError:
            raise
        except Exception:
            findings_list = []

        from app.services.workpaper_service import _render_markdown
        wp.content = _render_markdown(
            wp.title, wp.objective, procedures_list, findings_list, wp.conclusion, wp.prepared_by,
        )

    wp.byte_size = len(wp.content.encode("utf-8"))
    wp.version += 1
    await session.flush()

    return api_success(data=_to_response(wp).model_dump())


# ──────────────────────────────────────────────────────────
# R36+: 从取证单生成工作底稿
# ──────────────────────────────────────────────────────────

class GenerateFromForensicsRequest(BaseModel):
    """从取证单生成工作底稿请求。"""
    forensics_id: str = Field(..., min_length=1, description="取证单 ID")
    template: str = Field(default="standard", description="模板名称")


@router.post("/generate-from-forensics", summary="从取证单生成工作底稿")
async def generate_from_forensics(
    request: Request,
    body: GenerateFromForensicsRequest = Body(...),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """根据取证单内容自动生成工作底稿草稿。

    流程:
      1. 查询取证单(Evidence)
      2. 提取问题描述、法规依据、金额等
      3. 调用 _render_markdown 生成工作底稿内容
      4. 返回生成的 Markdown 内容(不自动入库,由前端确认后调用 create)
    """
    from sqlalchemy import select

    from app.infrastructure.models import Evidence
    from app.services.workpaper_service import _render_markdown

    # 查询取证单
    result = await session.execute(
        select(Evidence).where(Evidence.id == body.forensics_id)
    )
    evidence = result.scalar_one_or_none()
    if not evidence:
        raise not_found("取证单", body.forensics_id)

    # 构造工作底稿字段
    title = f"审计工作底稿 - {evidence.issue[:50]}" if evidence.issue else "审计工作底稿"
    objective = f"针对以下审计证据进行审计:{evidence.issue or ''}"
    procedures = [
        "1. 获取并审阅相关审计证据",
        "2. 核实证据所反映的问题",
        "3. 对照相关法规依据",
        "4. 形成审计结论",
    ]
    findings = [{
        "issue": evidence.issue or "",
        "regulation_basis": evidence.regulation_basis or "",
        "amount": evidence.amount,
        "status": evidence.status or "pending",
        "severity": "medium",
    }]
    conclusion = (
        f"根据审计证据,发现以下问题:{evidence.issue or '(无问题描述)'}。"
        f"{'涉及金额 ' + str(evidence.amount) + ' 元。' if evidence.amount is not None else ''}"
        f"{'法规依据:' + evidence.regulation_basis + '。' if evidence.regulation_basis else ''}"
        "建议被审计单位对上述问题进行整改。"
    )

    content = _render_markdown(
        title, objective, procedures, findings, conclusion, user.get("id"),
    )

    return api_success(data={
        "title": title,
        "objective": objective,
        "procedures": procedures,
        "findings": findings,
        "conclusion": conclusion,
        "content": content,
        "byte_size": len(content.encode("utf-8")),
        "source_evidence_id": str(evidence.id),
        "project_id": str(evidence.project_id),
        "template": body.template,
    })


# ──────────────────────────────────────────────────────────
# R40: 审核工作流
# ──────────────────────────────────────────────────────────

@router.post("/{work_paper_id}/submit", summary="R40 提交审核")
async def submit_for_review(
    request: Request,
    work_paper_id: str,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """提交审核 (draft → in_review)。"""
    svc = WorkPaperService()
    wp = await svc.submit_for_review(session, work_paper_id)
    if not wp:
        raise not_found("工作底稿", work_paper_id)
    return api_success(data=_to_response(wp).model_dump())


@router.post("/{work_paper_id}/approve", summary="R40 审核通过")
async def approve_workpaper(
    request: Request,
    work_paper_id: str,
    body: ReviewRequest = ReviewRequest(),
    user: dict = Depends(require_action(Resource.WORKPAPER, Action.APPROVE)),
    session: AsyncSession = Depends(get_db_transaction),
):
    """审核通过 (in_review → approved)。

    权限走矩阵 `(WORKPAPER, APPROVE) = {reviewer, admin, superadmin}`,
    非 admin/reviewer 拿到 403(此前是 400 `bad_request`,语义错误)。
    """
    svc = WorkPaperService()
    wp = await svc.approve(
        session, work_paper_id,
        reviewed_by=to_uuid_str(user["id"]),
        review_note=body.note,
    )
    if not wp:
        raise not_found("工作底稿", work_paper_id)
    return api_success(data=_to_response(wp).model_dump())


@router.post("/{work_paper_id}/reject", summary="R40 审核驳回")
async def reject_workpaper(
    request: Request,
    work_paper_id: str,
    body: ReviewRequest,
    user: dict = Depends(require_action(Resource.WORKPAPER, Action.APPROVE)),
    session: AsyncSession = Depends(get_db_transaction),
):
    """审核驳回 (in_review → rejected)。权限同 approve。"""
    if not body.note:
        raise bad_request("驳回必须填写审核意见")
    svc = WorkPaperService()
    wp = await svc.reject(
        session, work_paper_id,
        reviewed_by=to_uuid_str(user["id"]),
        review_note=body.note,
    )
    if not wp:
        raise not_found("工作底稿", work_paper_id)
    return api_success(data=_to_response(wp).model_dump())


@router.post("/{work_paper_id}/archive", summary="R40 归档")
async def archive_workpaper(
    request: Request,
    work_paper_id: str,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """归档 (approved → archived)。"""
    svc = WorkPaperService()
    wp = await svc.archive(session, work_paper_id)
    if not wp:
        raise not_found("工作底稿", work_paper_id)
    return api_success(data=_to_response(wp).model_dump())


# ──────────────────────────────────────────────────────────
# R42: 证据关联
# ──────────────────────────────────────────────────────────

@router.post("/{work_paper_id}/evidences", summary="R42 关联证据")
async def link_evidence(
    request: Request,
    work_paper_id: str,
    body: LinkEvidenceRequest,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """为工作底稿关联证据。"""
    svc = WorkPaperService()
    link_id = await svc.link_evidence(
        session, work_paper_id, to_uuid_str(body.evidence_id),
    )
    if not link_id:
        raise not_found("工作底稿或证据")
    # 重新渲染以包含证据
    await svc.re_render(session, work_paper_id)
    return api_success(data={"link_id": str(link_id), "work_paper_id": work_paper_id})


@router.get("/{work_paper_id}/evidences", summary="R42 列出关联证据")
async def list_evidence_links(
    request: Request,
    work_paper_id: str,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """列出工作底稿关联的所有证据。"""
    from sqlalchemy import select

    from app.infrastructure.models import Evidence
    svc = WorkPaperService()
    eids = await svc.list_evidence_ids(session, work_paper_id)
    if not eids:
        return api_success(data={"items": [], "total": 0})
    rows = (await session.execute(
        select(Evidence).where(Evidence.id.in_(eids))
    )).scalars().all()
    items = [
        {
            "id": str(e.id),
            "issue": e.issue,
            "amount": e.amount,
            "status": e.status,
            "created_at": e.created_at.isoformat() if e.created_at else None,
        }
        for e in rows
    ]
    return api_success(data={"items": items, "total": len(items)})


# ──────────────────────────────────────────────────────────
# R43: 重新渲染
# ──────────────────────────────────────────────────────────

@router.post("/{work_paper_id}/re-render", summary="R43 重新渲染 Markdown")
async def re_render_workpaper(
    request: Request,
    work_paper_id: str,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """根据当前数据重新渲染 Markdown 内容(在 evidence 关联后调用)。"""
    svc = WorkPaperService()
    wp = await svc.re_render(session, work_paper_id)
    if not wp:
        raise not_found("工作底稿", work_paper_id)
    return api_success(data=_to_response(wp).model_dump())
