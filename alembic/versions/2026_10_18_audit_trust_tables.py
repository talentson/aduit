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

**Phase 3 Task 1 修复轮（裁定 R8）给这次就地改写补了出路**：就地改写只对新库生效 ——
被 dev 模式 `create_all` 塑形过的存量库里 `audit_findings` 已经存在，`create_all` 不会
ALTER 已有的表，所以那种库里只有 12 列（本仓 `data/audit.db` 曾长期是这个形状，直到
2026-10-21 靠下面这条补列路真修为 14 列，当时的库指纹 = md5 `2bc291a6…`；那同一个库又在
2026-10-23 因决策 A（开发态口令与库内 admin 哈希不匹配，bootstrap 一次性重写那行哈希）换了一次值，
当前钉值写在本仓 `scripts/hush_server.py` 的 `DEV_DB_EXPECTED_MD5`，来历见 `docs/OPERATIONS.md` §0.7）。
光加"表已存在就跳过建表"的守卫只让
`alembic upgrade head` 能跑，代码在该形状的库上仍然 500（`app/api/findings.py:203` 与
报告生成读这两列）。所以 `upgrade()` 现在走 `ensure_columns()`：缺的列用
`_table_columns()` 里**同一份**定义 `op.add_column` 补上，补完仍缺就抛（N74/R8）。
常驻判据：`tests/test_migration_idempotent_replay.py`
::`test_shaped_replay_leaves_every_column_the_revisions_declare`。
"""
from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa

from alembic import op

revision: str = "2026_10_18_audit_trust_tables"
down_revision: Union[str, None] = "2026_07_26_project_audit_type"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# ── 存在性守卫 + 缺列补齐（KNOWN_GAPS N74 / 裁定 R8）────────────────────────
# 逐字内联，而不是 import 一个共享模块：alembic 只在**跑 env.py 的命令**
# （upgrade / downgrade / check / current / stamp）里才把 `alembic/` 挂上 sys.path；
# `alembic heads` / `alembic history` 不跑 env.py，版本文件里的
# `from idempotent_guards import …` 直接 `ModuleNotFoundError` —— 而
# `scripts/prove_pg_readiness.py:351` 与 `tests/test_chain_concurrency.py:224` 正是靠
# `alembic heads` 取唯一 head 的。重复四个文件是 alembic 版本文件的加载机制决定的，
# 不是偷懒（Phase 3 Task 1 实测；裁定：能跑 > DRY，且不为共享模块去改加载方式）。
# 口径沿用本仓已有先例 `2026_06_08_r171_postgres_perf.py:31-48`：一律 sa.inspect(bind)。
# 守卫决定"建不建"；`ensure_columns` 决定"缺的列按本修订自己的定义补上"（R8）——
# 只跳过建表的话，被 create_all 塑形过又少列的库（`audit_findings` 就缺
# `reviewed_by`/`reviewed_at` 这两列，它们是就地改写 FIX-1 加的）迁移能跑而代码照样 500。
# 列定义只有 `_table_columns()` **这一份**，create_table 与 add_column 都从它取，
# 所以两条路径不可能把类型/可空性写成两样东西。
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
        raise RuntimeError(f"{table} 缺列 {missing}：本修订的 add_column 补完之后仍然缺（N74/R8）")


def ensure_columns(bind: sa.engine.Connection, table: str, columns: Sequence[sa.Column]) -> None:
    """表已在但少列 → 用本修订自己的列定义 `add_column` 补齐，补完再断言一次（R8）。

    NOT NULL 列且库里已有行时 `ALTER TABLE ADD COLUMN` 会直接报错，那是这条路**该红**
    的形状（库里没有足够信息凭空造出这一列，不许拿假值静默填）。补齐与建表用的是
    同一份定义（`_table_columns()`），所以两条路径不会把类型/可空性说成两样。
    """
    present = {c["name"] for c in sa.inspect(bind).get_columns(table)}
    for col in columns:
        if col.name not in present:
            op.add_column(table, col)
    require_columns(bind, table, [c.name for c in columns])


_TABLE_NAME = "audit_findings"


def _table_columns() -> list[sa.Column]:
    """本修订的列定义 —— 唯一一份（create_table 与补列共用，R8）。与
    `app/infrastructure/audit_models.AuditFinding` 逐字对齐。"""
    return [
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
    ]


def upgrade() -> None:
    bind = op.get_bind()
    if not has_table(bind, _TABLE_NAME):
        op.create_table(
            _TABLE_NAME,
            *_table_columns(),
            sa.PrimaryKeyConstraint("id"),
        )
    # 全部 14 列都要在（R8：清单等于 create_table 会建出的列集，一列都不能少点名）。
    ensure_columns(bind, _TABLE_NAME, _table_columns())
    # 索引名一律沿用原文件里的那一个表达式：带 op.f() 的继续用 op.f()，裸名的继续裸名。
    # 守卫判的就是"要建的那个名字"，判错名字等于没守卫（N74）；库里缺的索引由这里补建，
    # create_index 的列与 unique 参数一个字没改。
    if not has_index(bind, _TABLE_NAME, op.f("ix_audit_findings_module")):
        op.create_index(op.f("ix_audit_findings_module"), _TABLE_NAME, ["module"], unique=False)
    if not has_index(bind, _TABLE_NAME, op.f("ix_audit_findings_project_id")):
        op.create_index(op.f("ix_audit_findings_project_id"), _TABLE_NAME, ["project_id"], unique=False)
    if not has_index(bind, _TABLE_NAME, op.f("ix_audit_findings_reviewed")):
        op.create_index(op.f("ix_audit_findings_reviewed"), _TABLE_NAME, ["reviewed"], unique=False)
    if not has_index(bind, _TABLE_NAME, op.f("ix_audit_findings_severity")):
        op.create_index(op.f("ix_audit_findings_severity"), _TABLE_NAME, ["severity"], unique=False)
    if not has_index(bind, _TABLE_NAME, "ix_findings_created_at"):
        op.create_index("ix_findings_created_at", _TABLE_NAME, ["created_at"], unique=False)
    if not has_index(bind, _TABLE_NAME, "ix_findings_project_module"):
        op.create_index("ix_findings_project_module", _TABLE_NAME, ["project_id", "module"], unique=False)


def downgrade() -> None:
    # 只 drop_table：索引随表一起删除，逐条 drop_index 会抛 no such index（见 docstring）。
    # 守卫同样必要（N74）：`downgrade base` 是本阶段判据，库里没这张表时不能炸在 DROP TABLE 上。
    bind = op.get_bind()
    if has_table(bind, _TABLE_NAME):
        op.drop_table(_TABLE_NAME)
