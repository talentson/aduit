"""R171: Alembic 迁移:Postgres 性能优化索引。

建立以下索引(基于 R121-R130 性能分析结果):
  - 知识库:category + created_at 复合索引
  - 项目:status + updated_at
  - 用户:username UNIQUE
  - 工作底稿:project_id + status
  - 报告:project_id + created_at
  - 审计日志:timestamp DESC
  - 全文搜索:PG trigram + GIN
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "2026_06_08_r171_postgres_perf"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    # ── 知识库索引 ──
    op.create_index(
        "ix_knowledge_category_created",
        "knowledge_items",
        ["category", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_knowledge_title_trgm",
        "knowledge_items",
        ["title"],
        unique=False,
        postgresql_using="gin",
        postgresql_ops={"title": "gin_trgm_ops"},
    )

    # ── 项目索引 ──
    op.create_index(
        "ix_projects_status_updated",
        "audit_projects",
        ["status", "updated_at"],
        unique=False,
    )

    # ── 用户索引(UNIQUE 已在模型中)──
    # username 已是 UNIQUE;补充 email 索引
    try:
        op.create_index(
            "ix_users_email",
            "users",
            ["email"],
            unique=True,
        )
    except Exception:
        pass  # 字段可能不存在

    # ── 工作底稿索引 ──
    op.create_index(
        "ix_workpapers_project_status",
        "work_papers",
        ["project_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_workpapers_assignee",
        "work_papers",
        ["assignee_id"],
        unique=False,
    )

    # ── 报告索引 ──
    op.create_index(
        "ix_reports_project_created",
        "reports",
        ["project_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_reports_status",
        "reports",
        ["status"],
        unique=False,
    )

    # ── 审计日志索引(时序数据,DESC 优化)──
    op.create_index(
        "ix_audit_log_timestamp_desc",
        "audit_logs",
        [sa.text("timestamp DESC")],
        unique=False,
    )
    op.create_index(
        "ix_audit_log_user_action",
        "audit_logs",
        ["user_id", "action"],
        unique=False,
    )

    # ── Postgres 全文搜索配置 ──
    if is_postgres:
        op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")
        op.execute("CREATE EXTENSION IF NOT EXISTS unaccent;")
        op.execute("""
            ALTER TABLE knowledge_items
            ADD COLUMN IF NOT EXISTS search_vector tsvector
            GENERATED ALWAYS AS (
                setweight(to_tsvector('simple', coalesce(title, '')), 'A') ||
                setweight(to_tsvector('simple', coalesce(content, '')), 'B')
            ) STORED;
        """)
        op.execute("""
            CREATE INDEX IF NOT EXISTS ix_knowledge_search_vector
            ON knowledge_items USING gin(search_vector);
        """)

    # ── 分析统计表(物化视图替代方案)──
    if is_postgres:
        op.execute("""
            CREATE TABLE IF NOT EXISTS query_stats (
                id BIGSERIAL PRIMARY KEY,
                query_hash VARCHAR(64) NOT NULL,
                query_text TEXT,
                category VARCHAR(64),
                latency_ms REAL,
                result_count INTEGER,
                user_id VARCHAR(64),
                created_at TIMESTAMPTZ DEFAULT NOW()
            );
        """)
        op.execute("""
            CREATE INDEX IF NOT EXISTS ix_query_stats_created
            ON query_stats (created_at DESC);
        """)


def downgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"
    # 索引
    op.drop_index("ix_knowledge_category_created", "knowledge_items")
    op.drop_index("ix_knowledge_title_trgm", "knowledge_items")
    op.drop_index("ix_projects_status_updated", "audit_projects")
    op.drop_index("ix_workpapers_project_status", "work_papers")
    op.drop_index("ix_workpapers_assignee", "work_papers")
    op.drop_index("ix_reports_project_created", "reports")
    op.drop_index("ix_reports_status", "reports")
    op.drop_index("ix_audit_log_timestamp_desc", "audit_logs")
    op.drop_index("ix_audit_log_user_action", "audit_logs")
    if is_postgres:
        op.execute("DROP INDEX IF EXISTS ix_knowledge_search_vector;")
        op.execute("ALTER TABLE knowledge_items DROP COLUMN IF EXISTS search_vector;")
        op.execute("DROP TABLE IF EXISTS query_stats;")
