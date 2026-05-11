"""add index_status and last_indexed_at to knowledge_items

Revision ID: a1b2c3d4e5f6
Revises: 63b670db26f1
Create Date: 2026-04-14 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = '63b670db26f1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add index_status column with default value
    op.add_column('knowledge_items', sa.Column('index_status', sa.String(20), server_default='INDEXED', nullable=False))
    # Add last_indexed_at column (nullable)
    op.add_column('knowledge_items', sa.Column('last_indexed_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('knowledge_items', 'last_indexed_at')
    op.drop_column('knowledge_items', 'index_status')
