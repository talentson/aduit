"""
用户仓储接口
"""

from abc import abstractmethod
from typing import Optional

from .base import IRepository
from app.domain.entities import User


class IUserRepository(IRepository[User, int]):
    """用户仓储接口"""
    
    @abstractmethod
    async def get_by_username(self, username: str) -> Optional[User]:
        """根据用户名获取用户"""
        pass
    
    @abstractmethod
    async def get_by_email(self, email: str) -> Optional[User]:
        """根据邮箱获取用户"""
        pass
    
    @abstractmethod
    async def username_exists(self, username: str) -> bool:
        """检查用户名是否存在"""
        pass
    
    @abstractmethod
    async def email_exists(self, email: str) -> bool:
        """检查邮箱是否存在"""
        pass
