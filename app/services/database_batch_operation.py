"""
数据库批量操作服务
提供数据库批量插入、更新和删除操作，减少数据库交互次数，提高系统性能
"""

from typing import Any, Dict, List, Optional, Type, TypeVar, Union

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app.core.logger import logger

ModelType = TypeVar("ModelType")


class DatabaseBatchOperation:
    """数据库批量操作服务"""

    @staticmethod
    async def batch_insert_async(session: AsyncSession, models: List[ModelType]) -> List[ModelType]:
        """
        批量插入数据（异步）

        Args:
            session: 异步数据库会话
            models: 要插入的模型实例列表

        Returns:
            插入的模型实例列表
        """
        try:
            if not models:
                return []

            session.add_all(models)
            await session.commit()

            # 刷新实例以获取数据库生成的值
            for model in models:
                await session.refresh(model)

            logger.info(f"批量插入成功，插入 {len(models)} 条记录")
            return models
        except Exception as e:
            await session.rollback()
            logger.error(f"批量插入失败: {e}")
            raise

    @staticmethod
    def batch_insert_sync(session: Session, models: List[ModelType]) -> List[ModelType]:
        """
        批量插入数据（同步）

        Args:
            session: 同步数据库会话
            models: 要插入的模型实例列表

        Returns:
            插入的模型实例列表
        """
        try:
            if not models:
                return []

            session.add_all(models)
            session.commit()

            # 刷新实例以获取数据库生成的值
            for model in models:
                session.refresh(model)

            logger.info(f"批量插入成功，插入 {len(models)} 条记录")
            return models
        except Exception as e:
            session.rollback()
            logger.error(f"批量插入失败: {e}")
            raise

    @staticmethod
    async def batch_update_async(
        session: AsyncSession, model_class: Type[ModelType], updates: Dict[str, Any], condition: Any
    ) -> int:
        """
        批量更新数据（异步）

        Args:
            session: 异步数据库会话
            model_class: 模型类
            updates: 要更新的字段和值
            condition: 更新条件

        Returns:
            更新的记录数
        """
        try:
            stmt = update(model_class).where(condition).values(**updates)
            result = await session.execute(stmt)
            await session.commit()

            updated_count = result.rowcount
            logger.info(f"批量更新成功，更新 {updated_count} 条记录")
            return updated_count
        except Exception as e:
            await session.rollback()
            logger.error(f"批量更新失败: {e}")
            raise

    @staticmethod
    def batch_update_sync(
        session: Session, model_class: Type[ModelType], updates: Dict[str, Any], condition: Any
    ) -> int:
        """
        批量更新数据（同步）

        Args:
            session: 同步数据库会话
            model_class: 模型类
            updates: 要更新的字段和值
            condition: 更新条件

        Returns:
            更新的记录数
        """
        try:
            stmt = update(model_class).where(condition).values(**updates)
            result = session.execute(stmt)
            session.commit()

            updated_count = result.rowcount
            logger.info(f"批量更新成功，更新 {updated_count} 条记录")
            return updated_count
        except Exception as e:
            session.rollback()
            logger.error(f"批量更新失败: {e}")
            raise

    @staticmethod
    async def batch_delete_async(
        session: AsyncSession, model_class: Type[ModelType], condition: Any
    ) -> int:
        """
        批量删除数据（异步）

        Args:
            session: 异步数据库会话
            model_class: 模型类
            condition: 删除条件

        Returns:
            删除的记录数
        """
        try:
            stmt = delete(model_class).where(condition)
            result = await session.execute(stmt)
            await session.commit()

            deleted_count = result.rowcount
            logger.info(f"批量删除成功，删除 {deleted_count} 条记录")
            return deleted_count
        except Exception as e:
            await session.rollback()
            logger.error(f"批量删除失败: {e}")
            raise

    @staticmethod
    def batch_delete_sync(session: Session, model_class: Type[ModelType], condition: Any) -> int:
        """
        批量删除数据（同步）

        Args:
            session: 同步数据库会话
            model_class: 模型类
            condition: 删除条件

        Returns:
            删除的记录数
        """
        try:
            stmt = delete(model_class).where(condition)
            result = session.execute(stmt)
            session.commit()

            deleted_count = result.rowcount
            logger.info(f"批量删除成功，删除 {deleted_count} 条记录")
            return deleted_count
        except Exception as e:
            session.rollback()
            logger.error(f"批量删除失败: {e}")
            raise

    @staticmethod
    async def batch_get_async(
        session: AsyncSession,
        model_class: Type[ModelType],
        condition: Any,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> List[ModelType]:
        """
        批量查询数据（异步）

        Args:
            session: 异步数据库会话
            model_class: 模型类
            condition: 查询条件
            limit: 限制返回数量
            offset: 偏移量

        Returns:
            查询到的模型实例列表
        """
        try:
            stmt = select(model_class).where(condition)

            if limit:
                stmt = stmt.limit(limit)
            if offset:
                stmt = stmt.offset(offset)

            result = await session.execute(stmt)
            models = result.scalars().all()

            logger.info(f"批量查询成功，查询到 {len(models)} 条记录")
            return models
        except Exception as e:
            logger.error(f"批量查询失败: {e}")
            raise

    @staticmethod
    def batch_get_sync(
        session: Session,
        model_class: Type[ModelType],
        condition: Any,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> List[ModelType]:
        """
        批量查询数据（同步）

        Args:
            session: 同步数据库会话
            model_class: 模型类
            condition: 查询条件
            limit: 限制返回数量
            offset: 偏移量

        Returns:
            查询到的模型实例列表
        """
        try:
            stmt = select(model_class).where(condition)

            if limit:
                stmt = stmt.limit(limit)
            if offset:
                stmt = stmt.offset(offset)

            result = session.execute(stmt)
            models = result.scalars().all()

            logger.info(f"批量查询成功，查询到 {len(models)} 条记录")
            return models
        except Exception as e:
            logger.error(f"批量查询失败: {e}")
            raise


# 全局批量操作实例
database_batch_operation = DatabaseBatchOperation()
