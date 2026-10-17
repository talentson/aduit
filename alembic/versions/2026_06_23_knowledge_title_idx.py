"""add title index for KnowledgeItem

Revision ID: 2026_06_23_knowledge_title_idx
Revises: 2026_06_08_r171_postgres_perf
Create Date: 2026-06-23
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "2026_06_23_knowledge_title_idx"
down_revision = "2026_06_08_r171_postgres_perf"
branch_labels = None
depends_on = None


def _table_columns(bind: sa.engine.Connection, table: str) -> set[str]:
    """返回 table 的列名集合;表不存在时返回空集合。"""
    inspector = sa.inspect(bind)
    if table not in inspector.get_table_names():
        return set()
    return {c["name"] for c in inspector.get_columns(table)}


def _existing_indexes(bind: sa.engine.Connection, table: str) -> set[str]:
    inspector = sa.inspect(bind)
    if table not in inspector.get_table_names():
        return set()
    return {i["name"] for i in inspector.get_indexes(table)}


def upgrade() -> None:
    bind = op.get_bind()
    
    # 为 knowledge_items.title 添加 B-tree 索引
    if _table_columns(bind, "knowledge_items") and "title" in _table_columns(bind, "knowledge_items"):
        if "idx_knowledge_items_title" not in _existing_indexes(bind, "knowledge_items"):
            op.create_index(
                "idx_knowledge_items_title",
                "knowledge_items",
                ["title"],
                unique=False,
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    
    if "knowledge_items" in inspector.get_table_names():
        if "idx_knowledge_items_title" in _existing_indexes(bind, "knowledge_items"):
            op.drop_index("idx_knowledge_items_title", table_name="knowledge_items")
