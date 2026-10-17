"""Consolidated repositories.

R12 增强:
  - KnowledgeRepository 新增 search_keyword / cursor_paginate / list_all
  - 所有 DB 访问统一在 repository 层,service 不再直接写 SQL
"""
from __future__ import annotations

import logging
import uuid

from sqlalchemy import case, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.models import Evidence, KnowledgeItem, Project


class AuditRepository:
    """Repository for audit project operations."""

    async def create_project(
        self,
        session: AsyncSession,
        name: str,
        description: str,
        created_by: str,
        *,
        audit_type: str | None = None,
        audit_object: str | None = None,
        audit_period: str | None = None,
        audit_scope: str | None = None,
        folder_plan: str | None = None,
    ) -> Project:
        project = Project(
            id=str(uuid.uuid4()),
            name=name,
            description=description,
            created_by=str(created_by),
            audit_type=audit_type,
            audit_object=audit_object,
            audit_period=audit_period,
            audit_scope=audit_scope,
            folder_plan=folder_plan,
        )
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

    async def update_project(
        self,
        session: AsyncSession,
        project_id: str,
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
        仅当显式传入非哨兵值时更新；folder_plan 显式传 None 表示清空。
        """
        result = await session.execute(select(Project).where(Project.id == str(project_id)))
        project = result.scalar_one_or_none()
        if not project:
            return None
        if name is not None:
            project.name = name
        if description is not None:
            project.description = description
        if status is not None:
            project.status = status
        if audit_type != "__skip__":
            project.audit_type = audit_type
        if audit_object != "__skip__":
            project.audit_object = audit_object
        if audit_period != "__skip__":
            project.audit_period = audit_period
        if audit_scope != "__skip__":
            project.audit_scope = audit_scope
        if folder_plan != "__skip__":
            project.folder_plan = folder_plan
        return project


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
        """基于关键词 tokens 的 LIKE OR 搜索(title/content 任一包含)。

        R13: 转义 LIKE 通配符 (%, _, \\) 防止注入。
        R15: 将相关度打分下推到 SQL (CASE 表达式),按 score DESC 排序后
             再 LIMIT,避免加载全表后在 Python 中重排。
        """
        if not tokens:
            return []
        q = select(KnowledgeItem)
        if category:
            q = q.where(KnowledgeItem.category == category)
        conditions = []
        # R15: SQL-level relevance score — title match +2, content match +1
        score_expr = literal(0)
        for tok in tokens[:max_tokens]:
            # R13: 转义 LIKE 通配符
            safe_tok = tok.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            like = f"%{safe_tok}%"
            title_cond = KnowledgeItem.title.ilike(like, escape="\\")
            content_cond = KnowledgeItem.content.ilike(like, escape="\\")
            conditions.append(title_cond)
            conditions.append(content_cond)
            score_expr = score_expr + case((title_cond, 2), else_=0) + case((content_cond, 1), else_=0)
        if conditions:
            q = q.where(or_(*conditions))
        # R15: 按 SQL 计算的相关度排序,再按 updated_at 兜底
        q = q.order_by(score_expr.desc(), KnowledgeItem.updated_at.desc()).limit(top_k)
        result = await session.execute(q)
        return list(result.scalars().all())

    async def cursor_paginate(
        self,
        session: AsyncSession,
        limit: int = 20,
        cursor: str | None = None,
        category: str | None = None,
    ) -> tuple[list[KnowledgeItem], int]:
        """基于 (created_at, id) 复合游标的稳定分页,返回 (items, total)。

        R13: 修复 UUID 游标不可靠问题 — UUID 是随机的,id > cursor 无法保证顺序。
        改用 (created_at DESC, id DESC) 排序 + 复合游标。
        游标格式: "{created_at_iso}|{id}"
        """
        count_q = select(func.count(KnowledgeItem.id))
        if category:
            count_q = count_q.where(KnowledgeItem.category == category)
        total = (await session.execute(count_q)).scalar_one()

        q = select(KnowledgeItem)
        if category:
            q = q.where(KnowledgeItem.category == category)

        # R13: 解析复合游标
        if cursor:
            try:
                parts = cursor.split("|", 1)
                if len(parts) == 2:
                    cursor_ts, cursor_id = parts[0], parts[1]
                    from sqlalchemy import and_
                    # (created_at, id) < (cursor_ts, cursor_id) 在 DESC 排序下
                    q = q.where(
                        or_(
                            KnowledgeItem.created_at < cursor_ts,
                            and_(
                                KnowledgeItem.created_at == cursor_ts,
                                KnowledgeItem.id < cursor_id,
                            ),
                        )
                    )
            except Exception:
                # 游标解析失败,忽略游标从头开始
                pass

        q = q.order_by(KnowledgeItem.created_at.desc(), KnowledgeItem.id.desc()).limit(limit + 1)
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


logger = logging.getLogger("audit.repo.report")


class ReportRepository:
    """Repository for report operations.

    已实现真实 CRUD: create / get_by_id / list_by_project / update /
    update_status / delete。
    """

    async def create(
        self,
        session: AsyncSession,
        project_id: str,
        title: str,
        summary: str = "",
        content: str = "",
        format: str = "markdown",
        risk_level: str = "low",
        generated_by: str | None = None,
        work_paper_id: str | None = None,
    ):
        from app.infrastructure.models import Report
        report = Report(
            id=str(uuid.uuid4()),
            project_id=str(project_id),
            title=title,
            summary=summary,
            content=content,
            format=format,
            risk_level=risk_level,
            generated_by=generated_by,
            work_paper_id=work_paper_id,
            byte_size=len(content.encode("utf-8")) if content else 0,
            status="draft",
        )
        session.add(report)
        await session.flush()
        return report

    async def get_by_id(self, session: AsyncSession, report_id: str):
        from app.infrastructure.models import Report
        result = await session.execute(
            select(Report).where(Report.id == str(report_id))
        )
        return result.scalar_one_or_none()

    async def list_by_project(
        self, session: AsyncSession, project_id: str, limit: int = 20, offset: int = 0
    ) -> tuple[list, int]:
        from app.infrastructure.models import Report
        pid = str(project_id)
        count_q = select(func.count(Report.id)).where(Report.project_id == pid)
        total = (await session.execute(count_q)).scalar_one()
        result = await session.execute(
            select(Report)
            .where(Report.project_id == pid)
            .order_by(Report.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all()), total

    async def update(self, session: AsyncSession, report) -> None:
        """更新报告 — 由 service 层修改属性后调用 flush。"""
        await session.flush()

    async def update_status(
        self, session: AsyncSession, report_id: str, status: str
    ):
        report = await self.get_by_id(session, report_id)
        if not report:
            return None
        report.status = status
        report.version += 1
        await session.flush()
        return report

    async def delete(self, session: AsyncSession, report_id: str) -> bool:
        report = await self.get_by_id(session, report_id)
        if not report:
            return False
        await session.delete(report)
        await session.flush()
        return True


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
        from sqlalchemy import select as _sel

        from app.infrastructure.models import WorkPaperEvidenceLink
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
