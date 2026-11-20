import asyncio
import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_audit_service,
    get_current_user,
    get_db,
    get_db_transaction,
    get_evidence_service,
)
from app.api.response import api_success
from app.api.schemas import PaginatedResponse
from app.core.config import get_settings
from app.core.container import get_container
from app.core.errors import bad_request, not_found
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.permissions import Action, Resource, require_action
from app.core.utils import to_uuid_str
from app.services import project_setup as ps
from app.services.audit_service import AuditService
from app.services.data_collector import get_data_collector
from app.services.document_service import DocumentService
from app.services.evidence_service import EvidenceService
from app.services.path_guards import resolve_sync_source


def _default_audit_sync_source() -> Path:
    """审计项目同步默认源目录(按存在性探测)。"""
    root = Path(__file__).resolve().parents[2]
    for cand in (root / "audit_data", root / "data" / "audit_data", root / "资源收集"):
        if cand.exists():
            return cand
    return root / "audit_data"

router = APIRouter()
logger = get_logger("audit.api")


class CreateProjectRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200, description="项目名称")
    description: str = Field(default="", max_length=5000, description="项目描述")
    audit_type: str | None = Field(default=None, description="审计项目类型(留空则自动识别)")
    audit_object: str | None = Field(default=None, max_length=500, description="被审计单位/对象")
    audit_period: str | None = Field(default=None, max_length=100, description="审计期间")
    audit_scope: str | None = Field(default=None, max_length=2000, description="审计范围")
    auto_scaffold: bool = Field(default=True, description="是否自动规划标准资料/成果目录并生成脚手架")


class UpdateProjectRequest(BaseModel):
    """R152: 更新项目请求。"""
    name: str | None = Field(default=None, min_length=2, max_length=200, description="项目名称")
    description: str | None = Field(default=None, max_length=5000, description="项目描述")
    status: str | None = Field(default=None, description="项目状态")


class ProjectResponse(BaseModel):
    id: str
    name: str
    status: str = "draft"  # Round 9 防御: 项目刚创建时 status 可能为 None
    description: str = ""
    created_by: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    document_count: int = 0
    evidence_count: int = 0
    # 审计类型与规划元数据
    audit_type: str | None = None
    audit_object: str | None = None
    audit_period: str | None = None
    audit_scope: str | None = None
    folder_plan: dict | None = None

    model_config = {"from_attributes": True}


# Round 9: 用于序列化 Project ORM 对象的辅助函数
def _project_to_dict(project) -> dict:
    evidence_cnt = getattr(project, "evidence_count", 0) or 0
    folder_plan = getattr(project, "folder_plan", None)
    parsed_plan = None
    if folder_plan:
        try:
            parsed_plan = json.loads(folder_plan) if isinstance(folder_plan, str) else folder_plan
        except (json.JSONDecodeError, ValueError):
            parsed_plan = None
    return {
        "id": str(project.id),
        "name": project.name,
        "status": project.status or "draft",
        "description": project.description or "",
        "created_by": str(project.created_by) if project.created_by else None,
        "created_at": project.created_at.isoformat() if project.created_at else None,
        "updated_at": project.updated_at.isoformat() if project.updated_at else None,
        "document_count": getattr(project, "document_count", 0) or 0,
        "evidence_count": evidence_cnt,
        "issue_count": evidence_cnt,
        "audit_type": getattr(project, "audit_type", None),
        "audit_object": getattr(project, "audit_object", None),
        "audit_period": getattr(project, "audit_period", None),
        "audit_scope": getattr(project, "audit_scope", None),
        "folder_plan": parsed_plan,
    }


class CreateEvidenceRequest(BaseModel):
    issue: str = Field(..., min_length=2, max_length=2000, description="问题描述")
    basic_situation: str | None = Field(default=None, max_length=2000, description="基本情况")
    regulation_basis: str | None = Field(default=None, max_length=5000, description="法规依据")
    amount: float | None = Field(default=None, ge=0, description="涉及金额")
    severity: str | None = Field(default=None, max_length=20, description="严重程度: high/medium/low")
    source_doc: str | None = Field(default=None, max_length=500, description="来源文档")

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, v):
        if v is not None and v < 0:
            raise ValueError("涉及金额不能为负数")
        return v


class UpdateEvidenceRequest(BaseModel):
    issue: str | None = Field(default=None, min_length=2, max_length=2000, description="问题描述")
    basic_situation: str | None = Field(default=None, max_length=2000, description="基本情况")
    regulation_basis: str | None = Field(default=None, max_length=5000, description="法规依据")
    amount: float | None = Field(default=None, ge=0, description="涉及金额")
    severity: str | None = Field(default=None, max_length=20, description="严重程度")
    source_doc: str | None = Field(default=None, max_length=500, description="来源文档")
    status: str | None = None
    rejection_reason: str | None = Field(default=None, max_length=2000, description="驳回原因")

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, v):
        if v is not None and v < 0:
            raise ValueError("涉及金额不能为负数")
        return v


class EvidenceResponse(BaseModel):
    id: str
    project_id: str
    issue: str
    basic_situation: str | None = None
    regulation_basis: str | None = None
    amount: float | None = None
    severity: str | None = None
    source_doc: str | None = None
    status: str
    rejection_reason: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class MessageResponse(BaseModel):
    message: str


@router.post("/", summary="Create audit project", description="创建新的审计项目")
async def create_project(
    request: Request,
    body: CreateProjectRequest,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
    service: AuditService = Depends(get_audit_service),
):
    """创建新的审计项目

    - **name**: 项目名称（2-200字符）
    - **description**: 项目描述（可选）
    """
    project = await service.create_project(
        session, body.name, body.description, to_uuid_str(user["id"])
    )
    await session.flush()  # Round 9: 显式 flush 让 status 等默认值被填充

    # ── 新建项目:审计类型自动识别 + 标准资料/成果目录规划 + 脚手架 ──
    setup_result: dict = {}
    folder_plan_json: str | None = None
    resolved_type = body.audit_type
    try:
        from app.services import project_setup as ps

        setup = ps.init_project_setup(
            name=body.name,
            description=body.description,
            audit_object=body.audit_object or "",
            audit_period=body.audit_period or "",
            audit_scope=body.audit_scope or "",
            audit_type=body.audit_type,
            project_dir=None,  # 先建项目拿到 id 再脚手架
            scaffold=False,
        )
        resolved_type = setup["audit_type"]
        plan = setup["folder_plan"]
        folder_plan_json = json.dumps(plan, ensure_ascii=False)
        project.audit_type = resolved_type
        project.audit_object = body.audit_object
        project.audit_period = body.audit_period
        project.audit_scope = body.audit_scope
        project.folder_plan = folder_plan_json
        await session.flush()

        if body.auto_scaffold:
            settings = get_settings()
            project_dir = Path(settings.upload_dir) / f"project_{project.id}"
            project_dir.mkdir(parents=True, exist_ok=True)
            scaffold = ps.scaffold_project_folders(project_dir, plan)
            setup_result = {
                "classification": setup["classification"],
                "scaffold_dirs": len(scaffold.get("created_dirs", [])),
                "readme": scaffold.get("readme"),
            }
    except AppError:
        raise
    except Exception as e:
        # 类型识别/脚手架失败不应阻断项目创建,记录并降级
        logger.warning("新建项目类型识别/目录规划失败(降级): %s", e, exc_info=True)

    data = _project_to_dict(project)
    data["setup"] = setup_result
    return api_success(data=data)


# ──────────────────────────────────────────────────────────
# 新建项目辅助:类型预识别 / 目录结构 / 脚手架 / 资料整理
# ──────────────────────────────────────────────────────────

class ClassifyProjectRequest(BaseModel):
    """审计项目类型预识别请求（在真正创建前预览）。"""
    name: str = Field(default="", max_length=200, description="项目名称")
    description: str = Field(default="", max_length=5000, description="项目描述")
    audit_object: str = Field(default="", max_length=500, description="被审计单位/对象")
    audit_scope: str = Field(default="", max_length=2000, description="审计范围")
    extra_text: str = Field(default="", max_length=20000, description="补充资料摘要(如文件内容)")
    use_llm: bool = Field(default=False, description="是否尝试调用 LLM 增强识别(失败自动降级)")


@router.post("/classify", summary="审计项目类型预识别", description="根据填报信息预览审计项目类型与目录规划")
async def classify_project_type(
    body: ClassifyProjectRequest,
    user: dict = Depends(get_current_user),
):
    """在不创建项目的前提下,识别审计类型并预览标准资料/成果目录规划。"""
    result = ps.classify_audit_type(
        name=body.name,
        description=body.description,
        audit_object=body.audit_object,
        extra_text=(body.audit_scope + "\n" + body.extra_text),
        use_llm=body.use_llm,
    )
    plan = ps.build_folder_plan(result["type_key"])
    return api_success(data={"classification": result, "folder_plan": plan})


@router.get("/{project_id}/structure", summary="获取项目资料目录结构与现状")
async def get_project_structure(
    request: Request,
    project_id: uuid.UUID,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    service: AuditService = Depends(get_audit_service),
):
    """返回项目的标准目录规划,以及当前已上传资料的实际落盘情况。"""
    project = await service.get_project(session, project_id)
    if project is None:
        raise not_found("项目", str(project_id))

    plan = None
    if project.folder_plan:
        try:
            plan = json.loads(project.folder_plan)
        except (json.JSONDecodeError, ValueError):
            plan = None
    if plan is None:
        plan = ps.build_folder_plan(project.audit_type or "general")

    settings = get_settings()
    project_dir = Path(settings.upload_dir) / f"project_{project_id}"
    files: list[str] = []
    if project_dir.exists():
        for f in project_dir.rglob("*"):
            if (
                f.is_file()
                and not f.name.startswith(".")
                and not f.name.startswith("._")
                and "00_项目说明" not in f.parts
            ):
                files.append(str(f.relative_to(project_dir)))

    return api_success(data={
        "project_id": str(project_id),
        "audit_type": project.audit_type,
        "folder_plan": plan,
        "files": files,
    })


class ScaffoldRequest(BaseModel):
    """重新生成目录脚手架请求。"""
    audit_type: str | None = Field(default=None, description="指定类型(留空沿用项目已存类型)")
    force: bool = Field(default=False, description="是否强制重建(已存在的目录会跳过,内容不覆盖)")


@router.post("/{project_id}/scaffold", summary="(重新)生成标准资料/成果目录")
async def scaffold_project_structure(
    request: Request,
    project_id: uuid.UUID,
    body: ScaffoldRequest = Body(default_factory=ScaffoldRequest),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
    service: AuditService = Depends(get_audit_service),
):
    """根据审计类型(重新)生成项目的标准资料/成果目录脚手架,并持久化类型与规划。"""
    project = await service.get_project(session, project_id)
    if project is None:
        raise not_found("项目", str(project_id))

    type_key = body.audit_type or project.audit_type or "general"
    if type_key not in ps.AUDIT_TYPE_REGISTRY:
        type_key = "general"
    plan = ps.build_folder_plan(type_key)

    await service.update_project(
        session,
        project_id,
        audit_type=type_key,
        folder_plan=json.dumps(plan, ensure_ascii=False),
    )

    settings = get_settings()
    project_dir = Path(settings.upload_dir) / f"project_{project_id}"
    project_dir.mkdir(parents=True, exist_ok=True)
    scaffold = ps.scaffold_project_folders(project_dir, plan)

    return api_success(data={
        "project_id": str(project_id),
        "audit_type": type_key,
        "type_name": ps.AUDIT_TYPE_REGISTRY[type_key].name,
        "created_dirs": len(scaffold.get("created_dirs", [])),
        "readme": scaffold.get("readme"),
    })


class OrganizeRequest(BaseModel):
    """整理上传资料请求。"""
    dry_run: bool = Field(default=False, description="仅预览分类结果,不实际移动/重命名文件")


@router.post("/{project_id}/organize", summary="自动归类并规范命名上传资料")
async def organize_project_files(
    request: Request,
    project_id: uuid.UUID,
    body: OrganizeRequest = Body(default_factory=OrganizeRequest),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    service: AuditService = Depends(get_audit_service),
):
    """将项目专属目录下的已上传资料自动归类到对应文件夹,并执行规范命名。"""
    project = await service.get_project(session, project_id)
    if project is None:
        raise not_found("项目", str(project_id))

    plan = None
    if project.folder_plan:
        try:
            plan = json.loads(project.folder_plan)
        except (json.JSONDecodeError, ValueError):
            plan = None
    if plan is None:
        plan = ps.build_folder_plan(project.audit_type or "general")

    settings = get_settings()
    project_dir = Path(settings.upload_dir) / f"project_{project_id}"
    if not project_dir.exists():
        return api_success(data={"error": "项目目录不存在", "total": 0})

    result = ps.organize_uploaded_files(project_dir, plan, dry_run=body.dry_run)
    return api_success(data=result)


@router.get("/", summary="List audit projects", description="获取审计项目列表（分页）")
async def list_projects(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    service: AuditService = Depends(get_audit_service),
):
    """获取审计项目列表

    - **page**: 页码（从1开始）
    - **page_size**: 每页数量（1-100）
    """
    projects, total = await service.list_projects(session, limit=page_size, offset=(page - 1) * page_size)

    project_ids = [p.id for p in projects]
    ev_counts: dict[str, int] = {}
    if project_ids:
        from app.infrastructure.models import Evidence
        ev_result = await session.execute(
            select(Evidence.project_id, func.count(Evidence.id))
            .where(Evidence.project_id.in_(project_ids))
            .group_by(Evidence.project_id)
        )
        ev_counts = {str(pid): cnt for pid, cnt in ev_result.all()}

    items = []
    for p in projects:
        d = _project_to_dict(p)
        pid = str(p.id)
        d["evidence_count"] = ev_counts.get(pid, 0)
        d["document_count"] = 0
        d["issue_count"] = ev_counts.get(pid, 0)
        items.append(d)

    return api_success(data=PaginatedResponse.of(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    ).model_dump())


@router.get("/stats")
async def get_project_stats(
    request: Request,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """获取审计项目统计数据（直接聚合计数，避免整表载入内存）。"""
    from app.infrastructure.models import Evidence, Project

    async def _count(stmt):
        result = await session.execute(stmt)
        return result.scalar_one() or 0

    total_projects, active_projects, total_evidences, pending_reviews = await asyncio.gather(
        _count(select(func.count(Project.id))),
        _count(select(func.count(Project.id)).where(Project.status == "in_progress")),
        _count(select(func.count(Evidence.id))),
        _count(select(func.count(Evidence.id)).where(Evidence.status == "pending")),
    )
    return api_success(data={
        "total_projects": total_projects,
        "active_projects": active_projects,
        "total_evidences": total_evidences,
        "pending_reviews": pending_reviews,
    })


# ─── 项目同步端点(stub) ───
# 前端 projectSyncAPI 调用这些端点,后端暂未实现完整同步逻辑,
# 返回合理的默认响应避免 404。

@router.get("/{project_id}/sync-status", summary="获取项目同步状态")
async def get_project_sync_status(
    request: Request,
    project_id: uuid.UUID,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    service: AuditService = Depends(get_audit_service),
):
    """获取项目数据同步状态(真实统计采集引擎已导入数据)。"""
    project = await service.get_project(session, project_id)
    if project is None:
        from app.core.errors import not_found
        raise not_found("项目", str(project_id))
    dc = get_data_collector()
    tables = dc.list_tables()
    total_rows = sum(t.get("row_count", 0) for t in tables)
    status = "synced" if tables else "idle"
    return api_success(data={
        "project_id": str(project_id),
        "sync_status": status,
        "last_synced_at": None,
        "pending_changes": 0,
        "total_synced": total_rows,
        "tables_synced": len(tables),
        "errors": [],
    })


@router.post("/{project_id}/sync", summary="触发项目数据同步")
async def sync_project(
    request: Request,
    project_id: uuid.UUID,
    body: dict = Body(default_factory=dict),
    user: dict = Depends(require_action(Resource.SYSTEM, Action.EXECUTE)),
    session: AsyncSession = Depends(get_db),
    service: AuditService = Depends(get_audit_service),
):
    """触发项目数据同步(真实扫描源目录并导入到采集引擎分析库)。

    `source_dir` 必须通过 `resolve_sync_source` 白名单校验:
    仅允许落在 `app/services/path_guards.allowed_sync_roots()` 之内,
    任意路径(如 `C:\\`、`/etc`)一律 400 拒绝。同时本端点已升为
    `require_action(SYSTEM, EXECUTE)`(admin/superadmin),与
    `/dbconn/*`、`/backup/restore` 同档。
    """
    project = await service.get_project(session, project_id)
    if project is None:
        from app.core.errors import not_found
        raise not_found("项目", str(project_id))
    source = body.get("source_dir") or str(_default_audit_sync_source())
    sp = resolve_sync_source(source)
    dc = get_data_collector()
    exts = {".xlsx", ".xls", ".csv", ".tsv", ".json", ".xml",
            ".db", ".sqlite", ".sqlite3", ".db3", ".sql", ".mdb", ".accdb"}
    imported_rows = 0
    imported_tables = 0
    errors: list[dict] = []
    files = 0
    for fp in sp.rglob("*"):
        if fp.is_file() and fp.suffix.lower() in exts:
            files += 1
            try:
                r = dc.import_file(fp)
                imported_rows += r.get("total_rows", 0)
                imported_tables += len(r.get("tables", []))
                if r.get("status") == "failed":
                    errors.append({"file": str(fp), "error": r.get("error", "导入失败")})
            except Exception as e:
                errors.append({"file": str(fp), "error": str(e)})
    now = datetime.utcnow().isoformat() + "Z"
    logger.info("项目同步完成: project_id=%s 导入 %d 表/%d 行, 文件=%d", project_id, imported_tables, imported_rows, files)
    return api_success(data={
        "project_id": str(project_id),
        "sync_status": "completed" if not errors else "completed_with_errors",
        "synced_at": now,
        "synced_items": imported_rows,
        "imported_tables": imported_tables,
        "file_count": files,
        "source_dir": source,
        "errors": errors,
        "note": "已真实同步审计数据到分析库" if not errors else "同步完成但部分文件失败",
    })


@router.get("/{project_id}/sync-logs", summary="获取项目同步日志")
async def get_project_sync_logs(
    request: Request,
    project_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    service: AuditService = Depends(get_audit_service),
):
    """获取项目同步日志(真实返回采集引擎已导入的数据集列表)。"""
    project = await service.get_project(session, project_id)
    if project is None:
        from app.core.errors import not_found
        raise not_found("项目", str(project_id))
    dc = get_data_collector()
    tables = dc.list_tables()
    total = len(tables)
    start = (page - 1) * page_size
    items = tables[start:start + page_size]
    return api_success(data={
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    })


@router.get("/{project_id}", summary="Get project by ID", description="根据ID获取审计项目详情")
async def get_project(
    request: Request,
    project_id: uuid.UUID,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    service: AuditService = Depends(get_audit_service),
):
    """根据ID获取审计项目详情"""
    project = await service.get_project(session, project_id)
    # R58 修复: 项目不存在时抛 not_found AppError(返回 404),
    # 而不是直接 _project_to_dict(None) 触发 AttributeError 500
    if project is None:
        from app.core.errors import not_found
        raise not_found("项目", str(project_id))
    return api_success(data=_project_to_dict(project))


@router.put("/{project_id}", summary="Update project", description="更新审计项目")
async def update_project(
    request: Request,
    project_id: uuid.UUID,
    body: UpdateProjectRequest,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
    service: AuditService = Depends(get_audit_service),
):
    """R152: 更新指定的审计项目

    - **name**: 项目名称（可选）
    - **description**: 项目描述（可选）
    - **status**: 项目状态（可选）
    """
    project = await service.update_project(
        session,
        project_id,
        name=body.name,
        description=body.description,
        status=body.status,
    )
    if project is None:
        from app.core.errors import not_found
        raise not_found("项目", str(project_id))
    return api_success(data=_project_to_dict(project))


@router.delete("/{project_id}", summary="Delete project", description="删除审计项目")
async def delete_project(
    request: Request,
    project_id: uuid.UUID,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
    service: AuditService = Depends(get_audit_service),
):
    """删除指定的审计项目"""
    await service.delete_project(session, project_id)
    return api_success(data=MessageResponse(message="删除成功").model_dump())


@router.post("/{project_id}/evidences", summary="Create evidence", description="为项目创建审计证据")
async def create_evidence(
    request: Request,
    project_id: uuid.UUID,
    body: CreateEvidenceRequest,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
    service: EvidenceService = Depends(get_evidence_service),
):
    """为指定项目创建新的审计证据

    - **issue**: 问题描述
    - **basic_situation**: 基本情况（可选）
    - **regulation_basis**: 法规依据（可选）
    - **amount**: 涉及金额（可选）
    - **severity**: 严重程度（可选）
    - **source_doc**: 来源文档（可选）
    """
    evidence = await service.create(
        session, project_id, body.issue, body.basic_situation, body.regulation_basis,
        body.amount, body.severity, body.source_doc
    )
    return api_success(data=EvidenceResponse.model_validate(evidence).model_dump())


@router.get("/{project_id}/evidences", summary="List project evidences", description="获取项目证据列表")
async def list_evidences(
    request: Request,
    project_id: uuid.UUID,
    user: dict = Depends(get_current_user),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(get_db),
    service: EvidenceService = Depends(get_evidence_service),
):
    """获取指定项目的证据列表（分页）"""
    items, total = await service.list_by_project(session, project_id, limit=page_size, offset=(page - 1) * page_size)
    return api_success(data=PaginatedResponse.of(
        items=[EvidenceResponse.model_validate(e).model_dump() for e in items],
        total=total,
        page=page,
        page_size=page_size,
    ).model_dump())


@router.put("/evidences/{evidence_id}", summary="Update evidence", description="更新审计证据")
async def update_evidence(
    request: Request,
    evidence_id: uuid.UUID,
    body: UpdateEvidenceRequest,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
    service: EvidenceService = Depends(get_evidence_service),
):
    """更新指定的审计证据

    只更新提供的字段，未提供的字段保持不变。
    """
    evidence = await service.get_by_id(session, evidence_id)
    if not evidence:
        raise not_found("证据", evidence_id)
    updated = await service.update(
        session, evidence,
        issue=body.issue,
        basic_situation=body.basic_situation,
        regulation_basis=body.regulation_basis,
        amount=body.amount,
        severity=body.severity,
        source_doc=body.source_doc,
        status=body.status,
        rejection_reason=body.rejection_reason,
    )
    return api_success(data=EvidenceResponse.model_validate(updated).model_dump())


@router.delete("/evidences/{evidence_id}", summary="Delete evidence", description="删除审计证据")
async def delete_evidence(
    request: Request,
    evidence_id: uuid.UUID,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
    service: EvidenceService = Depends(get_evidence_service),
):
    """删除指定的审计证据"""
    deleted = await service.delete(session, evidence_id)
    if not deleted:
        raise not_found("证据", evidence_id)
    return api_success(data=MessageResponse(message="删除成功").model_dump())


# ─── 证据 AI 辅助端点 ───

class LegalProvisionsRequest(BaseModel):
    """生成法规依据请求 — 可选传入额外上下文。"""
    context: str = Field(default="", max_length=5000, description="额外上下文(可选)")


@router.post("/evidences/{evidence_id}/legal-provisions", summary="AI 生成法规依据")
async def generate_legal_provisions(
    request: Request,
    evidence_id: uuid.UUID,
    body: LegalProvisionsRequest = Body(default_factory=LegalProvisionsRequest),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    service: EvidenceService = Depends(get_evidence_service),
):
    """根据证据内容,使用 AI 生成适用的法规依据。

    调用 LLM 分析证据中的问题,返回相关法规条文。
    """
    evidence = await service.get_by_id(session, evidence_id)
    if not evidence:
        raise not_found("证据", evidence_id)

    issue_text = evidence.issue or ""
    reg_basis = evidence.regulation_basis or ""
    amount = evidence.amount

    # 尝试调用 AI 服务生成法规依据
    try:
        from app.core.container import get_container
        container = get_container()
        ai_svc = container.ai_service()
        prompt = (
            f"你是一位资深审计师。请根据以下审计证据,生成适用的法规依据。\n\n"
            f"问题描述:{issue_text}\n"
            f"现有法规依据:{reg_basis or '(无)'}\n"
            f"涉及金额:{amount if amount is not None else '(未指定)'}\n"
        )
        if body.context:
            prompt += f"额外上下文:{body.context}\n"
        prompt += "\n请列出 2-5 条相关法规条文,包括法规名称和具体条款。"

        result = await ai_svc.chat(
            [{"role": "user", "content": prompt}],
            temperature=0.2,
        )
        return api_success(data={
            "legal_provisions": result,
            "evidence_id": str(evidence_id),
            "source": "ai",
        })
    except AppError:
        raise
    except Exception as e:
        # AI 不可用时降级返回现有法规依据
        from app.core.logging import get_logger
        _logger = get_logger("audit.evidence_ai")
        _logger.warning("AI 生成法规依据失败,降级返回: %s", e)
        return api_success(data={
            "legal_provisions": reg_basis or "(暂无法规依据,请人工补充)",
            "evidence_id": str(evidence_id),
            "source": "fallback",
            "error": str(e),
        })


class AIAssistRequest(BaseModel):
    """AI 辅助请求。"""
    prompt: str = Field(..., min_length=1, max_length=5000, description="用户提问")


@router.post("/evidences/{evidence_id}/ai-assist", summary="AI 辅助分析证据")
async def evidence_ai_assist(
    request: Request,
    evidence_id: uuid.UUID,
    body: AIAssistRequest = Body(...),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    service: EvidenceService = Depends(get_evidence_service),
):
    """针对特定证据的 AI 辅助分析。

    用户可传入自定义 prompt,AI 会结合证据内容进行回答。
    """
    evidence = await service.get_by_id(session, evidence_id)
    if not evidence:
        raise not_found("证据", evidence_id)

    try:
        from app.core.container import get_container
        container = get_container()
        ai_svc = container.ai_service()
        context = (
            f"证据信息:\n"
            f"  问题描述:{evidence.issue}\n"
            f"  法规依据:{evidence.regulation_basis or '(无)'}\n"
            f"  涉及金额:{evidence.amount if evidence.amount is not None else '(未指定)'}\n"
            f"  状态:{evidence.status}\n"
        )
        messages = [
            {"role": "system", "content": f"你是一位资深审计师,正在协助分析以下审计证据。\n\n{context}"},
            {"role": "user", "content": body.prompt},
        ]
        result = await ai_svc.chat(messages, temperature=0.3)
        return api_success(data={
            "answer": result,
            "evidence_id": str(evidence_id),
        })
    except AppError:
        raise
    except Exception as e:
        from app.core.logging import get_logger
        _logger = get_logger("audit.evidence_ai")
        _logger.warning("AI 辅助分析失败: %s", e)
        raise HTTPException(503, f"AI 服务暂不可用: {e}")


# ──────────────────────────────────────────────────────────
# AI 自动生成取证单
# ──────────────────────────────────────────────────────────

class AIGenerateEvidenceRequest(BaseModel):
    """AI 自动生成取证单请求。"""
    # 修复走查缺陷 W8：`"   "` 此前能通过 `min_length=1`,随后 `to_uuid_str`
    # 抛 ValueError → 500。`strip_whitespace` 在长度校验之前生效,空白串直接 422。
    project_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] = Field(..., description="项目 ID")


@router.post("/evidence/ai-generate", summary="AI自动生成取证单")
async def ai_generate_evidence(
    request: Request,
    body: AIGenerateEvidenceRequest = Body(...),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """基于项目资料和技能库AI自动生成取证单。

    流程:
      1. 获取项目ID，查询该项目下所有已上传文档
      2. 提取文档文本内容
      3. 调用LLM分析内容，区分"基本情况"和"发现问题"
      4. 自动填充取证单字段
      5. 创建取证单草稿（draft状态）
    """
    from pathlib import Path

    from app.core.config import get_settings
    from app.core.container import get_container
    from app.services.document_service import DocumentService

    project_uuid = to_uuid_str(body.project_id)

    # 1. 验证项目存在
    from sqlalchemy import select as sa_select

    from app.infrastructure.models import Project
    proj_result = await session.execute(
        sa_select(Project).where(Project.id == project_uuid)
    )
    project = proj_result.scalar_one_or_none()
    if not project:
        raise not_found("项目", body.project_id)

    # 2. 从文件系统获取项目相关文档并提取文本（优先查找项目专属目录）
    settings = get_settings()
    upload_dir = Path(settings.upload_dir)
    doc_service = DocumentService()
    text_parts: list[str] = []

    doc_extensions = {
        ".txt", ".md", ".pdf", ".doc", ".docx", ".xls", ".xlsx",
        ".ppt", ".pptx", ".csv", ".json", ".xml", ".html", ".htm", ".rtf",
        ".wps", ".et", ".dps", ".ods", ".odt", ".odp",
    }

    project_dirs_to_scan = []
    project_dir = upload_dir / f"project_{body.project_id}"
    if project_dir.exists():
        project_dirs_to_scan.append(project_dir)
    if upload_dir.exists():
        project_dirs_to_scan.append(upload_dir)

    seen_files = set()
    for scan_dir in project_dirs_to_scan:
        for f in scan_dir.rglob("*"):
            # 目录遍历与逐文件解析都不许独占事件循环：每条目先让出一拍，
            # 长目录扫描才能被心跳/健康检查打断。解析走
            # `DocumentService.extract_text`（内部已是 run_blocking 专用解析池）。
            await asyncio.sleep(0)
            if not f.is_file() or f.name.startswith("."):
                continue
            if str(f.resolve()) in seen_files:
                continue
            suffix = f.suffix.lower()
            if suffix not in doc_extensions:
                continue
            try:
                text = await doc_service.extract_text(str(f))
                if text and text.strip():
                    rel_path = f.name
                    try:
                        rel_path = str(f.relative_to(scan_dir))
                    except ValueError:
                        pass
                    text_parts.append(f"[文档: {rel_path}]\n{text}")
                    seen_files.add(str(f.resolve()))
            except AppError as pe:
                # 逐文件容错：一份坏文件不得否决整批扫描（Phase 2 可用性目标）。
                # 解析失败（Task 1 起为显式 503 AppError）在这里显式记账并跳过；
                # 本端点是聚合文本、没有逐条目响应结构，可见性落在 warning 日志。
                logger.warning("跳过无法解析的文件 %s: %s", f.name, pe)
            except Exception as e:
                logger.debug("提取文档文本失败 %s: %s", f.name, e)

    if not text_parts and project.description:
        text_parts.append(f"[项目描述]\n{project.description}")

    # 合并文本（限制长度避免超出 LLM 上下文）
    combined_text = "\n\n".join(text_parts)
    max_text_len = 30000
    if len(combined_text) > max_text_len:
        combined_text = combined_text[:max_text_len] + "\n\n...(内容过长已截断)"

    # 3. 构造增强的 LLM 提示词
    prompt = (
        "你是一名资深审计专家，擅长从各类审计资料中精准识别被审计单位基本情况和审计发现问题。\n\n"
        "## 任务要求\n"
        "请仔细分析提供的项目资料，完成以下工作：\n"
        "1. 提取**基本情况**：被审计单位概况、业务范围、财务状况、人员编制、内控制度等背景信息\n"
        "2. 识别**审计问题**：从资料中发现违规、违纪、不合理、内控缺陷、资金使用不当等问题\n"
        "3. 对每个问题，尽可能匹配相关**法规依据**（如《审计法》《预算法》《会计法》《财政违法行为处罚处分条例》等）\n"
        "4. 估算涉及金额（如有明确数据）\n"
        "5. 评估问题严重程度\n\n"
        "## 输出格式要求\n"
        "严格按照以下JSON格式输出，不要输出任何其他解释说明文字：\n"
        "```json\n"
        "{\n"
        '  "basic_situation": "完整描述被审计单位基本情况，包括单位性质、主要职责、财务收支概况、审计范围等",\n'
        '  "issues": [\n'
        "    {\n"
        '      "issue": "具体问题描述，要事实清楚、定性准确，包含时间、主体、行为、后果等要素",\n'
        '      "evidence_source": "问题来源于哪份文档（注明文档名）",\n'
        '      "regulation_basis": "对应的法规条款依据，如引用具体法规名称和条款内容",\n'
        '      "amount": 涉及金额（数字，单位为人民币元，无明确金额则为null）,\n'
        '      "severity": "high（重大违规/严重违纪）/medium（一般违规/管理不规范）/low（轻微问题/待改进）"\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "```\n\n"
        "## 重要说明\n"
        "- 如果资料中没有发现明确问题，issues数组返回空数组\n"
        "- 基本情况描述要客观、全面、条理清晰\n"
        "- 每个问题要独立成项，不要把多个问题混在一起\n"
        "- 法规依据要尽量准确，如无法确定具体条款可写相关法规名称\n"
        "- 只输出JSON，不要输出其他文字\n\n"
        f"## 项目资料\n{combined_text}"
    )

    # 4. 调用 LLM
    container = get_container()
    ai_svc = container.ai_service()
    try:
        llm_result = await ai_svc.chat(
            [{"role": "user", "content": prompt}],
            temperature=0.2,
        )
    except AppError:
        raise
    except Exception as e:
        logger.error("AI 生成取证单 LLM 调用失败: %s", e, exc_info=True)
        return api_success(data={
            "generated": False,
            "message": f"AI 服务调用失败: {e}",
            "project_id": body.project_id,
            "evidences": [],
        })

    # 5. 解析 LLM 返回的 JSON
    import json
    parsed = None
    try:
        # 尝试提取 JSON 部分（LLM 可能在 JSON 前后附加说明文字）
        json_match = re.search(r"\{[\s\S]*\}", llm_result)
        if json_match:
            parsed = json.loads(json_match.group())
        else:
            parsed = json.loads(llm_result)
    except (json.JSONDecodeError, ValueError) as e:
        logger.warning("AI 生成取证单: LLM 返回非 JSON 格式: %s", e)
        # LLM 返回非 JSON，将整体作为一个问题描述创建取证单
        parsed = {
            "basic_situation": llm_result[:500],
            "issues": [{
                "issue": llm_result[:1000],
                "regulation_basis": None,
                "amount": None,
                "severity": "medium",
            }],
        }

    # 6. 创建取证单草稿
    service = EvidenceService()
    basic_situation = parsed.get("basic_situation", "")
    issues = parsed.get("issues", [])

    created_evidences: list[dict] = []

    if not issues:
        evidence = await service.create(
            session,
            project_id=project_uuid,
            issue=basic_situation or "AI 分析未发现明确问题，请人工复核项目资料",
            basic_situation=basic_situation,
            regulation_basis=None,
            amount=None,
        )
        if evidence.status != "draft":
            evidence.status = "draft"
            await session.flush()
        created_evidences.append(EvidenceResponse.model_validate(evidence).model_dump())
    else:
        for idx, item in enumerate(issues):
            issue_text = item.get("issue", "")
            if not issue_text:
                continue
            full_issue = issue_text
            bs = basic_situation if idx == 0 else None

            evidence = await service.create(
                session,
                project_id=project_uuid,
                issue=full_issue,
                basic_situation=bs,
                regulation_basis=item.get("regulation_basis"),
                amount=item.get("amount"),
                severity=item.get("severity", "medium"),
                source_doc=item.get("source_doc") or item.get("evidence_source"),
            )
            if evidence.status != "draft":
                evidence.status = "draft"
                await session.flush()
            created_evidences.append(EvidenceResponse.model_validate(evidence).model_dump())

    return api_success(data={
        "generated": True,
        "message": f"AI 成功生成 {len(created_evidences)} 份取证单草稿",
        "project_id": body.project_id,
        "basic_situation": basic_situation,
        "evidences": created_evidences,
    })


# ──────────────────────────────────────────────────────────
# 取证单状态流转
# ──────────────────────────────────────────────────────────

class RejectEvidenceRequest(BaseModel):
    """驳回取证单请求。"""
    reason: str = Field(default="", max_length=2000, description="驳回原因")


@router.post("/evidence/{evidence_id}/review", summary="提交取证单复核")
async def submit_evidence_review(
    request: Request,
    evidence_id: uuid.UUID,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """将取证单状态从 draft 改为 pending（待复核）。

    类型收口(走查缺陷 W10):`evidence_id: uuid.UUID` 与同文件
    `update_evidence`/`delete_evidence` 对齐,非法串由 FastAPI 直接 422,
    不再落到 service 里由 `to_uuid_str` 抛 ValueError → 500。
    """
    service = EvidenceService()
    evidence = await service.get_by_id(session, evidence_id)
    if not evidence:
        raise not_found("取证单", evidence_id)
    if evidence.status != "draft":
        raise bad_request(f"取证单当前状态为 {evidence.status}，仅 draft 状态可提交复核")
    await service.update(session, evidence, status="pending")
    return api_success(data=EvidenceResponse.model_validate(evidence).model_dump())


@router.post("/evidence/{evidence_id}/confirm", summary="复核通过取证单")
async def confirm_evidence(
    request: Request,
    evidence_id: uuid.UUID,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """将取证单状态从 pending 改为 confirmed（已确认），并自动生成工作底稿草稿。"""
    service = EvidenceService()
    evidence = await service.get_by_id(session, evidence_id)
    if not evidence:
        raise not_found("取证单", evidence_id)
    if evidence.status != "pending":
        raise bad_request(f"取证单当前状态为 {evidence.status}，仅 pending 状态可复核通过")
    await service.update(session, evidence, status="confirmed")

    # 自动生成工作底稿草稿
    workpaper_id = None
    workpaper_error: str | None = None
    try:
        from app.services.workpaper_service import _render_markdown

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
            "status": "confirmed",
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

        # 创建工作底稿记录
        from app.infrastructure.models import WorkPaper
        wp = WorkPaper(
            id=str(uuid.uuid4()),
            project_id=evidence.project_id,
            title=title,
            objective=objective,
            procedures=json.dumps(procedures, ensure_ascii=False),
            findings=json.dumps(findings, ensure_ascii=False),
            conclusion=conclusion,
            content=content,
            format="markdown",
            byte_size=len(content.encode("utf-8")),
            status="draft",
            prepared_by=user.get("id"),
        )
        session.add(wp)
        await session.flush()

        # 创建工作底稿-取证单关联
        from app.infrastructure.models import WorkPaperEvidenceLink
        link = WorkPaperEvidenceLink(
            id=str(uuid.uuid4()),
            work_paper_id=wp.id,
            evidence_id=evidence.id,
        )
        session.add(link)

        workpaper_id = wp.id
        logger.info("取证单 %s 确认后自动生成工作底稿 %s", evidence_id, wp.id)
    except AppError:
        raise
    except Exception as e:
        # 修复走查缺陷 W9：此前 `except: logger.warning` 后静默 200,
        # `workpaper_id=None` 让用户以为底稿已生成。取证单确认不因底稿
        # 生成失败而回滚(取证结论本身有效),但必须显式把失败原因交给调用方。
        logger.error("自动生成工作底稿失败(取证单 %s 已确认): %s", evidence_id, e, exc_info=True)
        workpaper_error = f"底稿自动生成失败: {e}"

    result = EvidenceResponse.model_validate(evidence).model_dump()
    result["workpaper_id"] = workpaper_id
    if workpaper_error:
        result["workpaper_error"] = workpaper_error
    return api_success(data=result)


@router.post("/evidence/{evidence_id}/reject", summary="驳回取证单")
async def reject_evidence(
    request: Request,
    evidence_id: uuid.UUID,
    body: RejectEvidenceRequest = Body(default_factory=RejectEvidenceRequest),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """将取证单状态从 pending 改为 draft（驳回修改），可附带驳回原因。"""
    service = EvidenceService()
    evidence = await service.get_by_id(session, evidence_id)
    if not evidence:
        raise not_found("取证单", evidence_id)
    if evidence.status != "pending":
        raise bad_request(f"取证单当前状态为 {evidence.status}，仅 pending 状态可驳回")
    await service.update(
        session, evidence,
        status="draft",
        rejection_reason=body.reason if body.reason else None,
    )
    return api_success(data=EvidenceResponse.model_validate(evidence).model_dump())

# ──────────────────────────────────────────────────────────
# 审计实施方案生成（双模式）
# ──────────────────────────────────────────────────────────

class GeneratePlanRequest(BaseModel):
    # 修复走查缺陷 W8：空白 project_id 此前会落到 to_uuid_str 抛 ValueError → 500。
    project_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
    mode: str = Field(default='template', pattern='^(template|documents)$')
    # 修复走查缺陷 W11：template_key 无枚举校验会静默回退到 general 模板,
    # 响应仍回显原值,用户误以为拿到专属模板。收紧为闭集。
    template_key: str = Field(default='fiscal', pattern='^(fiscal|economy|investment|enterprise|general)$')
    extra_requirements: str = Field(default='', max_length=2000)


PLAN_TEMPLATES = {
    'fiscal': {
        'name': '财政审计实施方案',
        'description': '适用于财政预算执行、决算审计项目',
        'sections': ['一、审计目标','二、审计范围','三、审计内容和重点','（一）预算编制与批复情况审计','（二）预算收入征管审计','（三）预算支出执行审计','（四）转移支付资金审计','（五）政府债务审计','（六）财政管理改革情况审计','四、审计工作组织安排','五、审计工作要求']
    },
    'economy': {
        'name': '经济责任审计实施方案',
        'description': '适用于领导干部经济责任审计',
        'sections': ['一、审计目标','二、审计范围','三、审计内容和重点','（一）贯彻执行党和国家经济方针政策、决策部署情况','（二）经济社会发展规划和政策措施制定执行效果情况','（三）重大经济事项决策执行效果情况','（四）财政财务管理和经济风险防范情况','（五）党风廉政建设责任和廉洁从政规定落实情况','（六）以往审计发现问题整改情况','四、审计评价原则','五、审计工作组织安排','六、审计工作要求']
    },
    'investment': {
        'name': '固定资产投资审计实施方案',
        'description': '适用于基建、工程项目投资审计',
        'sections': ['一、审计目标','二、审计范围','三、审计内容和重点','（一）建设程序履行情况审计','（二）征地拆迁情况审计','（三）招投标和合同管理情况审计','（四）工程管理情况审计','（五）工程造价审计','（六）财务管理和会计核算情况审计','（七）投资绩效情况审计','四、审计工作组织安排','五、审计工作要求']
    },
    'enterprise': {
        'name': '企业审计实施方案',
        'description': '适用于国有企业财务收支审计',
        'sections': ['一、审计目标','二、审计范围','三、审计内容和重点','（一）财务收支真实合法效益情况审计','（二）贯彻落实国家重大政策措施情况审计','（三）公司治理和内部控制情况审计','（四）三重一大决策制度执行情况审计','（五）国有资产保值增值情况审计','四、审计工作组织安排','五、审计工作要求']
    },
    'general': {
        'name': '通用审计实施方案',
        'description': '适用于各类通用审计项目',
        'sections': ['一、审计目标','二、审计范围','三、审计内容和重点','（一）政策执行情况审计','（二）财务收支审计','（三）内部控制审计','（四）业务管理审计','四、审计工作组织安排','五、审计工作要求']
    }
}


def _generate_fallback_plan(project_name: str, template_info: dict, body) -> str:
    """LLM超时时生成模板化的审计实施方案。"""
    sections = template_info.get('sections', [])
    now = datetime.now()
    parts = []
    for sec in sections:
        if sec.startswith('一、审计目标'):
            parts.append(f'{sec}\n　　通过对{project_name}的审计，揭示存在的问题，促进规范管理，提高资金使用效益，保障经济活动合法合规。')
        elif sec.startswith('二、审计范围'):
            extra = body.extra_requirements or ''
            parts.append(f'{sec}\n　　{project_name}涉及的相关经济活动及财务收支情况。{extra}')
        elif sec.startswith('三、审计内容和重点'):
            parts.append(f'{sec}\n　　围绕项目主要经济活动，重点关注以下方面：')
        elif sec.startswith('（'):
            parts.append(f'{sec}\n　　检查相关制度执行情况、资金使用合规性、业务流程规范性，发现问题及时取证。')
        elif sec.startswith('四、审计工作组织安排'):
            parts.append(f'{sec}\n　　审计组分工明确，责任到人，严格按照审计准则和实施方案开展工作。预计审计工作日为{now.strftime("%Y年%m月")}起至现场审计结束。')
        elif sec.startswith('五、审计工作要求'):
            parts.append(f'{sec}\n　　严格遵守审计"四严禁"工作要求和"八不准"工作纪律，依法审计、文明审计，确保审计质量。')
        else:
            parts.append(sec)
    return '\n\n'.join(parts)


@router.post('/plan/generate', summary='AI生成审计实施方案（支持双模式）')
async def generate_implementation_plan(
    request: Request,
    body: GeneratePlanRequest = Body(...),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    project_uuid = to_uuid_str(body.project_id)
    from sqlalchemy import select as sa_select

    from app.infrastructure.models import Project
    proj_result = await session.execute(sa_select(Project).where(Project.id == project_uuid))
    project = proj_result.scalar_one_or_none()
    if not project:
        raise not_found('项目', body.project_id)

    settings = get_settings()
    upload_dir = Path(settings.upload_dir)
    doc_service = DocumentService()
    container = get_container()
    ai_svc = container.ai_service()
    template_info = PLAN_TEMPLATES.get(body.template_key, PLAN_TEMPLATES['general'])

    project_materials_text = ''
    if body.mode == 'documents':
        text_parts = []
        project_dir = upload_dir / f'project_{body.project_id}'
        search_dirs = [project_dir, upload_dir]
        doc_extensions = {'.txt', '.md', '.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.csv', '.json', '.xml', '.wps', '.et', '.rtf'}
        seen = set()
        for sd in search_dirs:
            if not sd.exists():
                continue
            for f in sd.rglob('*'):
                # 同 ai-generate：逐条目让出循环，解析本身走 run_blocking 专用池
                await asyncio.sleep(0)
                if not f.is_file() or f.name.startswith('.'):
                    continue
                if str(f.resolve()) in seen:
                    continue
                if f.suffix.lower() not in doc_extensions:
                    continue
                try:
                    text = await doc_service.extract_text(str(f))
                    if text and text.strip():
                        text_parts.append(f'[资料: {f.name}]\n{text[:10000]}')
                        seen.add(str(f.resolve()))
                except AppError as pe:
                    # 逐文件容错：一份坏文件不得否决整批扫描（Phase 2 可用性目标）。
                    # 聚合式端点无逐条目结构，失败原因显式进 warning 日志，不静默。
                    logger.warning('跳过无法解析的文件 %s: %s', f.name, pe)
                except Exception as e:
                    logger.debug('提取文档文本失败 %s: %s', f.name, e)
                if len('\n\n'.join(text_parts)) > 50000:
                    break
        project_materials_text = '\n\n'.join(text_parts)[:50000]

    if body.mode == 'template':
        prompt = f'''你是一名资深审计专家，请生成一份规范完整专业的审计实施方案。
项目名称：{project.name}
项目描述：{project.description or '无'}
方案类型：{template_info['name']}
适用场景：{template_info['description']}
额外要求：{body.extra_requirements or '无'}

请按照以下结构编写：
{chr(10).join(template_info['sections'])}

要求：审计目标明确，范围清晰，审计重点具体可操作，人员分工合理，用语正式专业。直接输出正文，不要解释。'''
    else:
        prompt = f'''你是一名资深审计专家，请根据项目资料分析生成一份量身定制的审计实施方案。
项目名称：{project.name}
项目描述：{project.description or '无'}
额外要求：{body.extra_requirements or '无'}
参考结构：
{chr(10).join(template_info['sections'])}

## 项目资料：
{project_materials_text or '（无项目资料，请基于项目名称描述生成）'}

要求：紧扣资料分析审计重点，有针对性不泛泛而谈，直接输出正文，不要解释。'''

    try:
        llm_result = await asyncio.wait_for(
            ai_svc.chat([{'role': 'user', 'content': prompt}], temperature=0.3),
            timeout=45.0
        )
        plan_content = llm_result.strip()
        if plan_content.startswith('`'):
            lines = plan_content.split('\n')
            plan_content = '\n'.join(lines[1:-1] if lines[-1].strip() == '`' else lines[1:])
    except TimeoutError:
        logger.warning('生成实施方案 LLM 超时(45s),使用模板降级')
        plan_content = _generate_fallback_plan(project.name, template_info, body)
    except AppError:
        raise
    except Exception as e:
        logger.error('生成实施方案 LLM 失败: %s', e, exc_info=True)
        return api_success(data={'generated': False, 'message': f'AI服务调用失败: {e}', 'project_id': body.project_id})

    try:
        upload_dir.mkdir(parents=True, exist_ok=True)
        file_id = str(uuid.uuid4())
        filename = f'audit_implementation_plan_{datetime.now().strftime("%Y%m%d%H%M%S")}.docx'
        file_path = upload_dir / f'{file_id}_{filename}'
        try:
            from app.services.document_generator import generate_docx
            generate_docx('audit_implementation_plan', {'project_name': project.name, 'content': plan_content, 'plan_type': template_info['name']}, file_path)
        except AppError:
            raise
        except Exception:
            file_path.write_text(plan_content, encoding='utf-8')
    except AppError:
        raise
    except Exception as e:
        logger.debug('保存实施方案文档失败: %s', e)

    return api_success(data={
        'generated': True,
        'message': '审计实施方案生成成功',
        'project_id': body.project_id,
        'mode': body.mode,
        'template_key': body.template_key,
        'template_name': template_info['name'],
        'content': plan_content,
        'sections': template_info['sections'],
    })
