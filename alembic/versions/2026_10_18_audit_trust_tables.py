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

# ── 存在性守卫（KNOWN_GAPS N74）────────────────────────────────────────────
# 逐字内联，而不是 import 一个共享模块：alembic 只在**跑 env.py 的命令**
# （upgrade / downgrade / check / current / stamp）里才把 `alembic/` 挂上 sys.path；
# `alembic heads` / `alembic history` 不跑 env.py，版本文件里的
# `from idempotent_guards import …` 直接 `ModuleNotFoundError` —— 而
# `scripts/prove_pg_readiness.py:351` 与 `tests/test_chain_concurrency.py:224` 正是靠
# `alembic heads` 取唯一 head 的。重复四个文件是 alembic 版本文件的加载机制决定的，
# 不是偷懒（Phase 3 Task 1 实测；裁定：能跑 > DRY，且不为共享模块去改加载方式）。
# 口径沿用本仓已有先例 `2026_06_08_r171_postgres_perf.py:31-48`：一律 sa.inspect(bind)。
# 守卫只决定"建不建"，绝不改变"建成什么样"：下面的列/索引定义与无守卫版本逐字一致。
def has_table(bind: sa.engine.Connection, name: str) -> bool:
    return name in sa.inspect(bind).get_table_names()


def has_index(bind: sa.engine.Connection, table: str, name: str) -> bool:
    if not has_table(bind, table):
        return False
    return name in {i["name"] for i in sa.inspect(bind).get_indexes(table)}


def require_columns(bind: sa.engine.Connection, table: str, columns: Sequence[str]) -> None:
    present = {c["name"] for c in sa.inspect(bind).get_columns(table)}
    missing = [c for c in columns if c not in present]
    if missing:
        raise RuntimeError(f"{table} 已存在但缺列 {missing}：这不是「跳过」能处理的形状（N74）")


def upgrade() -> None:
    bind = op.get_bind()
    if not has_table(bind, "audit_findings"):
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
    require_columns(bind, "audit_findings", ("module", "project_id", "reviewed", "severity", "created_at"))
    # 索引名一律沿用原文件里的那一个表达式：带 op.f() 的继续用 op.f()，裸名的继续裸名。
    # 守卫判的就是"要建的那个名字"，判错名字等于没守卫（N74）。
    if not has_index(bind, "audit_findings", op.f("ix_audit_findings_module")):
        op.create_index(op.f("ix_audit_findings_module"), "audit_findings", ["module"], unique=False)
    if not has_index(bind, "audit_findings", op.f("ix_audit_findings_project_id")):
        op.create_index(op.f("ix_audit_findings_project_id"), "audit_findings", ["project_id"], unique=False)
    if not has_index(bind, "audit_findings", op.f("ix_audit_findings_reviewed")):
        op.create_index(op.f("ix_audit_findings_reviewed"), "audit_findings", ["reviewed"], unique=False)
    if not has_index(bind, "audit_findings", op.f("ix_audit_findings_severity")):
        op.create_index(op.f("ix_audit_findings_severity"), "audit_findings", ["severity"], unique=False)
    if not has_index(bind, "audit_findings", "ix_findings_created_at"):
        op.create_index("ix_findings_created_at", "audit_findings", ["created_at"], unique=False)
    if not has_index(bind, "audit_findings", "ix_findings_project_module"):
        op.create_index("ix_findings_project_module", "audit_findings", ["project_id", "module"], unique=False)


def downgrade() -> None:
    # 只 drop_table：索引随表一起删除，逐条 drop_index 会抛 no such index（见 docstring）。
    # 守卫同样必要（N74）：`downgrade base` 是本阶段判据，库里没这张表时不能炸在 DROP TABLE 上。
    bind = op.get_bind()
    if has_table(bind, "audit_findings"):
        op.drop_table("audit_findings")
