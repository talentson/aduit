"""SQLAlchemy ORM models."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(UTC)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    username: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), default="user", index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    mfa_secret: Mapped[str | None] = mapped_column(String(64), nullable=True)
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    last_login: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)  # R41: index
    created_by: Mapped[str] = mapped_column(String(36), nullable=False, index=True)  # R41: index
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)  # R41: index
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)

    # 审计项目类型与规划元数据（新建项目-类型自动识别 + 标准资料/成果目录规划）
    audit_type: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    audit_object: Mapped[str | None] = mapped_column(Text, nullable=True)  # 被审计单位/对象
    audit_period: Mapped[str | None] = mapped_column(String(100), nullable=True)  # 审计期间
    audit_scope: Mapped[str | None] = mapped_column(Text, nullable=True)  # 审计范围
    folder_plan: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON: 标准资料/成果目录规划


class Evidence(Base):
    __tablename__ = "evidences"
    # R33: composite index for the common "list evidences by project + status" query
    __table_args__ = (
        Index("ix_evidences_project_status", "project_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id"), nullable=False, index=True)
    issue: Mapped[str] = mapped_column(Text, nullable=False)
    basic_situation: Mapped[str] = mapped_column(Text, nullable=True)
    regulation_basis: Mapped[str] = mapped_column(Text, nullable=True)
    amount: Mapped[float] = mapped_column(Float, nullable=True)
    severity: Mapped[str] = mapped_column(String(20), nullable=True)
    source_doc: Mapped[str] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    rejection_reason: Mapped[str] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(36), nullable=True, index=True)  # R41: index
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)  # R41: index
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


class SystemSetting(Base):
    __tablename__ = "system_settings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=True)
    updated_by: Mapped[str] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


class OutboxMessage(Base):
    __tablename__ = "outbox_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    topic: Mapped[str] = mapped_column(String(100), nullable=False, index=True)  # R41: index
    payload: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)  # R41: index
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)  # R41: index


class KnowledgeItem(Base):
    __tablename__ = "knowledge_items"
    # R34: composite index for "list items by category, newest first" queries
    __table_args__ = (
        Index("ix_knowledge_items_category_created", "category", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    title: Mapped[str] = mapped_column(String(500), nullable=False, index=True)  # R41: index
    content: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(100), default="general", index=True)  # R41: index
    vector_id: Mapped[str] = mapped_column(String(36), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)  # R41: index
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


# ──────────────────────────────────────────────────────────
# R36-R45: 审计工作底稿 (WorkPaper) 模型
# ──────────────────────────────────────────────────────────

class WorkPaper(Base):
    """审计工作底稿 — 记录审计程序执行情况 + 识别问题 + 结论建议。"""

    __tablename__ = "work_papers"
    # R35: composite index for "list work papers by project + status"
    __table_args__ = (
        Index("ix_work_papers_project_status", "project_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    objective: Mapped[str] = mapped_column(Text, default="", nullable=False)
    procedures: Mapped[str] = mapped_column(Text, default="", nullable=False)  # JSON array
    findings: Mapped[str] = mapped_column(Text, default="", nullable=False)  # JSON array
    conclusion: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    # status: draft | in_review | approved | rejected | archived
    prepared_by: Mapped[str] = mapped_column(String(36), nullable=True)
    reviewed_by: Mapped[str] = mapped_column(String(36), nullable=True)
    review_note: Mapped[str] = mapped_column(Text, default="")
    format: Mapped[str] = mapped_column(String(20), default="markdown")
    content: Mapped[str] = mapped_column(Text, default="")  # 渲染后的内容
    byte_size: Mapped[int] = mapped_column(Integer, default=0)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


class WorkPaperEvidenceLink(Base):
    """工作底稿-证据 多对多关联。"""

    __tablename__ = "work_paper_evidence_links"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    work_paper_id: Mapped[str] = mapped_column(String(36), ForeignKey("work_papers.id", ondelete="CASCADE"), nullable=False, index=True)
    evidence_id: Mapped[str] = mapped_column(String(36), ForeignKey("evidences.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


# ──────────────────────────────────────────────────────────
# R46-R55: 报告 (Report) 模型
# ──────────────────────────────────────────────────────────

class Report(Base):
    """审计报告 — 最终对外交付物。"""

    __tablename__ = "reports"
    # R36: composite index for "list reports by project + status"
    __table_args__ = (
        Index("ix_reports_project_status", "project_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id"), nullable=False, index=True)
    work_paper_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("work_papers.id"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="")
    risk_level: Mapped[str] = mapped_column(String(20), default="low")
    format: Mapped[str] = mapped_column(String(20), default="markdown")  # markdown | html | json
    content: Mapped[str] = mapped_column(Text, default="")
    byte_size: Mapped[int] = mapped_column(Integer, default=0)
    issues_count: Mapped[int] = mapped_column(Integer, default=0)
    high_severity_count: Mapped[int] = mapped_column(Integer, default=0)
    medium_severity_count: Mapped[int] = mapped_column(Integer, default=0)
    total_amount: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)  # draft | final | archived
    generated_by: Mapped[str] = mapped_column(String(36), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


class ReportTemplate(Base):
    """报告模板。"""

    __tablename__ = "report_templates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    format: Mapped[str] = mapped_column(String(20), default="markdown")
    content: Mapped[str] = mapped_column(Text, default="")
    variables: Mapped[str] = mapped_column(Text, default="")
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


class WorkflowInstanceModel(Base):
    """工作流实例持久化模型。"""

    __tablename__ = "workflow_instances"
    __table_args__ = (
        Index("ix_wf_project", "project_id"),
        Index("ix_wf_stage", "current_stage"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    definition_id: Mapped[str] = mapped_column(String(50), default="standard_audit")
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id"), nullable=False, index=True)
    project_name: Mapped[str] = mapped_column(String(200), default="")
    state: Mapped[str] = mapped_column(String(20), default="active")
    current_stage: Mapped[str] = mapped_column(String(30), default="proposal")
    history_json: Mapped[str] = mapped_column(Text, default="[]")
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)
