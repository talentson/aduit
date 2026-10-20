"""招投标审查的过程产物（报告 / 全量审查记录 / 合规检查结果 / 批量分析）。

Phase 2 Task 5：这些过去是 `app/api/bid_review.py` 的模块级 dict，进程一重启就没了。
和 `audit_findings` 分表：那表装"结论"并有门禁语义（severity/reviewed），这里装
"用户可取回的产物"，形状由 payload_json 原样承载、原样还原（legacy_payload 的先例）。
必须和 `app.infrastructure.database.Base` 共用基类，并在 alembic/env.py 显式 import。

为什么单独一张表而不是往 `audit_findings` 里塞（Phase 1 Task 3 那张）：
1. 语义不同。`audit_findings` 的 `severity` / `reviewed` 是报告发布门禁的判据
   （`app/services/report_gate.py`），把"审查报告.txt 的正文"写成一条结论行会让
   门禁统计凭空多出条目；
2. 查找键不同。结论按 `project_id`（N42 里还兼作运行句柄）查，产物按
   `kind + ref_id` 这个**对外句柄**查，所以这里给它单独的复合唯一索引；
3. 生命周期不同。产物会被同一句柄反复重写（重新生成报告），upsert 是正常路径，
   而结论行是不可变证据。

`kind` 的取值集合在本模块定义为 `ARTIFACT_KINDS`，服务层按它把守入参 ——
拼错的 kind 会造出一行读取点永远过滤不到的产物，所以宁可当场 ValueError。

`ref_id` 是客户端手里那个句柄（历史上是 `cc-` / `fr-` / `rpt-` / `batch-` 之类），
列宽 64；`payload_of()` 只在该 payload 自己没带 `id` 时才用它兜底，绝不把 payload
自带的句柄换成 `id`（Phase 1 `legacy_payload` 的裁定，否则客户端按 `rpt-…` 取回会 404）。

`project_id` 可空：这五类产物里有两类（批量分析、上传文档）历史上就没有项目上下文，
不像 `audit_findings.project_id` 那样拿它当运行句柄，所以这里不需要 N42 那套双含义。
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database import Base

# 五种 kind，全部来自历史上那五个 dict 的名字，读代码时能一眼对上
KIND_REPORT = "report"
KIND_FULL_REVIEW = "full_review"
KIND_COMPLIANCE_RESULT = "compliance_result"
KIND_BATCH_RESULT = "batch_result"
KIND_DOCUMENT = "document"
ARTIFACT_KINDS: frozenset[str] = frozenset(
    {KIND_REPORT, KIND_FULL_REVIEW, KIND_COMPLIANCE_RESULT, KIND_BATCH_RESULT, KIND_DOCUMENT}
)

# 列宽常量：迁移、服务层校验、模型三处必须同源（评审 FIX-R2e 的教训是词表只能有一份）。
REF_ID_MAX_LEN = 64
PROJECT_ID_MAX_LEN = 36
PROJECT_NAME_MAX_LEN = 200
TITLE_MAX_LEN = 300
STATUS_MAX_LEN = 20
DEFAULT_STATUS = "completed"

# `status` 的词表（Phase 2 Task 5 修复轮 F-4b，闭合 N70(b)）：**闭集**，取值就是端点今天
# 实际写进这一列的并集 —— `completed`（报告/合规结果/批量结果/解析成功的文档）、
# `pending`（`POST /records` 与 `/full-review/records` 登记时的初始态）、
# `failed`（解析失败的文档）。它和 `ARTIFACT_KINDS` 放在一起，是因为两样的病一模一样：
# 列外的值会让读侧永远过滤不到，或者（PostgreSQL 上）直接把请求打成 500。
#
# 为什么是"词表归一 + 回落"而不是 `_clamp_text` 截断：这一列**调用方可控**
# （`report["status"]` / `record["status"]` 来自请求体），SQLite 静默收下 200 字符、
# PostgreSQL 抛 `value too long`；截断又会让列与 payload 说两种话还不发一言。
# 本仓对同族问题（caller 可控的 `severity`）的先例是 `finding_service.normalize_severity()`：
# 词表外的值一律回落 + `logger.warning` 留痕 —— 列与 payload 允许不一致，但必须说清楚。
# 三个词都远短于 `STATUS_MAX_LEN`，所以词表本身就是那道列宽的钳。
#
# **没有**把 `running` 放进来：今天没有任何一条路径写它，塞进闭集只会被下一个人读成
# "这套产物已经有运行态状态机"。真要加，得先有写它的那条路径。
ARTIFACT_STATUSES: frozenset[str] = frozenset({DEFAULT_STATUS, "pending", "failed"})


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(UTC)


class BidReviewArtifact(Base):
    __tablename__ = "bid_review_artifacts"
    __table_args__ = (
        Index("ix_artifacts_kind_ref", "kind", "ref_id", unique=True),
        Index("ix_artifacts_project_kind", "project_id", "kind"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    # 对外句柄：历史上是 cc-/fr-/rpt-/batch-uuid 之类，继续原样返回，前端契约不动
    ref_id: Mapped[str] = mapped_column(String(REF_ID_MAX_LEN), nullable=False)
    project_id: Mapped[str | None] = mapped_column(String(PROJECT_ID_MAX_LEN), nullable=True)
    project_name: Mapped[str] = mapped_column(String(PROJECT_NAME_MAX_LEN), default="")
    title: Mapped[str] = mapped_column(String(TITLE_MAX_LEN), nullable=False)
    status: Mapped[str] = mapped_column(String(STATUS_MAX_LEN), default=DEFAULT_STATUS)
    payload_json: Mapped[str] = mapped_column(Text, default="{}")
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
