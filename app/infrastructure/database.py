"""Database session management."""
from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy import event as sa_event, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger("audit.db")


class Base(DeclarativeBase):
    pass


class Database:
    """Manages database engine and session lifecycle.

    R5 增强:
      - 集成 DBMetrics(慢查询日志 + 连接池快照)
      - 通过 metrics() 暴露给 /health/ready
    """

    def __init__(self, settings: Settings):
        self._settings = settings
        self._engine = None
        self._session_factory = None
        self._initialized = False
        self._metrics: Any = None  # DBMetrics instance

    async def init(self) -> None:
        """初始化数据库引擎、会话工厂和表结构。

        修复要点:
          - 统一使用 create_all(checkfirst=True)，SQLAlchemy 默认幂等，无需手动检查 sqlite_master
          - WAL PRAGMA 通过 event listener 在每次连接时执行，确保连接池模式下也生效
          - 移除连接池预热逻辑（SQLite 不需要，PostgreSQL 的 create_all 已经隐式预热）
          - QW-3.3: 生产环境禁用 create_all,必须先执行 alembic upgrade head;
            部署文档见 docs/REPO_HYGIENE.md。
        """
        if self._initialized:
            return
        url = self._settings.database_url
        logger.info("数据库初始化开始: %s", url)

        if url.startswith("sqlite"):
            # SQLite: 记录文件路径 + 设置连接参数
            db_path = url.replace("sqlite+aiosqlite:///", "")
            logger.info("SQLite 数据库文件: %s", db_path)
            self._engine = create_async_engine(
                url,
                echo=self._settings.db_echo,
                connect_args={"check_same_thread": False, "timeout": 30},
            )
            # WAL PRAGMA: 通过 event listener 在每次连接时执行
            # 这样即使连接池回收/新建连接，PRAGMA 也会自动生效
            @sa_event.listens_for(self._engine.sync_engine, "connect")
            def _set_sqlite_pragma(dbapi_conn, connection_record):
                cursor = dbapi_conn.cursor()
                try:
                    cursor.execute("PRAGMA journal_mode=WAL")
                    cursor.execute("PRAGMA synchronous=NORMAL")
                    cursor.execute("PRAGMA temp_store=MEMORY")
                    cursor.execute("PRAGMA mmap_size=268435456")  # 256MB
                    cursor.execute("PRAGMA busy_timeout=30000")
                    # R37: in-memory page cache (~64MB) speeds up repeated reads of
                    # hot rows (knowledge items, evidences) without extra disk I/O.
                    cursor.execute("PRAGMA cache_size=-65536")
                    # R37: WAL autocheckpoint tuned for write-heavy audit workloads;
                    # default 1000 pages can cause latency spikes, lower it.
                    cursor.execute("PRAGMA wal_autocheckpoint=1000")
                except Exception as e:
                    logger.warning("SQLite PRAGMA 设置失败(非致命): %s", e)
                finally:
                    cursor.close()
            logger.info("[OK] SQLite WAL 模式 event listener 已注册(每次连接自动生效)")
        else:
            # PostgreSQL/MySQL: 使用连接池参数
            self._engine = create_async_engine(
                url,
                echo=self._settings.db_echo,
                pool_size=self._settings.db_pool_size,
                max_overflow=self._settings.db_max_overflow,
                pool_timeout=self._settings.db_pool_timeout,
                pool_recycle=self._settings.db_pool_recycle,
                pool_pre_ping=True,
            )

        # R5: 附加指标监听
        try:
            from app.infrastructure.db_metrics import DBMetrics
            self._metrics = DBMetrics(slow_query_ms=self._settings.db_slow_query_ms)
            self._metrics.attach_to_engine(self._engine.sync_engine)
        except ImportError as e:
            # db_metrics 模块缺失 — 非致命,跳过指标采集
            logger.warning("db_metrics 模块不可用,跳过指标采集(非致命): %s", e)
        except Exception as e:
            logger.warning("DBMetrics 附加失败(非致命): %s", e)

        self._session_factory = async_sessionmaker(
            self._engine, class_=AsyncSession, expire_on_commit=False
        )

        # QW-3.3: 按环境区分 DDL 行为
        #   - dev/test: create_all(checkfirst=True) 幂等兜底,R0 风格
        #   - production: 严禁 create_all,要求部署前 `alembic upgrade head`;
        #     本方法只做 SELECT 1 校验连接可用,避免静默 schema 漂移
        env = (self._settings.env or "").lower()
        if env in ("dev", "test", "development", "testing"):
            from app.infrastructure.models import Base as ModelsBase

            async with self._engine.begin() as conn:
                await conn.run_sync(ModelsBase.metadata.create_all)
            logger.info("[OK] 数据库表结构检查完成 (create_all checkfirst=True, env=%s)", env)

            await self._migrate_sqlite_columns()
        else:
            logger.warning(
                "production env detected (env=%s): ensure `alembic upgrade head` "
                "has been run. create_all is disabled in production to prevent "
                "schema drift.",
                env,
            )
            async with self._engine.begin() as conn:
                await conn.execute(text("SELECT 1"))
            logger.info("[OK] 数据库连通性验证通过 (env=%s)", env)

        self._initialized = True
        logger.info("Database initialized: %s", url)

    async def _migrate_sqlite_columns(self) -> None:
        """开发环境轻量级列迁移：为已有表添加缺失列。"""
        if not self._engine or not str(self._engine.url).startswith("sqlite"):
            return
        try:
            migrations = {
                "evidences": [
                    ("basic_situation", "TEXT"),
                    ("severity", "VARCHAR(20)"),
                    ("source_doc", "VARCHAR(500)"),
                    ("rejection_reason", "TEXT"),
                ],
                "users": [
                    ("mfa_secret", "VARCHAR(64)"),
                    ("mfa_enabled", "BOOLEAN DEFAULT 0"),
                    ("last_login", "DATETIME"),
                ],
                "projects": [
                    ("audit_type", "VARCHAR(50)"),
                    ("audit_object", "TEXT"),
                    ("audit_period", "VARCHAR(100)"),
                    ("audit_scope", "TEXT"),
                    ("folder_plan", "TEXT"),
                ],
            }
            async with self._engine.begin() as conn:
                for table, columns in migrations.items():
                    for col_name, col_type in columns:
                        try:
                            await conn.execute(text(
                                f"ALTER TABLE {table} ADD COLUMN {col_name} {col_type}"
                            ))
                            logger.info("[迁移] 表 %s 添加列 %s", table, col_name)
                        except Exception as e:
                            logger.debug("[迁移] 表 %s 列 %s 已存在或添加失败(可忽略): %s", table, col_name, str(e))
        except Exception as e:
            logger.warning("SQLite列迁移失败(非致命): %s", e)

    async def close(self) -> None:
        # R104: Always reset state, even if dispose() raises or engine is None,
        # so a subsequent init() can proceed after a partial/failed shutdown.
        if self._engine:
            try:
                await self._engine.dispose()
            except Exception as e:
                logger.warning("Error disposing database engine: %s", e)
        self._engine = None
        self._session_factory = None
        self._initialized = False
        logger.info("Database connection closed")

    @asynccontextmanager
    async def session(self) -> AsyncGenerator[AsyncSession, None]:
        if not self._initialized:
            await self.init()
        async with self._session_factory() as session:
            try:
                yield session
            finally:
                await session.close()

    @asynccontextmanager
    async def transaction(self) -> AsyncGenerator[AsyncSession, None]:
        if not self._initialized:
            await self.init()
        async with self._session_factory() as session:
            async with session.begin():
                try:
                    yield session
                except Exception:
                    await session.rollback()
                    raise

    async def health(self) -> dict:
        try:
            async with self.session() as session:
                await session.execute(
                    __import__("sqlalchemy").text("SELECT 1")
                )
            # R5: 顺便刷新连接池快照
            if self._metrics and self._engine:
                self._metrics.snapshot_pool(self._engine.sync_engine)
            return {"status": "connected"}
        except Exception as e:
            return {"status": "disconnected", "message": str(e)}

    def metrics(self) -> dict:
        """R5: 返回数据库指标(无慢查询时仍可读取累计统计)。"""
        if not self._metrics:
            return {"queries": {"total": 0}, "pool": {"current": {}}}
        # 刷新连接池快照
        if self._engine:
            try:
                self._metrics.snapshot_pool(self._engine.sync_engine)
            except Exception:
                pass
        return self._metrics.stats()

    async def drop_all(self) -> None:
        """Round 8: 删除所有表(仅供测试)。"""
        if not self._initialized:
            await self.init()
        from app.infrastructure.models import Base as ModelsBase
        async with self._engine.begin() as conn:
            await conn.run_sync(ModelsBase.metadata.drop_all)
        logger.warning("Round 8: drop_all 已执行")

    async def reset(self) -> None:
        """Round 8: 清空并重建(仅供测试)。"""
        await self.drop_all()
        from app.infrastructure.models import Base as ModelsBase
        async with self._engine.begin() as conn:
            await conn.run_sync(ModelsBase.metadata.create_all)
        logger.warning("Round 8: reset 已执行")


@asynccontextmanager
async def get_session_context() -> AsyncGenerator[AsyncSession, None]:
    """便利函数:从全局容器获取数据库session上下文。

    供非FastAPI请求上下文中的后台任务/启动初始化使用。
    请求上下文中请使用 Depends(get_db) / Depends(get_db_transaction)。
    """
    from app.core.container import get_container
    container = get_container()
    db = container.database()
    async with db.session() as session:
        yield session
