"""audit seq allocation：新建 audit_seq_counter，并把 audit_events.seq 的库端发号摘掉

Revision ID: 2026_10_20_audit_seq_allocation
Revises: 2026_10_20_bid_review_artifacts
Create Date: 2026-10-20

Phase 2 Task 6B（终结"PG 上应该没问题"这句推理，docs/KNOWN_GAPS.md N46）。

**为什么要有这张表**：链的顺序 `seq` 今天由库端自增分配，而 PostgreSQL 侧那串号
**发出去就不回来**。2026-10-20 在真 PG 17.11 的一次性库上实测过两次：

* 按 `[a1, a2, (a3 真回滚), a4]` 写四条 → 读回 `seqs = [1, 2, 4]`，
  `verify_chain() → ok=False / broken_at=4 / reason=seq_gap`；
* 把 `audit_events` 清空再写，首行拿到的仍是旧水位之后的号（实测 `[5, 6, 8]`、`[9, 10, …]`）
  —— `DELETE` 都拨不回去。

`verify_chain` 见洞即报断（FIX-C 的规则本意是"洞 == 有人删过行"），于是 PG 上一次普普通通的
事务回滚会留下一个**永久假告警**：审计链从此永远验不过，真出篡改时也没有可比对的基线。
同一笔实验里 logger 自己就点名了更坏的那一半 —— 写第 4 行时读不到尚未提交的 `seq=3`，
`prev_hash` 被写成空串并提交（`audit.chain` 的 WARNING 原文见 task-6b-report.md）。

改成行内计数器之后，`+1` 跟着事务走：回滚就把号退回去，两个引擎上"空洞 == 删除"都成立。
分配语句与并发侧的 `pg_advisory_xact_lock` 在 `app/services/chain_audit.next_event_seq()`。

**为什么 PG 侧还要把 seq 的默认值/序列摘掉**：留着 `nextval` 就等于留着一条会悄悄吃号的旁路
——任何不带 `seq` 的 INSERT（今天只有 `chain_audit` 这一个写入口，但库不是只有应用在写）
都会消费一个号并造出一个不是删除造成的洞。摘掉之后 `seq` 是普通 `INTEGER PRIMARY KEY`，
漏赋值直接撞 NOT NULL，是响亮的失败而不是静默的洞。

**为什么 SQLite 侧不动 DDL**：`INTEGER PRIMARY KEY AUTOINCREMENT` 在 SQLite 里没有
`ALTER ... DROP AUTOINCREMENT` 这条路，要去掉只能重建整张审计表；而 N74 已经实测
"任何被 dev 模式 `create_all` 碰过的 SQLite 库连 `alembic upgrade head` 都跑不动"
（`table audit_findings already exists`，exit 1）。在一次链号修复里夹带重建审计表是拿存量库
冒险，而且这条性质已经不需要它 —— AUTOINCREMENT 只在"INSERT 不带 seq"时才发号，
本修订之后 `chain_audit` 每行都显式带 seq，SQLite 的那个内部计数器不再参与分配。
两侧的形状差异由模型（PG 侧 `autoincrement=False`、表级 `sqlite_autoincrement=True`）
与 `alembic check` 在两个引擎上同时 exit 0 钉住。

**downgrade 只 drop 表**：不在降级里把 SERIAL/序列加回去。N12 / R2 记的就是"在
downgrade 里补建对象、下一次 upgrade 撞已存在"这一族；而 `upgrade head` 里 PG 那两步
（`DROP DEFAULT` / `DROP SEQUENCE IF EXISTS`）本来就是幂等的，`upgrade → downgrade -1 →
upgrade head` 重跑成立（实测见 task-6b-report.md 工作项 2）。
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa

from alembic import op

revision: str = "2026_10_20_audit_seq_allocation"
down_revision: Union[str, None] = "2026_10_20_bid_review_artifacts"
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
# 本修订不建索引，所以这里没有 `has_index()`（Phase 3 Task 1 修复轮 R11：版本文件里的
# 死代码会被 alembic 每条命令 import 一遍，不留）。
def has_table(bind: sa.engine.Connection, name: str) -> bool:
    return name in sa.inspect(bind).get_table_names()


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


_TABLE_NAME = "audit_seq_counter"


def _table_columns() -> list[sa.Column]:
    """本修订的列定义 —— 唯一一份（create_table 与补列共用，R8）。"""
    return [
        sa.Column("name", sa.String(length=32), nullable=False),
        # 没有 server_default：值只由 next_event_seq() 的 UPDATE … RETURNING 写，
        # 库里不该有第二个赋值来源（模型侧是 Python default=0，两边必须一致，
        # 否则 alembic check 会在这里长期报漂移）。
        sa.Column("value", sa.Integer(), nullable=False),
    ]


def upgrade() -> None:
    bind = op.get_bind()
    if not has_table(bind, _TABLE_NAME):
        op.create_table(
            _TABLE_NAME,
            *_table_columns(),
            sa.PrimaryKeyConstraint("name"),
        )
    # 全部 2 列都要在（R8：清单等于 create_table 会建出的列集）。
    ensure_columns(bind, _TABLE_NAME, _table_columns())

    # 把水位交给现有链：空表 → 0（第一条留痕拿到 seq=1）；有行 → MAX(seq)，
    # 于是升级前后的链号连续，不会有人被夹出一个洞，也不会把已经用过的号再发一遍。
    #
    # 播种也要守卫（N74 的第二半）：被 create_all 塑形过的库里这张表和 `audit_events`
    # 那一行都已经在了，主键是 name，再 INSERT 一次直接撞 `UNIQUE constraint failed`。
    # 所以"表已存在"不等于"这一步可以整段跳过"——要判的是**那一行在不在**。
    # 语句本身与无守卫版本逐字一致，守卫只决定它跑不跑。
    # 这条探测有常驻判据（Phase 3 Task 1 修复轮 R11）：
    # `tests/test_migration_idempotent_replay.py::test_forced_replay_after_head_actually_runs_revisions`
    # 先把库升到 head（那一行就此播下），再 `stamp --purge` 强制重跑尾部 4 条 ——
    # 删掉这句探测，重跑当场 `UNIQUE constraint failed: audit_seq_counter.name`。
    seeded = bind.execute(
        sa.text("SELECT 1 FROM audit_seq_counter WHERE name = 'audit_events'")
    ).scalar()
    if seeded is None:
        op.execute(
            sa.text(
                "INSERT INTO audit_seq_counter (name, value) "
                "SELECT 'audit_events', COALESCE(MAX(seq), 0) FROM audit_events"
            )
        )

    if bind.dialect.name == "postgresql":
        # 顺序要紧：先摘默认值，再 drop 序列。反过来会被依赖关系挡住
        # （SERIAL 的序列与列之间是 pg_depend 的 auto 依赖，默认值还指着它时 drop 不干净）。
        op.execute(sa.text("ALTER TABLE audit_events ALTER COLUMN seq DROP DEFAULT"))
        # pg_get_serial_sequence() 返回的是已经带引号、schema 限定的标识符本身
        # （6A 实测在这张表上给的是 `public.audit_events_seq_seq`），不是给人改写过的字符串，
        # 且取值来自目录表、不来自任何外部输入，所以这里直接当标识符拼进 DDL。
        seq_name = bind.execute(
            sa.text("SELECT pg_get_serial_sequence('audit_events', 'seq')")
        ).scalar()
        if seq_name:
            op.execute(sa.text(f"DROP SEQUENCE IF EXISTS {seq_name}"))
    # SQLite：什么都不做（理由见模块 docstring 里"为什么 SQLite 侧不动 DDL"那一段）。


def downgrade() -> None:
    # 只 drop 表（N12 / R2）。索引随表消失；序列/默认值不回补，理由见模块 docstring。
    # 守卫同样必要（N74）：库里没有这张表时 DROP TABLE 会直接炸，`downgrade base` 是本阶段判据。
    bind = op.get_bind()
    if has_table(bind, "audit_seq_counter"):
        op.drop_table("audit_seq_counter")
