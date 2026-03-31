"""
异步数据库仓储层基类
提供通用的异步CRUD操作和查询构建器
"""

from typing import Any, Dict, Generic, List, Optional, Type, TypeVar, Union
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import BinaryExpression, Select, select, update, delete, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from app.database.config import Base

ModelType = TypeVar("ModelType", bound=Base)
CreateSchemaType = TypeVar("CreateSchemaType", bound=BaseModel)
UpdateSchemaType = TypeVar("UpdateSchemaType", bound=BaseModel)


class BaseRepository(Generic[ModelType, CreateSchemaType, UpdateSchemaType]):
    """
    通用异步仓储基类
    提供标准的CRUD操作和高级查询功能
    """

    def __init__(self, model: Type[ModelType]):
        """
        初始化仓储
        
        Args:
            model: SQLAlchemy模型类
        """
        self.model = model

    async def get(
        self,
        db: AsyncSession,
        id: Any,
        *,
        load_relations: Optional[List[str]] = None
    ) -> Optional[ModelType]:
        """
        根据ID获取单个记录
        
        Args:
            db: 数据库会话
            id: 记录ID
            load_relations: 预加载的关联关系
        
        Returns:
            找到的记录或None
        """
        query = select(self.model).where(self.model.id == id)
        
        if load_relations:
            for relation in load_relations:
                query = query.options(selectinload(getattr(self.model, relation)))
        
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get_multi(
        self,
        db: AsyncSession,
        *,
        skip: int = 0,
        limit: int = 100,
        filters: Optional[Dict[str, Any]] = None,
        sort_by: Optional[str] = None,
        sort_desc: bool = False,
        load_relations: Optional[List[str]] = None
    ) -> tuple[List[ModelType], int]:
        """
        获取多条记录
        
        Args:
            db: 数据库会话
            skip: 跳过记录数
            limit: 返回记录数限制
            filters: 过滤条件字典
            sort_by: 排序字段
            sort_desc: 是否降序
            load_relations: 预加载的关联关系
        
        Returns:
            (记录列表, 总数)
        """
        # 构建查询
        query = select(self.model)
        count_query = select(func.count(self.model.id))
        
        # 应用过滤条件
        if filters:
            conditions = []
            for field, value in filters.items():
                if hasattr(self.model, field):
                    conditions.append(getattr(self.model, field) == value)
            if conditions:
                from sqlalchemy import and_
                query = query.where(and_(*conditions))
                count_query = count_query.where(and_(*conditions))
        
        # 应用排序
        if sort_by and hasattr(self.model, sort_by):
            order_column = getattr(self.model, sort_by)
            if sort_desc:
                query = query.order_by(order_column.desc())
            else:
                query = query.order_by(order_column.asc())
        
        # 预加载关联
        if load_relations:
            for relation in load_relations:
                query = query.options(selectinload(getattr(self.model, relation)))
        
        # 执行计数查询
        count_result = await db.execute(count_query)
        total = count_result.scalar()
        
        # 执行数据查询
        query = query.offset(skip).limit(limit)
        result = await db.execute(query)
        items = result.scalars().all()
        
        return list(items), total

    async def create(
        self,
        db: AsyncSession,
        *,
        obj_in: CreateSchemaType,
        auto_commit: bool = True
    ) -> ModelType:
        """
        创建新记录
        
        Args:
            db: 数据库会话
            obj_in: 创建数据的模型
            auto_commit: 是否自动提交
        
        Returns:
            创建的记录
        """
        obj_in_data = obj_in.model_dump() if hasattr(obj_in, 'model_dump') else obj_in
        db_obj = self.model(**obj_in_data)
        db.add(db_obj)
        
        if auto_commit:
            await db.commit()
            await db.refresh(db_obj)
        
        return db_obj

    async def update(
        self,
        db: AsyncSession,
        *,
        db_obj: ModelType,
        obj_in: Union[UpdateSchemaType, Dict[str, Any]],
        auto_commit: bool = True
    ) -> ModelType:
        """
        更新记录
        
        Args:
            db: 数据库会话
            db_obj: 数据库对象
            obj_in: 更新数据
            auto_commit: 是否自动提交
        
        Returns:
            更新后的记录
        """
        if isinstance(obj_in, dict):
            update_data = obj_in
        else:
            update_data = obj_in.model_dump(exclude_unset=True) if hasattr(obj_in, 'model_dump') else obj_in
        
        for field, value in update_data.items():
            if hasattr(db_obj, field):
                setattr(db_obj, field, value)
        
        if auto_commit:
            await db.commit()
            await db.refresh(db_obj)
        
        return db_obj

    async def delete(
        self,
        db: AsyncSession,
        *,
        id: int,
        auto_commit: bool = True
    ) -> Optional[ModelType]:
        """
        删除记录
        
        Args:
            db: 数据库会话
            id: 记录ID
            auto_commit: 是否自动提交
        
        Returns:
            被删除的记录或None
        """
        obj = await self.get(db, id)
        if obj:
            await db.delete(obj)
            if auto_commit:
                await db.commit()
        return obj

    async def bulk_create(
        self,
        db: AsyncSession,
        *,
        objs_in: List[CreateSchemaType],
        auto_commit: bool = True
    ) -> List[ModelType]:
        """
        批量创建记录
        
        Args:
            db: 数据库会话
            objs_in: 创建数据列表
            auto_commit: 是否自动提交
        
        Returns:
            创建的记录列表
        """
        db_objs = []
        for obj_in in objs_in:
            obj_in_data = obj_in.model_dump() if hasattr(obj_in, 'model_dump') else obj_in
            db_obj = self.model(**obj_in_data)
            db_objs.append(db_obj)
            db.add(db_obj)
        
        if auto_commit:
            await db.commit()
            for db_obj in db_objs:
                await db.refresh(db_obj)
        
        return db_objs

    async def exists(
        self,
        db: AsyncSession,
        *,
        filters: Dict[str, Any]
    ) -> bool:
        """
        检查记录是否存在
        
        Args:
            db: 数据库会话
            filters: 过滤条件
        
        Returns:
            是否存在
        """
        conditions = []
        for field, value in filters.items():
            if hasattr(self.model, field):
                conditions.append(getattr(self.model, field) == value)
        
        if not conditions:
            return False
        
        from sqlalchemy import and_
        query = select(func.count(self.model.id)).where(and_(*conditions))
        result = await db.execute(query)
        count = result.scalar()
        return count > 0

    async def count(
        self,
        db: AsyncSession,
        *,
        filters: Optional[Dict[str, Any]] = None
    ) -> int:
        """
        统计记录数量
        
        Args:
            db: 数据库会话
            filters: 过滤条件
        
        Returns:
            记录数量
        """
        query = select(func.count(self.model.id))
        
        if filters:
            conditions = []
            for field, value in filters.items():
                if hasattr(self.model, field):
                    conditions.append(getattr(self.model, field) == value)
            if conditions:
                from sqlalchemy import and_
                query = query.where(and_(*conditions))
        
        result = await db.execute(query)
        return result.scalar()

    async def get_by_field(
        self,
        db: AsyncSession,
        field_name: str,
        field_value: Any,
        *,
        load_relations: Optional[List[str]] = None
    ) -> Optional[ModelType]:
        """
        根据字段值获取记录
        
        Args:
            db: 数据库会话
            field_name: 字段名
            field_value: 字段值
            load_relations: 预加载的关联关系
        
        Returns:
            找到的记录或None
        """
        if not hasattr(self.model, field_name):
            return None
        
        query = select(self.model).where(getattr(self.model, field_name) == field_value)
        
        if load_relations:
            for relation in load_relations:
                query = query.options(selectinload(getattr(self.model, relation)))
        
        result = await db.execute(query)
        return result.scalar_one_or_none()


class QueryBuilder:
    """
    查询构建器
    提供链式API构建复杂查询
    """

    def __init__(self, model: Type[Base]):
        self.model = model
        self._query: Select = select(model)
        self._count_query: Select = select(func.count(model.id))
        self._filters: List[BinaryExpression] = []
        self._sort_columns: List = []
        self._relations: List = []

    def filter(self, **kwargs) -> "QueryBuilder":
        """
        添加过滤条件
        
        Args:
            **kwargs: 字段名=值的过滤条件
        
        Returns:
            查询构建器实例
        """
        for field, value in kwargs.items():
            if hasattr(self.model, field):
                condition = getattr(self.model, field) == value
                self._filters.append(condition)
        return self

    def filter_in(self, field: str, values: List[Any]) -> "QueryBuilder":
        """
        添加IN条件
        
        Args:
            field: 字段名
            values: 值列表
        
        Returns:
            查询构建器实例
        """
        if hasattr(self.model, field) and values:
            condition = getattr(self.model, field).in_(values)
            self._filters.append(condition)
        return self

    def filter_like(self, field: str, pattern: str) -> "QueryBuilder":
        """
        添加LIKE条件
        
        Args:
            field: 字段名
            pattern: 匹配模式
        
        Returns:
            查询构建器实例
        """
        if hasattr(self.model, field):
            condition = getattr(self.model, field).like(pattern)
            self._filters.append(condition)
        return self

    def sort(self, field: str, desc: bool = False) -> "QueryBuilder":
        """
        添加排序
        
        Args:
            field: 字段名
            desc: 是否降序
        
        Returns:
            查询构建器实例
        """
        if hasattr(self.model, field):
            column = getattr(self.model, field)
            self._sort_columns.append(column.desc() if desc else column.asc())
        return self

    def load(self, *relations: str) -> "QueryBuilder":
        """
        预加载关联关系
        
        Args:
            *relations: 关联关系名
        
        Returns:
            查询构建器实例
        """
        for relation in relations:
            if hasattr(self.model, relation):
                self._relations.append(selectinload(getattr(self.model, relation)))
        return self

    def build(self) -> Select:
        """
        构建查询
        
        Returns:
            构建好的查询对象
        """
        query = self._query
        
        # 应用过滤
        if self._filters:
            from sqlalchemy import and_
            query = query.where(and_(*self._filters))
        
        # 应用排序
        for column in self._sort_columns:
            query = query.order_by(column)
        
        # 应用预加载
        for relation in self._relations:
            query = query.options(relation)
        
        return query

    async def execute(self, db: AsyncSession, *, skip: int = 0, limit: int = 100) -> tuple[List[ModelType], int]:
        """
        执行查询
        
        Args:
            db: 数据库会话
            skip: 跳过记录数
            limit: 返回记录数限制
        
        Returns:
            (记录列表, 总数)
        """
        # 执行计数查询
        count_query = self._count_query
        if self._filters:
            from sqlalchemy import and_
            count_query = count_query.where(and_(*self._filters))
        count_result = await db.execute(count_query)
        total = count_result.scalar()
        
        # 执行数据查询
        query = self.build().offset(skip).limit(limit)
        result = await db.execute(query)
        items = result.scalars().all()
        
        return list(items), total
