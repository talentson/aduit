"""add soft delete support columns to key models

Revision ID: 002_soft_delete
Revises: 001_perf_indexes
Create Date: 2026-05-31 13:00:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = "002_soft_delete"
down_revision = "001_perf_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("audit_projects", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("documents", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("evidences", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("audit_reports", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("knowledge_items", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("operation_records", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("bid_review_records", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("rectification_tasks", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_audit_projects_deleted_at", "audit_projects", ["deleted_at"])
    op.create_index("ix_documents_deleted_at", "documents", ["deleted_at"])
    op.create_index("ix_evidences_deleted_at", "evidences", ["deleted_at"])
    op.create_index("ix_audit_reports_deleted_at", "audit_reports", ["deleted_at"])


def downgrade() -> None:
    op.drop_index("ix_audit_reports_deleted_at", table_name="audit_reports")
    op.drop_index("ix_evidences_deleted_at", table_name="evidences")
    op.drop_index("ix_documents_deleted_at", table_name="documents")
    op.drop_index("ix_audit_projects_deleted_at", table_name="audit_projects")
    op.drop_column("rectification_tasks", "deleted_at")
    op.drop_column("bid_review_records", "deleted_at")
    op.drop_column("operation_records", "deleted_at")
    op.drop_column("knowledge_items", "deleted_at")
    op.drop_column("audit_reports", "deleted_at")
    op.drop_column("evidences", "deleted_at")
    op.drop_column("documents", "deleted_at")
    op.drop_column("audit_projects", "deleted_at")
