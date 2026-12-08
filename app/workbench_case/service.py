"""项目绑定、显式 ACL 与首次进入用例。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.models import CaseBinding, Project
from app.workbench_case.paths import (
    APPROVED_DRILL_PROJECT_CODE,
    ResolvedProjectDirectory,
    resolve_binding_directory,
)

APPROVED_DRILL_PROJECT_NAME = f"{APPROVED_DRILL_PROJECT_CODE} 工作台隔离演练项目"
APPROVED_DRILL_DESCRIPTION = "工作台隔离流程演练项目；不填充真实单位、期间或业务范围，不写回真实案卷。"
ADMIN_ROLES = frozenset({"admin", "superadmin"})


@dataclass(frozen=True)
class BindingAccess:
    binding: CaseBinding
    project: Project


def is_admin(user: dict[str, Any]) -> bool:
    return user.get("role") in ADMIN_ROLES


def can_access_binding(user: dict[str, Any], binding: CaseBinding) -> bool:
    return is_admin(user) or str(binding.created_by) == str(user["id"])


async def get_binding_access(
    session: AsyncSession,
    *,
    project_id: str,
    user: dict[str, Any],
) -> BindingAccess:
    """无绑定/项目均 404；有绑定但非创建者且非管理员一律 403。"""
    project = await session.get(Project, str(project_id))
    binding = await session.scalar(
        select(CaseBinding).where(CaseBinding.project_id == str(project_id))
    )
    if project is None or binding is None:
        raise HTTPException(status_code=404, detail="该项目尚未绑定工作台案卷")
    if not can_access_binding(user, binding):
        raise HTTPException(status_code=403, detail="无权访问该案卷；仅绑定创建者或管理员可访问")
    return BindingAccess(binding=binding, project=project)


def ensure_binding_directory(settings: Any, binding: CaseBinding):
    return resolve_binding_directory(settings, binding.root_key, binding.relative_dir)


async def find_binding_by_code(
    session: AsyncSession, *, root_key: str, project_code: str
) -> CaseBinding | None:
    return await session.scalar(
        select(CaseBinding).where(
            CaseBinding.root_key == root_key,
            CaseBinding.project_code == project_code,
        )
    )


def binding_data(binding: CaseBinding, project: Project, *, created: bool | None = None) -> dict[str, Any]:
    data = {
        "project_id": binding.project_id,
        "project_name": project.name,
        "project_code": binding.project_code,
        "root_key": binding.root_key,
        "relative_dir": binding.relative_dir,
        "created_by": binding.created_by,
        "version": binding.version,
        "status": project.status,
        "description": project.description,
        "created_at": binding.created_at.isoformat() if binding.created_at else None,
        "updated_at": binding.updated_at.isoformat() if binding.updated_at else None,
    }
    if created is not None:
        data["created"] = created
    return data


def new_project_for_drill(actor: str) -> Project:
    return Project(
        name=APPROVED_DRILL_PROJECT_NAME,
        description=APPROVED_DRILL_DESCRIPTION,
        status="draft",
        created_by=str(actor),
        audit_type=None,
        audit_object=None,
        audit_period=None,
        audit_scope="仅用于工作台隔离流程演练；不填充附录 A 的具体单位、期间或业务范围。",
    )


def new_binding(project: Project, resolved: ResolvedProjectDirectory, actor: str) -> CaseBinding:
    return CaseBinding(
        project_id=project.id,
        created_by=str(actor),
        root_key=resolved.root_key,
        project_code=resolved.project_code,
        relative_dir=resolved.relative_dir,
        version=1,
    )
