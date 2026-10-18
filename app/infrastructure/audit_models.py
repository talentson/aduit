"""审计结论与审计轨迹的持久化模型。

与 app/infrastructure/models.py 分文件：那个文件已 700+ 行，且这两张表写多读少、
生命周期独立。注意二者必须共用 app.infrastructure.database.Base，
并在 alembic/env.py 里显式 import 才会进入迁移元数据。

为什么需要这张表（Phase 1 Task 3）：围标串标 / 合规 / 检测结论此前只活在
app/api/bid_review.py 的模块级 dict 里，进程重启或崩溃即静默清零。审计结论是要
被追责的证据，必须可追溯，所以落库。

`project_id` 目前承载两种语义（docs/KNOWN_GAPS.md N42）：
  1. 调用方给了项目上下文时，它是真实项目 ID；
  2. 没有项目上下文时（bid_review 的历史 payload 就没有），它退化为
     **该运行/记录自身的 ID**（检测 ID、筛查 ID、记录 ID）。
这样 `list_findings(session, project_id=detection_id)` 才能成为历史端点的查找路径。
这是有意留下的债，Phase 2 要把它拆成 `project_id` / `run_id` 两列。

本迁移只建 `audit_findings`；`audit_events`（审计轨迹）由 Task 4 在自己的修订里加。
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(UTC)


class AuditFinding(Base):
    __tablename__ = "audit_findings"
    __table_args__ = (
        Index("ix_findings_project_module", "project_id", "module"),
        # created_at 只留这一个具名索引（评审 FIX-7）：列上再写 index=True 会
        # 让同一列建出两个索引（ix_audit_findings_created_at + ix_findings_created_at），
        # 纯写放大，而且 alembic check 会一直照着这份重复清单去比对 schema。
        Index("ix_findings_created_at", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    # 项目 ID；无项目上下文时为该运行/记录自身的 ID（见模块 docstring 与 N42）。
    # 列宽 36 与库里其它 ID 列一致：更长的入参由 finding_service 统一截断并留警告
    # （SQLite 静默截断、PostgreSQL 直接报错，评审 FIX-6），空值一律 ValueError。
    project_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    module: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(40), default="issue")
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    severity: Mapped[str] = mapped_column(String(10), default="medium", index=True)
    detail_json: Mapped[str] = mapped_column(Text, default="{}")
    # 真实来源：rule_engine / llm / hybrid / mock / unknown，取值由 finding_service
    # 的 ALLOWED_SOURCES 白名单把关，白名单外一律按 unknown 存（评审 FIX-5 / R6）
    source: Mapped[str] = mapped_column(String(20), default="rule_engine")
    # provider 名是运维可配的（manager 会给 fallback，settings 可以是 auto/自定义名），
    # 所以不按词表放行而是按形状校验：非空、≤本列宽度、只含 [A-Za-z0-9_.:-]，
    # 不合格才降级 unknown（修复轮 FIX-R2f）。列宽 20 就是形状校验的上限，两处必须一致。
    llm_provider: Mapped[str] = mapped_column(String(20), default="none")
    reviewed: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
