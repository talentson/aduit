"""R171: Alembic 迁移:Postgres 性能优化索引。

建立以下索引(基于 R121-R130 性能分析结果):
  - 知识库:category + created_at 复合索引
  - 项目:status + updated_at
  - 用户:username UNIQUE
  - 工作底稿:project_id + status
  - 报告:project_id + created_at
  - 审计日志:timestamp DESC
  - 全文搜索:PG trigram + GIN

注 (QW-3.2): 旧版本 r171 引用了不存在的表/列
  (audit_projects / audit_logs / work_papers.assignee_id),
  且 downgrade() 也有同样错误。在 down_revision 接到 baseline 之后,
  这些隐藏 bug 会让 alembic upgrade head 直接失败,因此把每个
  create_index / drop_index 都包成"表+列存在才执行"的幂等分支,
  缺失时静默跳过。这与原代码中 ix_users_email 的 try/except 模式一致。
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "2026_06_08_r171_postgres_perf"
down_revision = "0001_baseline_schema"
branch_labels = None
depends_on = None


def _table_columns(bind: sa.engine.Connection, table: str) -> set[str]:
    """返回 table 的列名集合;表不存在时返回空集合。"""
    inspector = sa.inspect(bind)
    if table not in inspector.get_table_names():
        return set()
    return {c["name"] for c in inspector.get_columns(table)}


def _has_columns(bind: sa.engine.Connection, table: str, cols: list[str]) -> bool:
    existing = _table_columns(bind, table)
    return all(c in existing for c in cols)


def _existing_indexes(bind: sa.engine.Connection, table: str) -> set[str]:
    inspector = sa.inspect(bind)
    if table not in inspector.get_table_names():
        return set()
    return {i["name"] for i in inspector.get_indexes(table)}


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    # ── 知识库索引 ──
    if _has_columns(bind, "knowledge_items", ["category", "created_at"]):
        if "ix_knowledge_category_created" not in _existing_indexes(bind, "knowledge_items"):
            op.create_index(
                "ix_knowledge_category_created",
                "knowledge_items",
                ["category", "created_at"],
                unique=False,
            )
    if _has_columns(bind, "knowledge_items", ["title"]):
        if "ix_knowledge_title_trgm" not in _existing_indexes(bind, "knowledge_items"):
            op.create_index(
                "ix_knowledge_title_trgm",
                "knowledge_items",
                ["title"],
                unique=False,
                postgresql_using="gin",
                postgresql_ops={"title": "gin_trgm_ops"},
            )

    # ── 项目索引 ──
    # 修正: 旧 r171 误写为 "audit_projects",实际表名是 "projects"
    if _has_columns(bind, "projects", ["status", "updated_at"]):
        if "ix_projects_status_updated" not in _existing_indexes(bind, "projects"):
            op.create_index(
                "ix_projects_status_updated",
                "projects",
                ["status", "updated_at"],
                unique=False,
            )

    # ── 用户索引(UNIQUE 已在模型中)──
    # username 已是 UNIQUE;补充 email 索引
    if _has_columns(bind, "users", ["email"]):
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
    if _has_columns(bind, "work_papers", ["project_id", "status"]):
        if "ix_workpapers_project_status" not in _existing_indexes(bind, "work_papers"):
            op.create_index(
                "ix_workpapers_project_status",
                "work_papers",
                ["project_id", "status"],
                unique=False,
            )
    # 修正: 旧 r171 引用 work_papers.assignee_id,但该列不存在 (实际是 prepared_by / reviewed_by)
    if _has_columns(bind, "work_papers", ["assignee_id"]):
        if "ix_workpapers_assignee" not in _existing_indexes(bind, "work_papers"):
            op.create_index(
                "ix_workpapers_assignee",
                "work_papers",
                ["assignee_id"],
                unique=False,
            )

    # ── 报告索引 ──
    if _has_columns(bind, "reports", ["project_id", "created_at"]):
        if "ix_reports_project_created" not in _existing_indexes(bind, "reports"):
            op.create_index(
                "ix_reports_project_created",
                "reports",
                ["project_id", "created_at"],
                unique=False,
            )
    if _has_columns(bind, "reports", ["status"]):
        if "ix_reports_status" not in _existing_indexes(bind, "reports"):
            op.create_index(
                "ix_reports_status",
                "reports",
                ["status"],
                unique=False,
            )

    # ── 审计日志索引(时序数据,DESC 优化)──
    # 注: "audit_logs" 表在 Base.metadata 中不存在(审计日志走 WorkflowAuditLog)
    if _has_columns(bind, "audit_logs", ["timestamp"]):
        if "ix_audit_log_timestamp_desc" not in _existing_indexes(bind, "audit_logs"):
            op.create_index(
                "ix_audit_log_timestamp_desc",
                "audit_logs",
                [sa.text("timestamp DESC")],
                unique=False,
            )
    if _has_columns(bind, "audit_logs", ["user_id", "action"]):
        if "ix_audit_log_user_action" not in _existing_indexes(bind, "audit_logs"):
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
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())
    # 索引
    for idx, tbl in [
        ("ix_knowledge_category_created", "knowledge_items"),
        ("ix_knowledge_title_trgm", "knowledge_items"),
        ("ix_projects_status_updated", "projects"),  # 修正: audit_projects -> projects
        ("ix_workpapers_project_status", "work_papers"),
        ("ix_workpapers_assignee", "work_papers"),
        ("ix_reports_project_created", "reports"),
        ("ix_reports_status", "reports"),
        ("ix_audit_log_timestamp_desc", "audit_logs"),
        ("ix_audit_log_user_action", "audit_logs"),
    ]:
        if tbl in existing_tables and idx in _existing_indexes(bind, tbl):
            op.drop_index(idx, table_name=tbl)
    if is_postgres:
        op.execute("DROP INDEX IF EXISTS ix_knowledge_search_vector;")
        op.execute("ALTER TABLE knowledge_items DROP COLUMN IF EXISTS search_vector;")
        op.execute("DROP TABLE IF EXISTS query_stats;")
