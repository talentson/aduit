"""add performance indexes for query optimization

Revision ID: 001_perf_indexes
Revises: 
Create Date: 2026-05-31 12:00:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = "001_perf_indexes"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # audit_projects indexes
    op.create_index("ix_audit_projects_created_by", "audit_projects", ["created_by"], unique=False)
    op.create_index("ix_audit_projects_status", "audit_projects", ["status"], unique=False)
    op.create_index("ix_audit_projects_created_at_desc", "audit_projects", [sa.text("created_at DESC")], unique=False)

    # documents indexes
    op.create_index("ix_documents_project_id", "documents", ["project_id"], unique=False)
    op.create_index("ix_documents_status", "documents", ["status"], unique=False)
    op.create_index("ix_documents_created_at_desc", "documents", [sa.text("created_at DESC")], unique=False)
    op.create_index("ix_documents_created_by", "documents", ["created_by"], unique=False)

    # evidences indexes
    op.create_index("ix_evidences_project_id", "evidences", ["project_id"], unique=False)
    op.create_index("ix_evidences_status", "evidences", ["status"], unique=False)
    op.create_index("ix_evidences_created_at_desc", "evidences", [sa.text("created_at DESC")], unique=False)
    op.create_index("ix_evidences_created_by", "evidences", ["created_by"], unique=False)

    # audit_reports indexes
    op.create_index("ix_audit_reports_project_id", "audit_reports", ["project_id"], unique=False)
    op.create_index("ix_audit_reports_status", "audit_reports", ["status"], unique=False)
    op.create_index("ix_audit_reports_created_at_desc", "audit_reports", [sa.text("created_at DESC")], unique=False)

    # bid_review_records indexes
    op.create_index("ix_bid_review_records_record_type", "bid_review_records", ["record_type"], unique=False)
    op.create_index("ix_bid_review_records_status", "bid_review_records", ["status"], unique=False)
    op.create_index("ix_bid_review_records_created_at_desc", "bid_review_records", [sa.text("created_at DESC")], unique=False)

    # knowledge_items indexes
    op.create_index("ix_knowledge_items_category", "knowledge_items", ["category"], unique=False)
    op.create_index("ix_knowledge_items_created_at_desc", "knowledge_items", [sa.text("created_at DESC")], unique=False)

    # rectification_records indexes (rectification_tasks table)
    op.create_index("ix_rectification_tasks_assigned_to", "rectification_tasks", ["assigned_to"], unique=False)
    op.create_index("ix_rectification_tasks_status", "rectification_tasks", ["status"], unique=False)
    op.create_index("ix_rectification_tasks_deadline", "rectification_tasks", ["deadline"], unique=False)

    # operation_records indexes
    op.create_index("ix_operation_records_record_type", "operation_records", ["record_type"], unique=False)
    op.create_index("ix_operation_records_status", "operation_records", ["status"], unique=False)
    op.create_index("ix_operation_records_created_at_desc", "operation_records", [sa.text("created_at DESC")], unique=False)


def downgrade() -> None:
    # operation_records
    op.drop_index("ix_operation_records_created_at_desc", table_name="operation_records")
    op.drop_index("ix_operation_records_status", table_name="operation_records")
    op.drop_index("ix_operation_records_record_type", table_name="operation_records")

    # rectification_records
    op.drop_index("ix_rectification_tasks_deadline", table_name="rectification_tasks")
    op.drop_index("ix_rectification_tasks_status", table_name="rectification_tasks")
    op.drop_index("ix_rectification_tasks_assigned_to", table_name="rectification_tasks")

    # knowledge_items
    op.drop_index("ix_knowledge_items_created_at_desc", table_name="knowledge_items")
    op.drop_index("ix_knowledge_items_category", table_name="knowledge_items")

    # bid_review_records
    op.drop_index("ix_bid_review_records_created_at_desc", table_name="bid_review_records")
    op.drop_index("ix_bid_review_records_status", table_name="bid_review_records")
    op.drop_index("ix_bid_review_records_record_type", table_name="bid_review_records")

    # audit_reports
    op.drop_index("ix_audit_reports_created_at_desc", table_name="audit_reports")
    op.drop_index("ix_audit_reports_status", table_name="audit_reports")
    op.drop_index("ix_audit_reports_project_id", table_name="audit_reports")

    # evidences
    op.drop_index("ix_evidences_created_by", table_name="evidences")
    op.drop_index("ix_evidences_created_at_desc", table_name="evidences")
    op.drop_index("ix_evidences_status", table_name="evidences")
    op.drop_index("ix_evidences_project_id", table_name="evidences")

    # documents
    op.drop_index("ix_documents_created_by", table_name="documents")
    op.drop_index("ix_documents_created_at_desc", table_name="documents")
    op.drop_index("ix_documents_status", table_name="documents")
    op.drop_index("ix_documents_project_id", table_name="documents")

    # audit_projects
    op.drop_index("ix_audit_projects_created_at_desc", table_name="audit_projects")
    op.drop_index("ix_audit_projects_status", table_name="audit_projects")
    op.drop_index("ix_audit_projects_created_by", table_name="audit_projects")
