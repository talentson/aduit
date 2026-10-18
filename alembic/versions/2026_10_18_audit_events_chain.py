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

downgrade 只 drop_table：索引随表一起消失（SQLite 与 PostgreSQL 都是这个行为），
"先 drop_index 再 drop_table"会在索引已不存在时抛 `no such index: ...` —— 本项目
在 baseline 迁移上就被这条坑过（R2 / N12 记录，Task 3 的修订同样如此）。
"""
from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa

from alembic import op

revision: str = "2026_10_18_audit_events_chain"
down_revision: Union[str, None] = "2026_10_18_audit_trust_tables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "audit_events",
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
        sa.PrimaryKeyConstraint("seq"),
    )
    op.create_index(op.f("ix_audit_events_action"), "audit_events", ["action"], unique=False)
    op.create_index(op.f("ix_audit_events_ts"), "audit_events", ["ts"], unique=False)
    op.create_index(op.f("ix_audit_events_user_id"), "audit_events", ["user_id"], unique=False)


def downgrade() -> None:
    # 只 drop_table：索引随表一起删除，逐条 drop_index 会抛 no such index（见 docstring）。
    op.drop_table("audit_events")
