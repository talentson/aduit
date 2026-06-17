import uuid

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field, field_validator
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
from app.core.errors import not_found
from app.core.utils import to_uuid_str
from app.services.audit_service import AuditService
from app.services.evidence_service import EvidenceService

router = APIRouter()


class CreateProjectRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200, description="项目名称")
    description: str = Field(default="", max_length=5000, description="项目描述")


class UpdateProjectRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200, description="项目名称")
    description: str = Field(default="", max_length=5000, description="项目描述")


class ProjectResponse(BaseModel):
    id: str
    name: str
    status: str = "draft"  # Round 9 防御: 项目刚创建时 status 可能为 None
    description: str = ""
    document_count: int = 0
    evidence_count: int = 0

    model_config = {"from_attributes": True}


# Round 9: 用于序列化 Project ORM 对象的辅助函数
def _project_to_dict(project) -> dict:
    return {
        "id": str(project.id),
        "name": project.name,
        "status": project.status or "draft",
        "description": project.description or "",
    }


class CreateEvidenceRequest(BaseModel):
    issue: str = Field(..., min_length=2, max_length=2000, description="问题描述")
    regulation_basis: str | None = Field(default=None, max_length=5000, description="法规依据")
    amount: float | None = Field(default=None, ge=0, description="涉及金额")

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, v):
        if v is not None and v < 0:
            raise ValueError("涉及金额不能为负数")
        return v


class UpdateEvidenceRequest(BaseModel):
    issue: str | None = Field(default=None, min_length=2, max_length=2000, description="问题描述")
    regulation_basis: str | None = Field(default=None, max_length=5000, description="法规依据")
    amount: float | None = Field(default=None, ge=0, description="涉及金额")
    status: str | None = None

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
    regulation_basis: str | None = None
    amount: float | None = None
    status: str
    created_at: str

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
    return api_success(data=_project_to_dict(project))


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
    return api_success(data=PaginatedResponse.of(
        items=[_project_to_dict(p) for p in projects],
        total=total,
        page=page,
        page_size=page_size,
    ).model_dump())


@router.get("/stats")
async def get_project_stats(
    request: Request,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    service: AuditService = Depends(get_audit_service),
):
    """获取审计项目统计数据"""
    projects, total = await service.list_projects(session, limit=1000, offset=0)
    active = sum(1 for p in projects if p.status == "in_progress")
    return api_success(data={
        "total_projects": total,
        "active_projects": active,
        "total_evidences": 0,
        "pending_reviews": 0,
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
    - **regulation_basis**: 法规依据（可选）
    - **amount**: 涉及金额（可选）
    """
    evidence = await service.create(
        session, project_id, body.issue, body.regulation_basis, body.amount
    )
    return api_success(data=EvidenceResponse(
        id=str(evidence.id),
        project_id=str(evidence.project_id),
        issue=evidence.issue,
        regulation_basis=evidence.regulation_basis,
        amount=evidence.amount,
        status=evidence.status,
        created_at=evidence.created_at.isoformat() if evidence.created_at else "",
    ).model_dump())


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
        items=[
            EvidenceResponse(
                id=str(e.id),
                project_id=str(e.project_id),
                issue=e.issue,
                regulation_basis=e.regulation_basis,
                amount=e.amount,
                status=e.status,
                created_at=e.created_at.isoformat() if e.created_at else "",
            )
            for e in items
        ],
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
        session, evidence, body.issue, body.regulation_basis, body.amount, body.status
    )
    return api_success(data=EvidenceResponse(
        id=str(updated.id),
        project_id=str(updated.project_id),
        issue=updated.issue,
        regulation_basis=updated.regulation_basis,
        amount=updated.amount,
        status=updated.status,
        created_at=updated.created_at.isoformat() if updated.created_at else "",
    ).model_dump())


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