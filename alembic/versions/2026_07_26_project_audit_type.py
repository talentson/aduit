"""add audit project type & planning columns to projects

Revision ID: 2026_07_26_project_audit_type
Revises: 2026_06_23_knowledge_title_idx
Create Date: 2026-07-26

新增审计项目"类型自动识别 + 标准资料/成果目录规划"所需字段:
  - audit_type   审计项目类型
  - audit_object 被审计单位/对象
  - audit_period 审计期间
  - audit_scope  审计范围
  - folder_plan  JSON 格式的标准资料/成果目录规划

对 SQLite ADD COLUMN 做幂等处理（列已存在则跳过）。
"""
import sqlalchemy as sa

from alembic import op

revision = "2026_07_26_project_audit_type"
down_revision = "2026_06_23_knowledge_title_idx"
branch_labels = None
depends_on = None

_NEW_COLUMNS = [
    ("audit_type", sa.String(50), "VARCHAR(50)"),
    ("audit_object", sa.Text(), "TEXT"),
    ("audit_period", sa.String(100), "VARCHAR(100)"),
    ("audit_scope", sa.Text(), "TEXT"),
    ("folder_plan", sa.Text(), "TEXT"),
]


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name
    if dialect == "sqlite":
        # SQLite 不支持 IF NOT EXISTS，逐列探测后 ADD
        from sqlalchemy import text

        existing = {
            r[1]
            for r in bind.execute(text("PRAGMA table_info(projects)")).fetchall()
        }
        for name, _pg, sqlite_type in _NEW_COLUMNS:
            if name in existing:
                continue
            op.execute(text(f"ALTER TABLE projects ADD COLUMN {name} {sqlite_type}"))
    else:
        for name, col_type, _sqlite in _NEW_COLUMNS:
            op.add_column("projects", sa.Column(name, col_type), if_not_exists=True)


def downgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name
    if dialect == "sqlite":
        from sqlalchemy import text

        for name, _pg, _sqlite in _NEW_COLUMNS:
            try:
                op.execute(text(f"ALTER TABLE projects DROP COLUMN {name}"))
            except Exception:
                # 旧版 SQLite 不支持 DROP COLUMN，忽略
                pass
    else:
        for name, _pg, _sqlite in _NEW_COLUMNS:
            op.drop_column("projects", name, if_exists=True)
