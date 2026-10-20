"""bid review artifacts：新建 bid_review_artifacts（招投标审查过程产物表）

Revision ID: 2026_10_20_bid_review_artifacts
Revises: 2026_10_18_audit_events_chain
Create Date: 2026-10-20

Phase 2 Task 5（终结"交付物随进程消失"，docs/KNOWN_GAPS.md 的内存态那一行）。
`app/api/bid_review.py` 里今天还活着 5 个模块级 dict —— `_compliance_results:121`、
`_full_review_records:122`、`_reports:958`、`_batch_results:1066`、`_bid_documents:1067`，
全部无上限增长、全部重启即丢；其中 `_reports` 是**交付物**（`:1045-1051` 当"审查报告.txt"
发给用户）。Phase 1 只迁走了 3 个 dict（`audit_findings` / `audit_events` 那两批），本表是剩下
这 5 个的落点。模型在 `app/infrastructure/bid_models.py`，唯一读写口是
`app/services/bid_artifact_service.py`。

为什么不塞进 `audit_findings`：那表的 `severity` / `reviewed` 是报告发布门禁的判据
（`app/services/report_gate.py`），把"审查报告.txt 的正文"写成一条结论行会让门禁统计凭空多出
条目；结论按 `project_id` 查，产物按 `kind + ref_id` 这个**对外句柄**查，所以句柄在这里有自己
的复合唯一索引；生命周期也不同 —— 产物会被同一句柄反复重写（upsert 是正常路径），结论行是不可变证据。

两个索引都由本修订**显式** `create_index` 建出来（列上没有 `index=True`，所以 autogenerate 不会
把它们塞进 CREATE TABLE），但 `downgrade()` 仍只 `drop_table`：SQLite 与 PostgreSQL 都是"索引随表
一起消失"，先 `drop_index` 再 `drop_table` 是多余的第二次删除 —— 本项目在 baseline 迁移上就被这条
坑过（N12 / R2 的记录，Phase 1 Task 3、Task 4 的两版修订同样只 drop_table）。

本修订尚未发布、无远端、`data/audit.db` 里还没有这张表，所以它是就地新增而不是给旧迁移打补丁。
"""
from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa

from alembic import op

revision: str = "2026_10_20_bid_review_artifacts"
down_revision: Union[str, None] = "2026_10_18_audit_events_chain"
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
    if not has_table(bind, "bid_review_artifacts"):
        op.create_table(
            "bid_review_artifacts",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("kind", sa.String(length=24), nullable=False),
            sa.Column("ref_id", sa.String(length=64), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=True),
            sa.Column("project_name", sa.String(length=200), nullable=False),
            sa.Column("title", sa.String(length=300), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False),
            sa.Column("payload_json", sa.Text(), nullable=False),
            sa.Column("created_by", sa.String(length=36), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
    # kind + ref_id 是对外句柄，缺这两列等于产物读不回来；其余是 upsert 与列表页要的。
    require_columns(
        bind,
        "bid_review_artifacts",
        ("kind", "ref_id", "project_id", "status", "payload_json", "created_at"),
    )
    if not has_index(bind, "bid_review_artifacts", "ix_artifacts_kind_ref"):
        op.create_index(
            "ix_artifacts_kind_ref", "bid_review_artifacts", ["kind", "ref_id"], unique=True
        )
    if not has_index(bind, "bid_review_artifacts", "ix_artifacts_project_kind"):
        op.create_index(
            "ix_artifacts_project_kind",
            "bid_review_artifacts",
            ["project_id", "kind"],
            unique=False,
        )


def downgrade() -> None:
    # 只 drop_table：两个索引随表一起消失（见 docstring，N12 / R2 的教训）。
    # 守卫同样必要（N74）：`downgrade base` 是本阶段判据，库里没这张表时不能炸在 DROP TABLE 上。
    bind = op.get_bind()
    if has_table(bind, "bid_review_artifacts"):
        op.drop_table("bid_review_artifacts")
