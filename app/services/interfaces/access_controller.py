from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List
from datetime import datetime
import asyncpg
from fastapi import Request
from app.core.container import injectable


class UserInfo:
    """用户信息模型"""

    def __init__(
        self,
        user_id: str,
        username: str,
        role: str,
        permissions: List[str],
        exp: datetime,
    ):
        self.user_id = user_id
        self.username = username
        self.role = role
        self.permissions = permissions
        self.exp = exp

    def to_dict(self) -> Dict[str, Any]:
        return {
            "user_id": self.user_id,
            "username": self.username,
            "role": self.role,
            "permissions": self.permissions,
            "exp": self.exp.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "UserInfo":
        return cls(
            user_id=data["user_id"],
            username=data["username"],
            role=data["role"],
            permissions=data["permissions"],
            exp=datetime.fromisoformat(data["exp"])
            if isinstance(data["exp"], str)
            else data["exp"],
        )


class IAccessController(ABC):
    """访问控制器接口"""

    @abstractmethod
    def __init__(self, db_connection: asyncpg.Connection):
        """初始化访问控制器"""
        pass

    @abstractmethod
    def generate_token(self, user_id: str, username: str, role: str) -> str:
        """生成JWT令牌"""
        pass

    @abstractmethod
    def verify_token(self, token: str) -> Optional[UserInfo]:
        """验证JWT令牌"""
        pass

    @abstractmethod
    async def check_permission(
        self, user_info: UserInfo, knowledge_category: str, is_sensitive: bool = False
    ) -> bool:
        """检查用户权限"""
        pass

    @abstractmethod
    async def log_audit(
        self,
        user_id: str,
        operation: str,
        knowledge_id: Optional[str],
        ip_address: str,
        user_agent: Optional[str],
        result: str,
        error_message: Optional[str] = None,
    ):
        """记录审计日志"""
        pass

    @abstractmethod
    async def check_access(
        self,
        token: str,
        knowledge_id: str,
        operation: str,
        knowledge_category: str,
        is_sensitive: bool,
        request: Optional[Request] = None,
    ) -> UserInfo:
        """检查访问权限（完整流程）"""
        pass

    @abstractmethod
    async def get_audit_logs(
        self,
        user_id: Optional[str] = None,
        knowledge_id: Optional[str] = None,
        operation: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Dict[str, Any]:
        """查询审计日志"""
        pass