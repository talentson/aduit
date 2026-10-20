import asyncio
import sys
from logging.config import fileConfig
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

# 关键：alembic 只能看到"已被 import 的"模型。此前这里只导入
# app.infrastructure.models，而 feedbacks / nps_surveys 两张表的模型定义在
# app/models/ 下（该目录曾被 .gitignore 的裸 `models/` 规则整个忽略过），
# 于是 autogenerate 与 baseline 都漏掉它们；`app/models/__init__.py` 又是空的，
# 单 `import app.models` 也注册不上，必须逐个模块导入。
# Phase 1 Task 3 的 audit_models（audit_findings）同理，必须在这里显式导入
# 才会进迁移元数据（R2）；Task 4 的 audit_events 在同一个模块里，一并被覆盖。
# Phase 2 Task 5A 的 bid_models（bid_review_artifacts）同理：不 import 就 autogenerate
# 不到这张表，`alembic check` 还会把"库里有、模型没有"当成反向漂移。
import app.infrastructure.audit_models  # noqa: F401  (audit_findings / audit_events)
import app.infrastructure.bid_models  # noqa: F401  (bid_review_artifacts)
import app.infrastructure.models  # noqa: F401  (users/projects/... 共 11 张表)
import app.models.feedback  # noqa: F401  (feedbacks)
import app.models.survey  # noqa: F401  (nps_surveys)
from alembic import context
from app.core.config import Settings
from app.infrastructure.database import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# 这 7 个索引由 2026_06_08_r171_postgres_perf / 2026_06_23_knowledge_title_idx
# 直接建在库上，模型里并没有声明（其中 trgm 是 PostgreSQL 专有的，SQLite 侧无法表达）。
# alembic 的比对规则是"库里有、模型没有 => 建议 drop"，于是 `alembic check` 永远报
# 7 处漂移、退出码非零，漂移门禁就等于没有。这里显式把它们登记为"由迁移管理"，
# 不再参与比对；新增此类索引时应同步维护本清单，或改为在模型里声明。
_MIGRATION_ONLY_INDEXES = {
    "idx_knowledge_items_title",
    "ix_knowledge_category_created",
    "ix_knowledge_title_trgm",
    "ix_projects_status_updated",
    "ix_reports_project_created",
    "ix_users_email",
    "ix_workpapers_project_status",
}


def _include_object(obj, name, type_, reflected, compare_to) -> bool:
    if type_ == "index" and (name or "") in _MIGRATION_ONLY_INDEXES:
        return False
    return True


def run_migrations_offline() -> None:
    url = Settings().database_url
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_object=_include_object,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    # 迁移串行化：生产 compose 同时起 api + celery-worker + celery-beat，
    # K8s 又是 replicas: 2，每个容器启动都跑一次 `alembic upgrade head`。
    # 没有锁时两个容器会并发执行同一批 DDL（重复建表/建索引、alembic_version
    # 写入交错）。用 PostgreSQL 会话级 advisory lock 串行化；SQLite 单文件库
    # 由 WAL + busy timeout 承担，且 docker-entrypoint 只在容器内跑一次。
    dialect = connection.dialect.name
    lock_key = 48271953
    if dialect == "postgresql":
        connection.exec_driver_sql(f"SELECT pg_advisory_lock({lock_key})")

    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        include_object=_include_object,
    )

    try:
        with context.begin_transaction():
            context.run_migrations()
    finally:
        if dialect == "postgresql":
            connection.exec_driver_sql(f"SELECT pg_advisory_unlock({lock_key})")


async def run_async_migrations() -> None:
    settings = Settings()
    connectable = create_async_engine(
        settings.database_url,
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
        # 必须显式 commit。SQLAlchemy 2.0 的 `Connection` 是 commit-as-you-go，
        # `async with connectable.connect()` 退出时把**没提交的事务回滚掉** —— 而 alembic 在
        # PostgreSQL 上是"transactional DDL"（日志里的 `Will assume transactional DDL`），
        # 于是整个 schema 连同 `alembic_version` 一起被回滚：命令 exit 0、七条修订逐条打印
        # `Running upgrade …`，而库里一张表都没有（实测：`information_schema.tables` = 0，
        # `select version_num from alembic_version` 报 relation does not exist）。
        # SQLite 侧看不出这个问题，因为 DDL 非事务（`Will assume non-transactional DDL`），
        # 回滚不掉已经建出来的表 —— 这就是"CI 里 postgres:16-alpine 写了却从未真跑过"的代价，
        # 也是本仓所有 PG 结论此前只能靠推理的原因（KNOWN_GAPS N12/N46）。
        await connection.commit()

    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
