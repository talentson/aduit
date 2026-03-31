"""
用户服务实现
"""

import re
from typing import Optional, List
from passlib.context import CryptContext

from app.services.interfaces import IUserService
from app.repositories.interfaces import IUserRepository
from app.domain.entities import User, UserRole
from app.core.exceptions import (
    ValidationException,
    NotFoundException,
    ConflictException,
    AuthenticationException
)

# 密码加密上下文
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class UserService(IUserService):
    """用户服务实现"""
    
    def __init__(self, user_repository: IUserRepository):
        self._user_repo = user_repository
    
    def _hash_password(self, password: str) -> str:
        """哈希密码"""
        return pwd_context.hash(password)
    
    def _verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """验证密码"""
        return pwd_context.verify(plain_password, hashed_password)
    
    def _validate_username(self, username: str) -> None:
        """验证用户名"""
        if not username or len(username) < 3:
            raise ValidationException("用户名至少需要3个字符")
        if not re.match(r'^[a-zA-Z0-9_]+$', username):
            raise ValidationException("用户名只能包含字母、数字和下划线")
    
    def _validate_email(self, email: str) -> None:
        """验证邮箱"""
        if not email:
            raise ValidationException("邮箱不能为空")
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(pattern, email):
            raise ValidationException("邮箱格式不正确")
    
    def _validate_password(self, password: str) -> None:
        """验证密码强度"""
        if not password or len(password) < 6:
            raise ValidationException("密码至少需要6个字符")
    
    async def register(self, username: str, email: str, password: str, role: UserRole = UserRole.VIEWER) -> User:
        """用户注册"""
        # 验证输入
        self._validate_username(username)
        self._validate_email(email)
        self._validate_password(password)
        
        # 检查用户名是否已存在
        if await self._user_repo.username_exists(username):
            raise ConflictException(f"用户名 '{username}' 已被使用")
        
        # 检查邮箱是否已存在
        if await self._user_repo.email_exists(email):
            raise ConflictException(f"邮箱 '{email}' 已被注册")
        
        # 创建用户实体
        user = User(
            username=username,
            email=email,
            hashed_password=self._hash_password(password),
            role=role,
            is_active=True,
            is_superuser=False
        )
        
        # 保存到数据库
        return await self._user_repo.create(user)
    
    async def authenticate(self, username: str, password: str) -> Optional[User]:
        """用户认证"""
        if not username or not password:
            raise ValidationException("用户名和密码不能为空")
        
        # 获取用户
        user = await self._user_repo.get_by_username(username)
        if not user:
            raise AuthenticationException("用户名或密码错误")
        
        # 检查用户是否激活
        if not user.is_active:
            raise AuthenticationException("用户已被停用")
        
        # 验证密码
        if not self._verify_password(password, user.hashed_password):
            raise AuthenticationException("用户名或密码错误")
        
        # 更新最后登录时间
        user.update_login_time()
        await self._user_repo.update(user)
        
        return user
    
    async def get_user_by_id(self, user_id: int) -> Optional[User]:
        """根据ID获取用户"""
        user = await self._user_repo.get_by_id(user_id)
        if not user:
            raise NotFoundException(f"用户ID {user_id} 不存在", "User")
        return user
    
    async def get_user_by_username(self, username: str) -> Optional[User]:
        """根据用户名获取用户"""
        return await self._user_repo.get_by_username(username)
    
    async def update_user(self, user_id: int, **kwargs) -> Optional[User]:
        """更新用户信息"""
        user = await self._user_repo.get_by_id(user_id)
        if not user:
            raise NotFoundException(f"用户ID {user_id} 不存在", "User")
        
        # 更新允许修改的字段
        allowed_fields = ['email', 'role']
        for field in allowed_fields:
            if field in kwargs:
                setattr(user, field, kwargs[field])
        
        user.updated_at = __import__('datetime').datetime.now()
        return await self._user_repo.update(user)
    
    async def change_password(self, user_id: int, old_password: str, new_password: str) -> bool:
        """修改密码"""
        user = await self._user_repo.get_by_id(user_id)
        if not user:
            raise NotFoundException(f"用户ID {user_id} 不存在", "User")
        
        # 验证旧密码
        if not self._verify_password(old_password, user.hashed_password):
            raise AuthenticationException("旧密码错误")
        
        # 验证新密码
        self._validate_password(new_password)
        
        # 更新密码
        user.hashed_password = self._hash_password(new_password)
        user.updated_at = __import__('datetime').datetime.now()
        await self._user_repo.update(user)
        return True
    
    async def deactivate_user(self, user_id: int) -> bool:
        """停用用户"""
        user = await self._user_repo.get_by_id(user_id)
        if not user:
            raise NotFoundException(f"用户ID {user_id} 不存在", "User")
        
        user.deactivate()
        await self._user_repo.update(user)
        return True
    
    async def list_users(self, skip: int = 0, limit: int = 100) -> List[User]:
        """获取用户列表"""
        return await self._user_repo.get_all(skip=skip, limit=limit)
