"""baseline schema baseline

Revision ID: 0001_baseline_schema
Revises:
Create Date: 2026-06-17
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_baseline_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """空 baseline：所有表结构已由 Database.init().create_all() 在 R0 创建。

    此 migration 仅作 alembic 起点,确保后续演进的 down_revision 链路完整。
    生产部署必须先执行 `alembic upgrade head` 再启动应用。
    """
    pass


def downgrade() -> None:
    pass
