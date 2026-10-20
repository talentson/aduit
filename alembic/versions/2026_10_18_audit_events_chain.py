"""audit events chain：新建 audit_events（防篡改审计轨迹表）

Revision ID: 2026_10_18_audit_events_chain
Revises: 2026_10_18_audit_trust_tables
Create Date: 2026-10-18

Phase 1 Task 4（终结"日志可以被悄悄改"，docs/KNOWN_GAPS.md P1-1）。今天真正在写的
审计路径 `app/core/audit_log.py:115-136` 只往 `./logs/audit.log.jsonl` 追加明文，
任何人编辑那几行都不会留下痕迹；`app/security/audit.py` 里那套链式哈希绑的是内存
事件列表，重启即失效且 `verify_hash_chain` 零调用点。本迁移把 `AuditEvent`
（`app/infrastructure/audit_models.py`）建成真实表：每行的 HMAC 覆盖自身全部字段 +
上一行（`seq-1`）的 hash，`app/services/chain_audit.verify_chain()` 可以从一次全新的
库读取重算整条链，`scripts/verify_audit_chain.py` 提供离线校验入口。

`seq` 就是链的顺序本身，所以这里只给它主键；`ts / action / user_id` 三个索引是给
查询端点（按时间/动作/用户过滤）用的，由模型列上的 `index=True` 声明。

`sqlite_autoincrement=True`（修复轮 FIX-C，直接改这一版而不是再叠一个新迁移：本修订
尚未发布，无远端、开发库里这张表 0 行，改前和 Task 3 的修订同样是"就地改"）：
默认的 `INTEGER PRIMARY KEY` 是 rowid，"当前最大值 +1"，删掉尾部一行后那个 seq 会被
下一条事件重新用出去 —— 于是"删尾行 + 继续写"是**悄悄替换最近一段轨迹**，链还能回到
`total=N / ok=True`（评审篡改矩阵第 11 场景，实测复现）。AUTOINCREMENT 让计数器只增
不减，被删的 seq 变成 `verify_chain` 能报出来的空洞。PG 侧 `serial`/identity 本来就
只增不减，语义与之一致（同一条推理写进 chain_audit 的 docstring）。

downgrade 只 drop_table：索引随表一起消失（SQLite 与 PostgreSQL 都是这个行为），
"先 drop_index 再 drop_table"会在索引已不存在时抛 `no such index: ...` —— 本项目
在 baseline 迁移上就被这条坑过（R2 / N12 记录，Task 3 的修订同样如此）。
SQLite 为 AUTOINCREMENT 自动维护的 `sqlite_sequence` 不需要（也不能）手动清理：
表被 drop 时它的行一起消失，而 SQLAlchemy 的 SQLite 检视器本来就按 `sqlite_` 前缀
过滤掉这张内部表，`alembic check` 不会因此报漂移。
"""
from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa

from alembic import op

revision: str = "2026_10_18_audit_events_chain"
down_revision: Union[str, None] = "2026_10_18_audit_trust_tables"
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


_TABLE_NAME = "audit_events"


def _table_columns() -> list[sa.Column]:
    """本修订的列定义 —— 唯一一份（create_table 与补列共用，R8）。"""
    return [
        sa.Column("seq", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("ts", sa.DateTime(), nullable=False),
        sa.Column("action", sa.String(length=60), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=True),
        sa.Column("username", sa.String(length=100), nullable=True),
        sa.Column("resource", sa.String(length=200), nullable=False),
        sa.Column("path", sa.String(length=300), nullable=False),
        sa.Column("method", sa.String(length=10), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("prev_hash", sa.String(length=64), nullable=False),
        sa.Column("hash", sa.String(length=64), nullable=False),
    ]


def upgrade() -> None:
    bind = op.get_bind()
    if not has_table(bind, _TABLE_NAME):
        op.create_table(
            _TABLE_NAME,
            *_table_columns(),
            sa.PrimaryKeyConstraint("seq"),
            # FIX-C：真 AUTOINCREMENT（计数器只增不减），删尾行后续写会留下可报的空洞。
            # 这个方言选项必须与模型 `AuditEvent.__table_args__` 保持一致，否则
            # `alembic check` 之外的 DDL 与模型就不是一张表了。
            sqlite_autoincrement=True,
        )
    # 全部 12 列都要在（R8：清单等于 create_table 会建出的列集 —— 链的取证哪一列都不能少）。
    ensure_columns(bind, _TABLE_NAME, _table_columns())
    if not has_index(bind, _TABLE_NAME, op.f("ix_audit_events_action")):
        op.create_index(op.f("ix_audit_events_action"), _TABLE_NAME, ["action"], unique=False)
    if not has_index(bind, _TABLE_NAME, op.f("ix_audit_events_ts")):
        op.create_index(op.f("ix_audit_events_ts"), _TABLE_NAME, ["ts"], unique=False)
    if not has_index(bind, _TABLE_NAME, op.f("ix_audit_events_user_id")):
        op.create_index(op.f("ix_audit_events_user_id"), _TABLE_NAME, ["user_id"], unique=False)


def downgrade() -> None:
    # 只 drop_table：索引随表一起删除，逐条 drop_index 会抛 no such index（见 docstring）。
    # 守卫同样必要（N74）：`downgrade base` 是本阶段判据，库里没这张表时不能炸在 DROP TABLE 上。
    bind = op.get_bind()
    if has_table(bind, _TABLE_NAME):
        op.drop_table(_TABLE_NAME)
