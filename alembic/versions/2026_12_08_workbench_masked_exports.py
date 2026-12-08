"""workbench masked export batches

Revision ID: 2026_12_08_masked_exports
Revises: 2026_12_04_workbench_binding
Create Date: 2026-12-08

SQLite/PostgreSQL compatible; existing dev/test create_all-shaped databases are
completed in place without touching earlier migrations.
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa

from alembic import context, op

revision: str = "2026_12_08_masked_exports"
down_revision: Union[str, None] = "2026_12_04_workbench_binding"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "workbench_masked_exports"


def _columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column("created_by", sa.String(36), nullable=False),
        sa.Column("source_path", sa.String(500), nullable=False),
        sa.Column("source_sha256", sa.String(64), nullable=False),
        sa.Column("source_size", sa.Integer(), nullable=False),
        sa.Column("output_path", sa.String(500), nullable=False),
        sa.Column("output_sha256", sa.String(64), nullable=False),
        sa.Column("output_size", sa.Integer(), nullable=False),
        sa.Column("media_type", sa.String(100), nullable=False),
        sa.Column("rule_version", sa.String(40), nullable=False),
        sa.Column("replacement_json", sa.Text(), nullable=False),
        sa.Column("warning_codes_json", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("reviewed_by", sa.String(36), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.Column("downloaded_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    ]


def upgrade() -> None:
    bind = op.get_bind()
    if context.is_offline_mode():
        op.create_table(
            TABLE,
            *_columns(),
            sa.PrimaryKeyConstraint("id"),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
            sa.UniqueConstraint("output_path", name="uq_workbench_masked_exports_output"),
        )
        for name, columns in (
            ("ix_workbench_masked_exports_project_id", ["project_id"]),
            ("ix_workbench_masked_exports_created_by", ["created_by"]),
            ("ix_workbench_masked_exports_status", ["status"]),
            ("ix_workbench_masked_exports_project_created", ["project_id", "created_at"]),
        ):
            op.create_index(name, TABLE, columns, unique=False)
        return

    inspector = sa.inspect(bind)
    if TABLE not in inspector.get_table_names():
        op.create_table(
            TABLE,
            *_columns(),
            sa.PrimaryKeyConstraint("id"),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
            sa.UniqueConstraint("output_path", name="uq_workbench_masked_exports_output"),
        )
    else:
        present = {column["name"] for column in inspector.get_columns(TABLE)}
        for column in _columns():
            if column.name not in present:
                op.add_column(TABLE, column.copy())

    indexes = {
        "ix_workbench_masked_exports_project_id": (["project_id"], False),
        "ix_workbench_masked_exports_created_by": (["created_by"], False),
        "ix_workbench_masked_exports_status": (["status"], False),
        "ix_workbench_masked_exports_project_created": (["project_id", "created_at"], False),
    }
    existing = {index["name"] for index in sa.inspect(bind).get_indexes(TABLE)}
    for name, (columns, unique) in indexes.items():
        if name not in existing:
            op.create_index(name, TABLE, columns, unique=unique)


def downgrade() -> None:
    if context.is_offline_mode():
        op.drop_table(TABLE)
        return
    bind = op.get_bind()
    if TABLE in sa.inspect(bind).get_table_names():
        op.drop_table(TABLE)
