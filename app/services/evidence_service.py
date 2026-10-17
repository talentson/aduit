"""Evidence service - 统一使用 core.utils.to_uuid_str 处理 ID。"""
from __future__ import annotations

import uuid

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
        basic_situation: str | None = None,
        regulation_basis: str | None = None,
        amount: float | None = None,
        severity: str | None = None,
        source_doc: str | None = None,
    ) -> Evidence:
        evidence = Evidence(
            id=str(uuid.uuid4()),
            project_id=to_uuid_str(project_id),
            issue=issue,
            basic_situation=basic_situation,
            regulation_basis=regulation_basis,
            amount=amount,
            severity=severity,
            source_doc=source_doc,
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
        *,
        issue: str | None = None,
        basic_situation: str | None = None,
        regulation_basis: str | None = None,
        amount: float | None = None,
        severity: str | None = None,
        source_doc: str | None = None,
        status: str | None = None,
        rejection_reason: str | None = None,
    ) -> Evidence:
        if issue is not None:
            evidence.issue = issue
        if basic_situation is not None:
            evidence.basic_situation = basic_situation
        if regulation_basis is not None:
            evidence.regulation_basis = regulation_basis
        if amount is not None:
            evidence.amount = amount
        if severity is not None:
            evidence.severity = severity
        if source_doc is not None:
            evidence.source_doc = source_doc
        if status is not None:
            evidence.status = status
        if rejection_reason is not None:
            evidence.rejection_reason = rejection_reason
        await session.flush()
        return evidence

    async def delete(
        self,
        session: AsyncSession,
        evidence_id,
    ) -> bool:
        evidence_uuid = to_uuid_str(evidence_id)
        existing = await self.repo.get_by_id(session, evidence_uuid)
        if not existing:
            return False
        await session.delete(existing)
        await session.flush()
        return True
