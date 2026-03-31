"""
用户服务接口
"""

from abc import ABC, abstractmethod
from typing import Optional, List

from app.domain.entities import User, UserRole


class IUserService(ABC):
    """用户服务接口"""
    
    @abstractmethod
    async def register(self, username: str, email: str, password: str, role: UserRole = UserRole.VIEWER) -> User:
        """用户注册"""
        pass
    
    @abstractmethod
    async def authenticate(self, username: str, password: str) -> Optional[User]:
        """用户认证"""
        pass
    
    @abstractmethod
    async def get_user_by_id(self, user_id: int) -> Optional[User]:
        """根据ID获取用户"""
        pass
    
    @abstractmethod
    async def get_user_by_username(self, username: str) -> Optional[User]:
        """根据用户名获取用户"""
        pass
    
    @abstractmethod
    async def update_user(self, user_id: int, **kwargs) -> Optional[User]:
        """更新用户信息"""
        pass
    
    @abstractmethod
    async def change_password(self, user_id: int, old_password: str, new_password: str) -> bool:
        """修改密码"""
        pass
    
    @abstractmethod
    async def deactivate_user(self, user_id: int) -> bool:
        """停用用户"""
        pass
    
    @abstractmethod
    async def list_users(self, skip: int = 0, limit: int = 100) -> List[User]:
        """获取用户列表"""
        pass
