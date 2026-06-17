"""Round 12 — Repository 抽象基类与统一 CRUD 协议。

设计要点:
  - 定义 BaseRepository[T] 泛型基类
  - 5 个核心操作:create / get / list / update / delete
  - 统一异常类型:NotFoundError / DuplicateError
  - 所有具体 Repository 继承基类,获得统一接口
  - 与具体 ORM 模型解耦,便于测试(Mock)
"""
from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from typing import Any, Generic, TypeVar

from sqlalchemy import delete as sa_delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger

logger = get_logger("audit.repo")

T = TypeVar("T")


class RepoError(Exception):
    """Repository 操作的通用异常。"""


class NotFoundError(RepoError):
    """实体未找到。"""

    def __init__(self, entity: str, identifier: Any) -> None:
        self.entity = entity
        self.identifier = identifier
        super().__init__(f"{entity} not found: {identifier}")


class DuplicateError(RepoError):
    """实体重复。"""

    def __init__(self, entity: str, reason: str) -> None:
        self.entity = entity
        self.reason = reason
        super().__init__(f"{entity} duplicate: {reason}")


class BaseRepository(ABC, Generic[T]):
    """所有 Repository 的抽象基类。

    Type Parameters:
        T: 实体模型类(如 Project, User)
    """

    entity_name: str = "entity"  # 子类覆盖
    id_field: str = "id"  # 主键字段名

    @abstractmethod
    def _model(self) -> type[T]:
        """返回 ORM 模型类。子类必须实现。"""

    def _normalize_id(self, value: Any) -> Any:
        """归一化 ID(统一转 str)。"""
        if value is None:
            return None
        if isinstance(value, uuid.UUID):
            return str(value)
        return str(value)

    async def get(self, session: AsyncSession, entity_id: Any) -> T:
        """通过 ID 获取实体,未找到抛 NotFoundError。"""
        model = self._model()
        normalized = self._normalize_id(entity_id)
        result = await session.execute(
            select(model).where(getattr(model, self.id_field) == normalized)
        )
        entity = result.scalar_one_or_none()
        if entity is None:
            raise NotFoundError(self.entity_name, normalized)
        return entity

    async def find(self, session: AsyncSession, entity_id: Any) -> T | None:
        """通过 ID 获取实体(不抛异常)。"""
        try:
            return await self.get(session, entity_id)
        except NotFoundError:
            return None

    async def list(
        self,
        session: AsyncSession,
        limit: int = 20,
        offset: int = 0,
        order_by: str | None = None,
        desc: bool = True,
    ) -> tuple[list[T], int]:
        """分页列出所有实体。"""
        model = self._model()
        total = (await session.execute(select(func.count(getattr(model, self.id_field))))).scalar_one()
        query = select(model)
        if order_by and hasattr(model, order_by):
            col = getattr(model, order_by)
            query = query.order_by(col.desc() if desc else col.asc())
        else:
            # 默认按 created_at 倒序
            if hasattr(model, "created_at"):
                query = query.order_by(model.created_at.desc())
        query = query.limit(limit).offset(offset)
        result = await session.execute(query)
        return list(result.scalars().all()), total

    async def create(self, session: AsyncSession, **fields: Any) -> T:
        """创建新实体,自动生成 ID。"""
        model = self._model()
        if "id" not in fields:
            fields["id"] = str(uuid.uuid4())
        entity = model(**fields)
        session.add(entity)
        await session.flush()
        return entity

    async def update(self, session: AsyncSession, entity_id: Any, **fields: Any) -> T:
        """通过 ID 更新实体。"""
        entity = await self.get(session, entity_id)
        for key, value in fields.items():
            if value is not None and hasattr(entity, key):
                setattr(entity, key, value)
        await session.flush()
        return entity

    async def delete(self, session: AsyncSession, entity_id: Any) -> bool:
        """通过 ID 删除实体,返回是否成功。"""
        model = self._model()
        normalized = self._normalize_id(entity_id)
        result = await session.execute(
            sa_delete(model).where(getattr(model, self.id_field) == normalized)
        )
        return (result.rowcount or 0) > 0

    async def exists(self, session: AsyncSession, entity_id: Any) -> bool:
        """检查实体是否存在。"""
        model = self._model()
        normalized = self._normalize_id(entity_id)
        result = await session.execute(
            select(func.count(getattr(model, self.id_field))).where(getattr(model, self.id_field) == normalized)
        )
        return (result.scalar_one() or 0) > 0

    async def count(self, session: AsyncSession) -> int:
        """总数。"""
        model = self._model()
        result = await session.execute(select(func.count(getattr(model, self.id_field))))
        return result.scalar_one() or 0


# ─── 具体 Repository(委托给旧实现以保持兼容) ───
# 旧 repository.py 保留所有具体方法,这里只导出新基类与异常
# 后续 round 可将旧类继承 BaseRepository

__all__ = [
    "BaseRepository",
    "RepoError",
    "NotFoundError",
    "DuplicateError",
    "T",
]
