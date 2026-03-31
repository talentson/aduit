"""
用户仓储实现
"""

from typing import Optional, List
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.interfaces import IUserRepository
from app.domain.entities import User, UserRole
from app.database.models import User as UserModel


class UserRepository(IUserRepository):
    """用户仓储实现"""
    
    def __init__(self, session: AsyncSession):
        self._session = session
    
    def _to_entity(self, model: UserModel) -> User:
        """将数据库模型转换为领域实体"""
        return User(
            id=model.id,
            username=model.username,
            email=model.email,
            hashed_password=model.hashed_password,
            role=UserRole(model.role.value) if model.role else UserRole.VIEWER,
            is_active=model.is_active,
            is_superuser=model.is_superuser,
            mfa_enabled=model.mfa_enabled,
            mfa_secret=model.mfa_secret,
            created_at=model.created_at,
            updated_at=model.updated_at,
            last_login=model.last_login
        )
    
    def _to_model(self, entity: User) -> UserModel:
        """将领域实体转换为数据库模型"""
        return UserModel(
            id=entity.id,
            username=entity.username,
            email=entity.email,
            hashed_password=entity.hashed_password,
            role=entity.role,
            is_active=entity.is_active,
            is_superuser=entity.is_superuser,
            mfa_enabled=entity.mfa_enabled,
            mfa_secret=entity.mfa_secret,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            last_login=entity.last_login
        )
    
    async def get_by_id(self, id: int) -> Optional[User]:
        """根据ID获取用户"""
        result = await self._session.execute(
            select(UserModel).where(UserModel.id == id)
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None
    
    async def get_all(self, skip: int = 0, limit: int = 100) -> List[User]:
        """获取所有用户（分页）"""
        result = await self._session.execute(
            select(UserModel).offset(skip).limit(limit)
        )
        models = result.scalars().all()
        return [self._to_entity(m) for m in models]
    
    async def create(self, entity: User) -> User:
        """创建用户"""
        model = self._to_model(entity)
        self._session.add(model)
        await self._session.commit()
        await self._session.refresh(model)
        return self._to_entity(model)
    
    async def update(self, entity: User) -> User:
        """更新用户"""
        result = await self._session.execute(
            select(UserModel).where(UserModel.id == entity.id)
        )
        model = result.scalar_one_or_none()
        if model:
            model.username = entity.username
            model.email = entity.email
            model.hashed_password = entity.hashed_password
            model.role = entity.role
            model.is_active = entity.is_active
            model.is_superuser = entity.is_superuser
            model.mfa_enabled = entity.mfa_enabled
            model.mfa_secret = entity.mfa_secret
            model.updated_at = entity.updated_at
            model.last_login = entity.last_login
            await self._session.commit()
            await self._session.refresh(model)
        return self._to_entity(model) if model else None
    
    async def delete(self, id: int) -> bool:
        """删除用户"""
        result = await self._session.execute(
            select(UserModel).where(UserModel.id == id)
        )
        model = result.scalar_one_or_none()
        if model:
            await self._session.delete(model)
            await self._session.commit()
            return True
        return False
    
    async def exists(self, id: int) -> bool:
        """检查用户是否存在"""
        result = await self._session.execute(
            select(UserModel).where(UserModel.id == id)
        )
        return result.scalar_one_or_none() is not None
    
    async def count(self) -> int:
        """获取用户总数"""
        from sqlalchemy import func
        result = await self._session.execute(func.count(UserModel.id))
        return result.scalar()
    
    async def get_by_username(self, username: str) -> Optional[User]:
        """根据用户名获取用户"""
        result = await self._session.execute(
            select(UserModel).where(UserModel.username == username)
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None
    
    async def get_by_email(self, email: str) -> Optional[User]:
        """根据邮箱获取用户"""
        result = await self._session.execute(
            select(UserModel).where(UserModel.email == email)
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None
    
    async def username_exists(self, username: str) -> bool:
        """检查用户名是否存在"""
        result = await self._session.execute(
            select(UserModel).where(UserModel.username == username)
        )
        return result.scalar_one_or_none() is not None
    
    async def email_exists(self, email: str) -> bool:
        """检查邮箱是否存在"""
        result = await self._session.execute(
            select(UserModel).where(UserModel.email == email)
        )
        return result.scalar_one_or_none() is not None
