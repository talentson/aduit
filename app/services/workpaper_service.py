"""R36-R45: WorkPaper service - 工作底稿业务编排。

工作底稿生命周期:
  draft (草稿) → in_review (审核中) → approved (已通过) / rejected (已驳回)
                              → archived (已归档)
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.infrastructure.repositories.repository import WorkPaperRepository

logger = get_logger("audit.workpaper")


def _now_iso() -> str:
    return datetime.utcnow().isoformat() + "Z"


def _render_markdown(
    title: str,
    objective: str,
    procedures: list[str],
    findings: list[dict],
    conclusion: str,
    prepared_by: str | None = None,
    evidences: list[dict] | None = None,
    extra: dict | None = None,
) -> str:
    """渲染 Markdown 工作底稿。"""
    lines: list[str] = []
    lines.append(f"# {title}")
    lines.append("")
    lines.append(f"> 生成时间:{_now_iso()}")
    if prepared_by:
        lines.append(f"> 编制人:{prepared_by}")
    lines.append("")
    lines.append("## 一、审计目标")
    lines.append("")
    lines.append(objective or "未指定")
    lines.append("")

    lines.append("## 二、审计程序")
    lines.append("")
    if procedures:
        for i, p in enumerate(procedures, 1):
            lines.append(f"{i}. {p}")
    else:
        lines.append("1. 审前准备与资料收集")
        lines.append("2. 风险评估与重要性水平确定")
        lines.append("3. 控制测试与实质性程序")
        lines.append("4. 问题识别与法规对照")
        lines.append("5. 审计结论与建议")
    lines.append("")

    lines.append("## 三、识别问题")
    lines.append("")
    if not findings:
        lines.append("未识别出明显问题,建议人工复核。")
    else:
        sev_count: dict[str, int] = {}
        for f in findings:
            sev = str(f.get("severity", "unknown")).lower()
            sev_count[sev] = sev_count.get(sev, 0) + 1
        lines.append(f"共识别 {len(findings)} 个问题,严重度分布:{sev_count}")
        lines.append("")
        for i, f in enumerate(findings, 1):
            sev = f.get("severity", "unknown")
            t = f.get("issue", f.get("title", f"问题 {i}"))
            amount = f.get("amount")
            reg = f.get("regulation_basis", "")
            desc = f.get("description", "")
            lines.append(f"### {i}. [{sev}] {t}")
            if amount is not None:
                lines.append(f"- **涉及金额**:{amount:,.2f} 元")
            if reg:
                lines.append(f"- **法规依据**:{reg}")
            if desc:
                lines.append(f"- **问题描述**:{desc}")
            # 知识库引用
            refs = f.get("knowledge_refs", {})
            if refs:
                for cat_label, items in (
                    ("相关法规", refs.get("regulations", [])),
                    ("相似案例", refs.get("cases", [])),
                    ("适用方法", refs.get("methods", [])),
                ):
                    if items:
                        lines.append(f"- **{cat_label}**:")
                        for it in items[:3]:
                            t2 = it.get("title", "")
                            if t2:
                                lines.append(f"  - {t2}")
            lines.append("")

    if evidences:
        lines.append("## 四、关联证据")
        lines.append("")
        for i, e in enumerate(evidences, 1):
            ev_id = e.get("id", "")[:8]
            issue = (e.get("issue", "") or "")[:60]
            amount = e.get("amount")
            status = e.get("status", "")
            line = f"{i}. `{ev_id}` {issue}"
            if amount is not None:
                line += f" — 涉及金额 {amount:,.2f} 元"
            if status:
                line += f" [{status}]"
            lines.append(line)
        lines.append("")

    lines.append("## 五、审计结论")
    lines.append("")
    lines.append(conclusion or "无")
    lines.append("")
    return "\n".join(lines)


class WorkPaperService:
    """Service for audit work paper operations."""

    def __init__(self, repo: WorkPaperRepository | None = None):
        self.repo = repo or WorkPaperRepository()

    async def create_workpaper(
        self,
        session: AsyncSession,
        project_id: str,
        title: str,
        objective: str,
        procedures: list[str],
        findings: list[dict],
        conclusion: str,
        prepared_by: str | None = None,
        format: str = "markdown",
    ) -> Any:
        """创建工作底稿(同时渲染内容)。"""
        content = _render_markdown(
            title, objective, procedures, findings, conclusion, prepared_by,
        )
        wp = await self.repo.create(
            session,
            project_id=project_id,
            title=title,
            objective=objective,
            procedures=procedures,
            findings=findings,
            conclusion=conclusion,
            prepared_by=prepared_by,
            content=content,
            format=format,
        )
        return wp

    async def get_workpaper(self, session: AsyncSession, work_paper_id: str) -> Any:
        return await self.repo.get_by_id(session, work_paper_id)

    async def list_workpapers(
        self,
        session: AsyncSession,
        project_id: str,
        limit: int = 20,
        offset: int = 0,
        status: str | None = None,
    ) -> tuple[list, int]:
        return await self.repo.list_by_project(
            session, project_id, limit=limit, offset=offset, status=status,
        )

    async def submit_for_review(
        self, session: AsyncSession, work_paper_id: str,
    ) -> Any:
        return await self.repo.update_status(
            session, work_paper_id, "in_review",
        )

    async def approve(
        self,
        session: AsyncSession,
        work_paper_id: str,
        reviewed_by: str,
        review_note: str = "",
    ) -> Any:
        return await self.repo.update_status(
            session, work_paper_id, "approved",
            reviewed_by=reviewed_by, review_note=review_note,
        )

    async def reject(
        self,
        session: AsyncSession,
        work_paper_id: str,
        reviewed_by: str,
        review_note: str,
    ) -> Any:
        return await self.repo.update_status(
            session, work_paper_id, "rejected",
            reviewed_by=reviewed_by, review_note=review_note,
        )

    async def archive(self, session: AsyncSession, work_paper_id: str) -> Any:
        return await self.repo.update_status(session, work_paper_id, "archived")

    async def re_render(
        self,
        session: AsyncSession,
        work_paper_id: str,
    ) -> Any:
        """根据当前数据重新渲染 Markdown 内容。"""
        wp = await self.repo.get_by_id(session, work_paper_id)
        if not wp:
            return None
        procedures = _safe_json_loads(wp.procedures)
        findings = _safe_json_loads(wp.findings)
        evidence_ids = await self.repo.list_evidence_ids(session, work_paper_id)
        evidences = []
        if evidence_ids:
            from sqlalchemy import select

            from app.infrastructure.models import Evidence
            rows = (await session.execute(
                select(Evidence).where(Evidence.id.in_(evidence_ids))
            )).scalars().all()
            evidences = [
                {
                    "id": str(e.id),
                    "issue": e.issue,
                    "amount": e.amount,
                    "status": e.status,
                }
                for e in rows
            ]
        content = _render_markdown(
            wp.title, wp.objective, procedures, findings, wp.conclusion,
            prepared_by=wp.prepared_by, evidences=evidences,
        )
        return await self.repo.update_content(
            session, work_paper_id, content,
            conclusion=wp.conclusion, findings=findings,
        )

    async def link_evidence(
        self, session: AsyncSession, work_paper_id: str, evidence_id: str,
    ) -> str | None:
        return await self.repo.link_evidence(session, work_paper_id, evidence_id)

    async def list_evidence_ids(
        self, session: AsyncSession, work_paper_id: str,
    ) -> list[str]:
        return await self.repo.list_evidence_ids(session, work_paper_id)

    async def delete_workpaper(
        self, session: AsyncSession, work_paper_id: str,
    ) -> bool:
        return await self.repo.delete(session, work_paper_id)


def _safe_json_loads(s: str):
    if not s:
        return []
    try:
        return json.loads(s)
    except Exception:
        return []
