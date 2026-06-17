"""Audit service - 统一使用 core.utils.to_uuid_str 处理 ID。"""
from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import to_uuid_str
from app.infrastructure.models import Project
from app.infrastructure.repositories.repository import AuditRepository


class AuditService:
    """Service for audit project management."""

    def __init__(self, repo: AuditRepository | None = None):
        self._repo = repo or AuditRepository()

    async def create_project(
        self, session: AsyncSession, name: str, description: str, created_by
    ) -> Project:
        return await self._repo.create_project(
            session, name, description, to_uuid_str(created_by)
        )

    async def list_projects(
        self, session: AsyncSession, limit: int = 20, offset: int = 0
    ) -> tuple:
        return await self._repo.list_projects(session, limit, offset)

    async def get_project(self, session: AsyncSession, project_id) -> Project | None:
        return await self._repo.get_project(session, to_uuid_str(project_id))

    async def delete_project(self, session: AsyncSession, project_id) -> bool:
        return await self._repo.delete_project(session, to_uuid_str(project_id))
