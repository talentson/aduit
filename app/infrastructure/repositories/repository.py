"""Consolidated repositories.

R12 增强:
  - KnowledgeRepository 新增 search_keyword / cursor_paginate / list_all
  - 所有 DB 访问统一在 repository 层,service 不再直接写 SQL
"""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.models import Evidence, KnowledgeItem, Project


class AuditRepository:
    """Repository for audit project operations."""

    async def create_project(self, session: AsyncSession, name: str, description: str, created_by: str) -> Project:
        project = Project(id=str(uuid.uuid4()), name=name, description=description, created_by=str(created_by))
        session.add(project)
        return project

    async def list_projects(self, session: AsyncSession, limit: int = 20, offset: int = 0) -> tuple[list[Project], int]:
        total_q = select(func.count(Project.id))
        total = (await session.execute(total_q)).scalar_one()
        result = await session.execute(select(Project).order_by(Project.created_at.desc()).limit(limit).offset(offset))
        return list(result.scalars().all()), total

    async def get_project(self, session: AsyncSession, project_id: str) -> Project | None:
        result = await session.execute(select(Project).where(Project.id == str(project_id)))
        return result.scalar_one_or_none()

    async def delete_project(self, session: AsyncSession, project_id: str) -> bool:
        result = await session.execute(select(Project).where(Project.id == str(project_id)))
        project = result.scalar_one_or_none()
        if not project:
            return False
        await session.delete(project)
        return True


class EvidenceRepository:
    """Repository for evidence operations."""

    async def get_by_id(self, session: AsyncSession, evidence_id: uuid.UUID) -> Evidence | None:
        result = await session.execute(select(Evidence).where(Evidence.id == str(evidence_id)))
        return result.scalar_one_or_none()

    async def list_by_project(self, session: AsyncSession, project_id: uuid.UUID, limit: int = 20, offset: int = 0) -> tuple[list[Evidence], int]:
        count_q = select(func.count(Evidence.id)).where(Evidence.project_id == str(project_id))
        total = (await session.execute(count_q)).scalar_one()
        result = await session.execute(
            select(Evidence).where(Evidence.project_id == str(project_id))
            .order_by(Evidence.created_at.desc()).limit(limit).offset(offset)
        )
        return list(result.scalars().all()), total


class KnowledgeRepository:
    """Repository for knowledge base operations."""

    async def create(self, session: AsyncSession, title: str, content: str, category: str = "general", vector_id: str | None = None) -> KnowledgeItem:
        item = KnowledgeItem(
            id=str(uuid.uuid4()),
            title=title,
            content=content,
            category=category,
            vector_id=vector_id,
        )
        session.add(item)
        return item

    async def get_by_id(self, session: AsyncSession, item_id: uuid.UUID) -> KnowledgeItem | None:
        result = await session.execute(select(KnowledgeItem).where(KnowledgeItem.id == str(item_id)))
        return result.scalar_one_or_none()

    async def list_by_category(self, session: AsyncSession, category: str | None = None, limit: int = 20, offset: int = 0) -> tuple[list[KnowledgeItem], int]:
        query = select(KnowledgeItem)
        count_query = select(func.count(KnowledgeItem.id))
        if category:
            query = query.where(KnowledgeItem.category == category)
            count_query = count_query.where(KnowledgeItem.category == category)
        total = (await session.execute(count_query)).scalar_one()
        result = await session.execute(query.order_by(KnowledgeItem.created_at.desc()).limit(limit).offset(offset))
        return list(result.scalars().all()), total

    async def update(self, session: AsyncSession, item: KnowledgeItem, title: str | None = None, content: str | None = None, category: str | None = None) -> KnowledgeItem:
        if title is not None:
            item.title = title
        if content is not None:
            item.content = content
            item.version += 1
        if category is not None:
            item.category = category
        return item

    async def delete(self, session: AsyncSession, item_id: uuid.UUID) -> bool:
        result = await session.execute(select(KnowledgeItem).where(KnowledgeItem.id == str(item_id)))
        item = result.scalar_one_or_none()
        if not item:
            return False
        await session.delete(item)
        return True

    # ─── R43: 批量操作 (单次往返,避免 N+1) ───
    async def bulk_create(
        self, session: AsyncSession, items: list[dict]
    ) -> list[KnowledgeItem]:
        """批量创建知识库条目 — 单次 INSERT,大幅提升性能。"""
        objs = [
            KnowledgeItem(
                id=str(uuid.uuid4()),
                title=it.get("title", ""),
                content=it.get("content", ""),
                category=it.get("category", "general"),
                vector_id=it.get("vector_id"),
            )
            for it in items
        ]
        session.add_all(objs)
        return objs

    async def bulk_delete(self, session: AsyncSession, item_ids: list[str]) -> int:
        """批量删除知识库条目 — 返回实际删除数。"""
        from sqlalchemy import delete as sql_delete
        result = await session.execute(
            sql_delete(KnowledgeItem).where(KnowledgeItem.id.in_(item_ids))
        )
        return int(result.rowcount or 0)

    async def get_by_ids(self, session: AsyncSession, item_ids: list[str]) -> list[KnowledgeItem]:
        """批量获取 — 单次查询。"""
        if not item_ids:
            return []
        result = await session.execute(
            select(KnowledgeItem).where(KnowledgeItem.id.in_(item_ids))
        )
        return list(result.scalars().all())

    async def get_category_counts(self, session: AsyncSession) -> dict[str, int]:
        result = await session.execute(
            select(KnowledgeItem.category, func.count(KnowledgeItem.id)).group_by(KnowledgeItem.category)
        )
        return {row[0]: row[1] for row in result.all()}

    async def count(self, session: AsyncSession, category: str | None = None) -> int:
        """总数(可按 category 过滤)。"""
        q = select(func.count(KnowledgeItem.id))
        if category:
            q = q.where(KnowledgeItem.category == category)
        return (await session.execute(q)).scalar_one()

    async def search_keyword(
        self,
        session: AsyncSession,
        tokens: list[str],
        category: str | None = None,
        top_k: int = 10,
        max_tokens: int = 10,
    ) -> list[KnowledgeItem]:
        """基于关键词 tokens 的 LIKE OR 搜索(title/content 任一包含)。"""
        if not tokens:
            return []
        q = select(KnowledgeItem)
        if category:
            q = q.where(KnowledgeItem.category == category)
        conditions = []
        for tok in tokens[:max_tokens]:
            like = f"%{tok}%"
            conditions.append(KnowledgeItem.title.ilike(like))
            conditions.append(KnowledgeItem.content.ilike(like))
        if conditions:
            q = q.where(or_(*conditions))
        q = q.order_by(KnowledgeItem.updated_at.desc()).limit(top_k)
        result = await session.execute(q)
        return list(result.scalars().all())

    async def cursor_paginate(
        self,
        session: AsyncSession,
        limit: int = 20,
        cursor: str | None = None,
        category: str | None = None,
    ) -> tuple[list[KnowledgeItem], int]:
        """基于 id > cursor 的 cursor 分页,返回 (items, total)。"""
        count_q = select(func.count(KnowledgeItem.id))
        if category:
            count_q = count_q.where(KnowledgeItem.category == category)
        total = (await session.execute(count_q)).scalar_one()

        q = select(KnowledgeItem)
        if category:
            q = q.where(KnowledgeItem.category == category)
        if cursor:
            q = q.where(KnowledgeItem.id > cursor)
        q = q.order_by(KnowledgeItem.id).limit(limit + 1)
        items = list((await session.execute(q)).scalars().all())
        return items, total

    async def list_all(
        self,
        session: AsyncSession,
        category: str | None = None,
        order_desc: bool = True,
    ) -> list[KnowledgeItem]:
        """导出/批量使用,无分页。"""
        q = select(KnowledgeItem)
        if category:
            q = q.where(KnowledgeItem.category == category)
        q = q.order_by(KnowledgeItem.created_at.desc() if order_desc else KnowledgeItem.created_at.asc())
        return list((await session.execute(q)).scalars().all())


class ReportRepository:
    """Repository for report operations."""

    async def list_by_project(self, session: AsyncSession, project_id: uuid.UUID) -> list:
        return []

    async def get_by_id(self, session: AsyncSession, report_id: uuid.UUID):
        return None

    async def update(self, session: AsyncSession, report):
        pass


# ──────────────────────────────────────────────────────────
# R36-R45: WorkPaper repository
# ──────────────────────────────────────────────────────────

class WorkPaperRepository:
    """Repository for audit work paper operations."""

    async def create(
        self,
        session: AsyncSession,
        project_id: str,
        title: str,
        objective: str,
        procedures: list[str],
        findings: list[dict],
        conclusion: str,
        prepared_by: str | None = None,
        content: str = "",
        format: str = "markdown",
    ) -> KnowledgeItem:  # 实际返回 WorkPaper,这里仅作类型提示参考
        from app.infrastructure.models import WorkPaper
        wp = WorkPaper(
            id=str(uuid.uuid4()),
            project_id=project_id,
            title=title,
            objective=objective,
            procedures=_json_dumps(procedures),
            findings=_json_dumps(findings),
            conclusion=conclusion,
            prepared_by=prepared_by,
            content=content,
            format=format,
            byte_size=len(content.encode("utf-8")) if content else 0,
            status="draft",
        )
        session.add(wp)
        await session.flush()
        return wp

    async def get_by_id(self, session: AsyncSession, work_paper_id: str):
        from app.infrastructure.models import WorkPaper
        result = await session.execute(
            select(WorkPaper).where(WorkPaper.id == str(work_paper_id))
        )
        return result.scalar_one_or_none()

    async def list_by_project(
        self,
        session: AsyncSession,
        project_id: str,
        limit: int = 20,
        offset: int = 0,
        status: str | None = None,
    ) -> tuple[list, int]:
        from app.infrastructure.models import WorkPaper
        q = select(WorkPaper).where(WorkPaper.project_id == str(project_id))
        count_q = select(func.count(WorkPaper.id)).where(WorkPaper.project_id == str(project_id))
        if status:
            q = q.where(WorkPaper.status == status)
            count_q = count_q.where(WorkPaper.status == status)
        total = (await session.execute(count_q)).scalar_one()
        result = await session.execute(
            q.order_by(WorkPaper.updated_at.desc()).limit(limit).offset(offset)
        )
        return list(result.scalars().all()), total

    async def update_status(
        self,
        session: AsyncSession,
        work_paper_id: str,
        status: str,
        reviewed_by: str | None = None,
        review_note: str = "",
    ):
        from app.infrastructure.models import WorkPaper
        wp = await self.get_by_id(session, work_paper_id)
        if not wp:
            return None
        wp.status = status
        if reviewed_by is not None:
            wp.reviewed_by = reviewed_by
        if review_note:
            wp.review_note = review_note
        wp.version += 1
        await session.flush()
        return wp

    async def update_content(
        self,
        session: AsyncSession,
        work_paper_id: str,
        content: str,
        conclusion: str = "",
        findings: list[dict] | None = None,
    ):
        from app.infrastructure.models import WorkPaper
        wp = await self.get_by_id(session, work_paper_id)
        if not wp:
            return None
        wp.content = content
        wp.byte_size = len(content.encode("utf-8"))
        if conclusion:
            wp.conclusion = conclusion
        if findings is not None:
            wp.findings = _json_dumps(findings)
        wp.version += 1
        await session.flush()
        return wp

    async def delete(self, session: AsyncSession, work_paper_id: str) -> bool:
        from app.infrastructure.models import WorkPaper
        wp = await self.get_by_id(session, work_paper_id)
        if not wp:
            return False
        await session.delete(wp)
        await session.flush()
        return True

    async def link_evidence(
        self,
        session: AsyncSession,
        work_paper_id: str,
        evidence_id: str,
    ):
        from app.infrastructure.models import WorkPaperEvidenceLink
        from sqlalchemy import select as _sel
        existing = (await session.execute(
            _sel(WorkPaperEvidenceLink.id).where(
                (WorkPaperEvidenceLink.work_paper_id == str(work_paper_id))
                & (WorkPaperEvidenceLink.evidence_id == str(evidence_id))
            )
        )).scalar_one_or_none()
        if existing:
            return existing
        link = WorkPaperEvidenceLink(
            id=str(uuid.uuid4()),
            work_paper_id=str(work_paper_id),
            evidence_id=str(evidence_id),
        )
        session.add(link)
        await session.flush()
        return link.id

    async def list_evidence_ids(
        self, session: AsyncSession, work_paper_id: str
    ) -> list[str]:
        from app.infrastructure.models import WorkPaperEvidenceLink
        result = await session.execute(
            select(WorkPaperEvidenceLink.evidence_id)
            .where(WorkPaperEvidenceLink.work_paper_id == str(work_paper_id))
        )
        return [r[0] for r in result.all()]


def _json_dumps(obj) -> str:
    import json
    return json.dumps(obj, ensure_ascii=False)


def _json_loads(s: str):
    import json
    if not s:
        return []
    try:
        return json.loads(s)
    except Exception:
        return []