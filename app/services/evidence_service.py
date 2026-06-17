"""Evidence service - 统一使用 core.utils.to_uuid_str 处理 ID。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import to_uuid_str
from app.infrastructure.models import Evidence
from app.infrastructure.repositories.repository import EvidenceRepository


class EvidenceService:
    def __init__(self, repo: EvidenceRepository | None = None):
        self.repo = repo or EvidenceRepository()

    async def create(
        self,
        session: AsyncSession,
        project_id,
        issue: str,
        regulation_basis: str | None,
        amount: float | None,
    ) -> Evidence:
        evidence = Evidence(
            id=str(__import__("uuid").uuid4()),
            project_id=to_uuid_str(project_id),
            issue=issue,
            regulation_basis=regulation_basis,
            amount=amount,
            status="draft",
        )
        session.add(evidence)
        await session.flush()
        return evidence

    async def get_by_id(
        self,
        session: AsyncSession,
        evidence_id,
    ) -> Evidence | None:
        return await self.repo.get_by_id(session, to_uuid_str(evidence_id))

    async def list_by_project(
        self,
        session: AsyncSession,
        project_id,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Evidence], int]:
        return await self.repo.list_by_project(
            session, to_uuid_str(project_id), limit=limit, offset=offset
        )

    async def update(
        self,
        session: AsyncSession,
        evidence: Evidence,
        issue: str | None,
        regulation_basis: str | None,
        amount: float | None,
        status: str | None,
    ) -> Evidence:
        # evidence 已经在 session 中,直接修改属性即可。
        # 不要调用 session.merge() - 那会导致 detached 状态重新附加,
        # 在已附加对象上调用 merge() 会产生主键冲突或数据丢失。
        if issue is not None:
            evidence.issue = issue
        if regulation_basis is not None:
            evidence.regulation_basis = regulation_basis
        if amount is not None:
            evidence.amount = amount
        if status is not None:
            evidence.status = status
        await session.flush()
        return evidence

    async def delete(
        self,
        session: AsyncSession,
        evidence_id,
    ) -> bool:
        evidence_uuid = to_uuid_str(evidence_id)
        # 先查找确认存在
        existing = await self.repo.get_by_id(session, evidence_uuid)
        if not existing:
            return False
        await session.delete(existing)
        await session.flush()
        return True
