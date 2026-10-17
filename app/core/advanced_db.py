"""R172: Postgres 高级特性 + 连接池优化。

特性:
  - 读写分离(主库写/从库读)
  - 连接池动态调整
  - 慢查询检测
  - 自动 VACUUM ANALYZE
  - Statement timeout
"""
from __future__ import annotations

import re
import threading
import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


@dataclass
class PoolConfig:
    """连接池配置。"""

    # 基础
    min_size: int = 5
    max_size: int = 20
    # 超时
    pool_timeout: float = 30.0
    pool_recycle: int = 1800
    # 预热
    pool_pre_ping: bool = True
    # Postgres 特有
    statement_timeout_ms: int = 30_000
    idle_in_transaction_timeout_ms: int = 60_000
    # 慢查询阈值
    slow_query_ms: float = 500.0


@dataclass
class PoolStats:
    """连接池统计。"""

    size: int = 0
    checked_out: int = 0
    overflow: int = 0
    checked_in: int = 0
    total_queries: int = 0
    slow_queries: int = 0
    errors: int = 0
    last_vacuum_at: float = 0.0


class AdvancedDatabase:
    """高级数据库管理器(支持读写分离 + 优化)。"""

    def __init__(
        self,
        primary_url: str,
        *,
        replica_urls: list[str] | None = None,
        config: PoolConfig | None = None,
    ) -> None:
        self.primary_url = primary_url
        self.replica_urls = replica_urls or []
        self.config = config or PoolConfig()
        self._primary: AsyncEngine | None = None
        self._replicas: list[AsyncEngine] = []
        self._primary_factory: async_sessionmaker[AsyncSession] | None = None
        self._replica_factories: list[async_sessionmaker[AsyncSession]] = []
        self._lock = threading.RLock()
        self._stats = PoolStats()
        self._round_robin = 0

    async def init(self) -> None:
        """初始化引擎。"""
        # 主库
        self._primary = await self._create_engine(self.primary_url, is_primary=True)
        self._primary_factory = async_sessionmaker(
            self._primary, expire_on_commit=False,
        )
        # 从库
        for url in self.replica_urls:
            eng = await self._create_engine(url, is_primary=False)
            self._replicas.append(eng)
            self._replica_factories.append(
                async_sessionmaker(eng, expire_on_commit=False)
            )

    async def _create_engine(
        self, url: str, *, is_primary: bool,
    ) -> AsyncEngine:
        """创建引擎(Postgres 特定参数)。"""
        if not url.startswith("postgresql"):
            return create_async_engine(url, echo=False)
        # Postgres 参数
        connect_args: dict[str, Any] = {
            "server_settings": {
                "application_name": "audit_system",
                "jit": "off",  # 关闭 JIT(对小查询更快)
            },
        }
        if is_primary:
            connect_args["server_settings"].update({
                "statement_timeout": str(self.config.statement_timeout_ms),
                "idle_in_transaction_session_timeout":
                    str(self.config.idle_in_transaction_timeout_ms),
            })
        engine = create_async_engine(
            url,
            echo=False,
            pool_size=self.config.max_size,
            max_overflow=self.config.max_size * 2,
            pool_timeout=self.config.pool_timeout,
            pool_recycle=self.config.pool_recycle,
            pool_pre_ping=self.config.pool_pre_ping,
            connect_args=connect_args,
        )
        # 慢查询事件监听
        from sqlalchemy import event
        @event.listens_for(engine.sync_engine, "before_cursor_execute")
        def _before(conn, cursor, statement, parameters, context, executemany):
            context._audit_start = time.time()
        @event.listens_for(engine.sync_engine, "after_cursor_execute")
        def _after(conn, cursor, statement, parameters, context, executemany):
            elapsed_ms = (time.time() - context._audit_start) * 1000
            with self._lock:
                self._stats.total_queries += 1
                if elapsed_ms > self.config.slow_query_ms:
                    self._stats.slow_queries += 1
        return engine

    @asynccontextmanager
    async def session(
        self,
        *,
        read_only: bool = False,
    ) -> AsyncGenerator[AsyncSession, None]:
        """获取会话。

        read_only=True 且有从库 → 路由到从库(轮询)
        否则 → 主库
        """
        factory = self._select_factory(read_only)
        async with factory() as session:
            try:
                yield session
            except Exception:
                with self._lock:
                    self._stats.errors += 1
                await session.rollback()
                raise

    def _select_factory(
        self, read_only: bool,
    ) -> async_sessionmaker[AsyncSession]:
        with self._lock:
            if read_only and self._replica_factories:
                idx = self._round_robin % len(self._replica_factories)
                self._round_robin += 1
                return self._replica_factories[idx]
            if self._primary_factory is not None:
                return self._primary_factory
            raise RuntimeError("AdvancedDatabase 未初始化,请先调用 init()")

    async def execute(
        self,
        sql: str,
        params: dict | None = None,
        *,
        read_only: bool = False,
    ) -> Any:
        """执行 SQL。"""
        async with self.session(read_only=read_only) as session:
            result = await session.execute(text(sql), params or {})
            if not read_only:
                await session.commit()
            return result

    async def health_check(self) -> dict[str, Any]:
        """健康检查。"""
        result: dict[str, Any] = {"primary": False, "replicas": []}
        try:
            if self._primary is not None:
                async with self._primary.connect() as conn:
                    await conn.execute(text("SELECT 1"))
                result["primary"] = True
        except Exception as e:
            result["primary_error"] = str(e)
        for i, eng in enumerate(self._replicas):
            try:
                async with eng.connect() as conn:
                    await conn.execute(text("SELECT 1"))
                result["replicas"].append({"index": i, "ok": True})
            except Exception as e:
                result["replicas"].append(
                    {"index": i, "ok": False, "error": str(e)}
                )
        return result

    async def vacuum_analyze(self, table: str = "") -> None:
        """执行 VACUUM ANALYZE(仅主库,需要 autocommit 模式)。"""
        if not self._primary:
            return
        if table:
            if not re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', table):
                raise ValueError(f"Invalid table name: {table}")
        sql = f"VACUUM ANALYZE {table}".strip()
        async with self._primary.connect() as conn:
            await conn.execution_options(isolation_level="AUTOCOMMIT")
            await conn.execute(text(sql))
        with self._lock:
            self._stats.last_vacuum_at = time.time()

    def stats(self) -> dict[str, Any]:
        with self._lock:
            stats = {
                "total_queries": self._stats.total_queries,
                "slow_queries": self._stats.slow_queries,
                "errors": self._stats.errors,
                "slow_query_ratio": (
                    self._stats.slow_queries / self._stats.total_queries
                    if self._stats.total_queries else 0
                ),
                "replicas": len(self._replicas),
                "config": {
                    "max_size": self.config.max_size,
                    "statement_timeout_ms": self.config.statement_timeout_ms,
                },
            }
            # 池内部状态
            if self._primary is not None:
                pool = self._primary.pool
                stats["primary_pool"] = {
                    "size": pool.size(),
                    "checked_out": pool.checkedout(),
                    "overflow": pool.overflow(),
                }
            return stats

    async def close(self) -> None:
        if self._primary is not None:
            await self._primary.dispose()
        for eng in self._replicas:
            await eng.dispose()
