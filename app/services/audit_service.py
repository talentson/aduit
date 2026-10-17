"""Audit service - 统一使用 core.utils.to_uuid_str 处理 ID。"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import to_uuid_str
from app.infrastructure.models import Project
from app.infrastructure.repositories.repository import AuditRepository


class AuditService:
    """Service for audit project management."""

    def __init__(self, repo: AuditRepository | None = None):
        self._repo = repo or AuditRepository()

    async def create_project(
        self,
        session: AsyncSession,
        name: str,
        description: str,
        created_by,
        *,
        audit_type: str | None = None,
        audit_object: str | None = None,
        audit_period: str | None = None,
        audit_scope: str | None = None,
        folder_plan: str | None = None,
    ) -> Project:
        return await self._repo.create_project(
            session,
            name,
            description,
            to_uuid_str(created_by),
            audit_type=audit_type,
            audit_object=audit_object,
            audit_period=audit_period,
            audit_scope=audit_scope,
            folder_plan=folder_plan,
        )

    async def list_projects(
        self, session: AsyncSession, limit: int = 20, offset: int = 0
    ) -> tuple:
        return await self._repo.list_projects(session, limit, offset)

    async def get_project(self, session: AsyncSession, project_id) -> Project | None:
        return await self._repo.get_project(session, to_uuid_str(project_id))

    async def delete_project(self, session: AsyncSession, project_id) -> bool:
        return await self._repo.delete_project(session, to_uuid_str(project_id))

    async def update_project(
        self,
        session: AsyncSession,
        project_id,
        name: str | None = None,
        description: str | None = None,
        status: str | None = None,
        *,
        audit_type: str | None = "__skip__",
        audit_object: str | None = "__skip__",
        audit_period: str | None = "__skip__",
        audit_scope: str | None = "__skip__",
        folder_plan: str | None = "__skip__",
    ) -> Project | None:
        """R152: 更新项目信息（含审计类型与规划元数据）。

        新增字段默认 "__skip__"（非 None），避免调用方未传时把已有值清空。
        显式传 None 表示清空对应字段。
        """
        return await self._repo.update_project(
            session,
            to_uuid_str(project_id),
            name=name,
            description=description,
            status=status,
            audit_type=audit_type,
            audit_object=audit_object,
            audit_period=audit_period,
            audit_scope=audit_scope,
            folder_plan=folder_plan,
        )
