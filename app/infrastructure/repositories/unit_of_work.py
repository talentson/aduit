"""UnitOfWork — 统一事务边界 (R17)。

设计要点:
  - 一次业务操作一个 UoW,自动管理 commit/rollback
  - 集成 Database.session() 上下文,无需手动管 begin/commit
  - 提供 repositories 聚合,业务代码不直接 import 具体 Repository

使用:
    from app.infrastructure.repositories.unit_of_work import UnitOfWork
    async with UnitOfWork() as uow:
        project = await uow.audit.create_project(...)
        await uow.commit()
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

from app.core.config import get_settings
from app.core.container import get_container
from app.core.logging import get_logger
from app.infrastructure.database import Database
from app.infrastructure.repositories.repository import (
    AuditRepository,
    EvidenceRepository,
    KnowledgeRepository,
)

logger = get_logger("audit.uow")


class UnitOfWork:
    """异步 UnitOfWork — 统一事务边界。

    R17 设计:
      - `async with UnitOfWork() as uow:` 进入事务上下文
      - uow.audit / uow.evidence / uow.knowledge 访问仓储
      - 退出 with 块时自动 commit(若未抛异常)/ rollback(若异常)
      - session 由 Database.session() 提供,与现有依赖保持一致
    """

    def __init__(self, db: Database | None = None) -> None:
        self._db = db or get_container().database()
        self._session: Any = None
        self._committed = False
        self._rolled_back = False
        # 仓储复用 — 同一 session 共享
        self.audit = AuditRepository()
        self.evidence = EvidenceRepository()
        self.knowledge = KnowledgeRepository()

    async def __aenter__(self) -> "UnitOfWork":
        # 用 session 上下文(进入即开始,退出即 commit/rollback)
        self._session_ctx = self._db.session()
        self._session = await self._session_ctx.__aenter__()
        # 把 session 注入到各 Repository 的方法参数(调用方不再传)
        # — 现有 Repository 方法签名接受 session,业务代码需显式传 uow.session
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        try:
            if exc_type is not None:
                # 异常路径: rollback
                await self._session_ctx.__aexit__(exc_type, exc, tb)
                self._rolled_back = True
                logger.debug("UoW rollback due to exception: %s", exc_type.__name__ if exc_type else "")
            else:
                # 正常路径: 自动 commit
                await self._session_ctx.__aexit__(None, None, None)
                self._committed = True
                logger.debug("UoW committed")
        except Exception as e:
            logger.error("UoW 退出异常: %s", e)
            raise

    @property
    def session(self) -> Any:
        """当前 session — 传给需要直接操作 SQL 的方法。"""
        if self._session is None:
            raise RuntimeError("UoW 未进入上下文,请使用 `async with UnitOfWork() as uow:`")
        return self._session

    async def commit(self) -> None:
        """显式提交(可选,正常退出 with 块会自动 commit)。"""
        if self._session is not None:
            await self._session.commit()
            self._committed = True
            logger.debug("UoW 显式 commit")

    async def rollback(self) -> None:
        """显式回滚(可选,异常退出 with 块会自动 rollback)。"""
        if self._session is not None:
            await self._session.rollback()
            self._rolled_back = True
            logger.debug("UoW 显式 rollback")


# ─── 便捷工厂 ───
def get_uow() -> UnitOfWork:
    """创建新的 UoW 实例(供 async with 使用)。"""
    return UnitOfWork()


@asynccontextmanager
async def uow_scope():
    """更便捷的 async with 助手:
        async with uow_scope() as uow:
            ...
    """
    uow = UnitOfWork()
    async with uow:
        yield uow


__all__ = ["UnitOfWork", "get_uow", "uow_scope"]
