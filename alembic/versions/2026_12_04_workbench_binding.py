"""workbench case binding, operation audit and idempotency records

Revision ID: 2026_12_04_workbench_binding
Revises: 2026_10_20_audit_seq_allocation
Create Date: 2026-12-04

新表同时支持 SQLite 与 PostgreSQL。所有建表/建索引/删表步骤都先检查目录，
使被 dev/test `create_all` 提前塑形过的库也能补跑本修订；不修改任何旧迁移。
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa

from alembic import context, op

revision: str = "2026_12_04_workbench_binding"
down_revision: Union[str, None] = "2026_10_20_audit_seq_allocation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BINDINGS = "workbench_case_bindings"
OPERATIONS = "workbench_case_operations"
IDEMPOTENCY = "workbench_case_idempotency"


def _has_table(bind: sa.engine.Connection, name: str) -> bool:
    return name in sa.inspect(bind).get_table_names()


def _has_index(bind: sa.engine.Connection, table: str, name: str) -> bool:
    if not _has_table(bind, table):
        return False
    return name in {index["name"] for index in sa.inspect(bind).get_indexes(table)}


def _ensure_table(
    bind: sa.engine.Connection, name: str, columns: list[sa.Column], *table_args, **kw
) -> None:
    if context.is_offline_mode():
        op.create_table(name, *columns, *table_args, **kw)
        return
    if not _has_table(bind, name):
        op.create_table(name, *columns, *table_args, **kw)
        return
    present = {column["name"] for column in sa.inspect(bind).get_columns(name)}
    for column in columns:
        if column.name not in present:
            op.add_column(name, column.copy())


def _ensure_index(bind: sa.engine.Connection, table: str, name: str, columns: list[str], unique: bool = False) -> None:
    if context.is_offline_mode() or not _has_index(bind, table, name):
        op.create_index(name, table, columns, unique=unique)


def _binding_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column("created_by", sa.String(36), nullable=False),
        sa.Column("root_key", sa.String(64), nullable=False),
        sa.Column("project_code", sa.String(64), nullable=False),
        sa.Column("relative_dir", sa.String(500), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    ]


def _operation_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("project_id", sa.String(36), nullable=True),
        sa.Column("actor", sa.String(36), nullable=False),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("result", sa.String(40), nullable=False),
        sa.Column("metadata_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    ]


def _idempotency_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("actor", sa.String(36), nullable=False),
        sa.Column("idempotency_key", sa.String(200), nullable=False),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("response_json", sa.Text(), nullable=True),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("project_id", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    ]


def upgrade() -> None:
    bind = op.get_bind()
    _ensure_table(
        bind,
        BINDINGS,
        _binding_columns(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("project_id", name="uq_workbench_bindings_project"),
        sa.UniqueConstraint("root_key", "project_code", name="uq_workbench_binding_root_code"),
        sa.UniqueConstraint("root_key", "relative_dir", name="uq_workbench_binding_root_dir"),
    )
    _ensure_table(
        bind,
        OPERATIONS,
        _operation_columns(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="SET NULL"),
    )
    _ensure_table(
        bind,
        IDEMPOTENCY,
        _idempotency_columns(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="SET NULL"),
        sa.UniqueConstraint(
            "actor", "idempotency_key", "action", name="uq_workbench_idempotency_actor_key_action",
        ),
    )

    for table, name, columns, unique in (
        (BINDINGS, "ix_workbench_case_bindings_created_by", ["created_by"], False),
        (OPERATIONS, "ix_workbench_case_operations_project_id", ["project_id"], False),
        (OPERATIONS, "ix_workbench_case_operations_actor", ["actor"], False),
        (OPERATIONS, "ix_workbench_case_operations_action", ["action"], False),
        (OPERATIONS, "ix_workbench_case_operations_created_at", ["created_at"], False),
        (OPERATIONS, "ix_workbench_case_operations_project_created", ["project_id", "created_at"], False),
        (IDEMPOTENCY, "ix_workbench_case_idempotency_project_action", ["project_id", "action"], False),
    ):
        _ensure_index(bind, table, name, columns, unique=unique)


def downgrade() -> None:
    if context.is_offline_mode():
        for table in (IDEMPOTENCY, OPERATIONS, BINDINGS):
            op.drop_table(table)
        return
    bind = op.get_bind()
    for table in (IDEMPOTENCY, OPERATIONS, BINDINGS):
        if _has_table(bind, table):
            op.drop_table(table)
