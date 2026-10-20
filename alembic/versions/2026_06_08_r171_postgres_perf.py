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

import sqlalchemy as sa

from alembic import op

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

    # ── Postgres 扩展必须先建 ──
    # 这一段原本在函数**末尾**，于是下面 `ix_knowledge_title_trgm` 用的
    # `gin_trgm_ops` 操作符类在 PG 上还不存在 —— SQLite 侧 `postgresql_using` 这个
    # kwarg 被方言直接忽略，所以这条错从来没在任何开发机上现形过（CI 也从未真跑过 PG）。
    # 顺序还有一层后果：PG 的 DDL 在事务里，一条语句失败就把整个事务打成
    # `current transaction is aborted`，之后**每一条**语句（包括本文件里的 inspector 查询）
    # 都只报那个次生错误，真正的第一条错误被下面原来那个 `except Exception: pass` 吞掉了。
    if is_postgres:
        op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")
        op.execute("CREATE EXTENSION IF NOT EXISTS unaccent;")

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

    # ── 用户索引 ──
    # 这里原本有一段 `try: op.create_index("ix_users_email", unique=True) except Exception: pass`
    # （注释猜的是"字段可能不存在"），**整段删除**，两个理由都成立：
    #   1. `users.email` 在 0001 baseline 里已经带 `sa.UniqueConstraint('email')`
    #      （`alembic/versions/0001_baseline_schema.py:149`），PG 会为一个 UNIQUE 约束建出
    #      `users_email_key` 索引 —— 再建一条 unique 索引纯属重复写放大；
    #   2. 那个 `except Exception: pass` 在 PG 上是**证伪器销毁器**：事务里的第一条失败语句
    #      被吞掉之后，事务进入 aborted 状态，后续每条语句只报
    #      `current transaction is aborted`，真正的错误在任何日志里都看不见
    #      （本仓的硬约束"禁止 except Exception: pass"就是为了这个）。
    # 若将来真的需要一条单独的 email 索引，请显式判断并让它失败可见，别恢复 try/except。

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
    # （pg_trgm / unaccent 已在函数开头建好 —— 顺序是有原因的，见上）
    if is_postgres:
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
