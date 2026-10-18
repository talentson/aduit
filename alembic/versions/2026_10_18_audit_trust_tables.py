"""audit trust tables：新建 audit_findings（审计结论表）

Revision ID: 2026_10_18_audit_trust_tables
Revises: 2026_07_26_project_audit_type
Create Date: 2026-10-18

Phase 1 Task 3（终结"重启即失效"）。围标串标 / 合规 / 检测结论此前只存在于
app/api/bid_review.py 的模块级 dict 里，进程重启即静默清零，而审计结论必须可追溯。
本迁移把 `app/infrastructure/audit_models.AuditFinding` 建成真实表。

本修订**只建 audit_findings**：审计轨迹表 audit_events 由 Task 4 在自己的修订里加
（R2）。模型必须由 alembic/env.py 显式 import 才会进迁移元数据，env.py 已补上。

downgrade 只 drop_table：索引随表一起消失（SQLite 与 PostgreSQL 都是这个行为），
"先 drop_index 再 drop_table"会在索引已不存在时抛
`no such index: ...` —— 本项目在 baseline 迁移上就被这条坑过（R2 / N12 记录）。

本修订就地改写过一次（评审 FIX-7）：`created_at` 原来被建了两个索引
（列上 `index=True` 的 ix_audit_findings_created_at + `__table_args__` 里的
ix_findings_created_at），重复纯属写放大。因为这张表还没有任何已部署实例
（无远端、未发版），按 controller 裁定直接编辑本修订使其与模型一致，
而不是再叠一层 drop_index 修订。建成对象共 6 个索引。

**又一处就地改写（Task 5 修复轮 FIX-1）**：加 `reviewed_by` / `reviewed_at` 两列
（都可空）。理由与上面那次相同 —— `audit_findings` 仍未发版（无远端、开发库 0 行），
叠一层 `add_column` 修订只会让这张表的历史变成两次迁移的合成物；`alembic check`
必须继续 exit 0，所以这两列的定义与
`app/infrastructure/audit_models.AuditFinding` 逐字对齐（String(36) / DateTime，
均 nullable=True，**不加索引**）。`reviewed` 一列不动：门禁与既有
`COUNT(*) FILTER (WHERE reviewed IS TRUE)` 的形状都依赖它。
downgrade 依旧只 drop_table（索引随表消失，见上文）。
"""
from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa

from alembic import op

revision: str = "2026_10_18_audit_trust_tables"
down_revision: Union[str, None] = "2026_07_26_project_audit_type"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "audit_findings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("module", sa.String(length=40), nullable=False),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("severity", sa.String(length=10), nullable=False),
        sa.Column("detail_json", sa.Text(), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("llm_provider", sa.String(length=20), nullable=False),
        sa.Column("reviewed", sa.Boolean(), nullable=False),
        # FIX-1：复核的可归因凭据（谁批的 / 什么时候批的）。都可空 ——
        # 未复核的行两列都是 NULL，历史/DBA 手工置位的行只有 reviewed。
        sa.Column("reviewed_by", sa.String(length=36), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_audit_findings_module"), "audit_findings", ["module"], unique=False)
    op.create_index(op.f("ix_audit_findings_project_id"), "audit_findings", ["project_id"], unique=False)
    op.create_index(op.f("ix_audit_findings_reviewed"), "audit_findings", ["reviewed"], unique=False)
    op.create_index(op.f("ix_audit_findings_severity"), "audit_findings", ["severity"], unique=False)
    op.create_index("ix_findings_created_at", "audit_findings", ["created_at"], unique=False)
    op.create_index("ix_findings_project_module", "audit_findings", ["project_id", "module"], unique=False)


def downgrade() -> None:
    # 只 drop_table：索引随表一起删除，逐条 drop_index 会抛 no such index（见 docstring）。
    op.drop_table("audit_findings")
