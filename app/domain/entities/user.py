"""
用户领域实体
"""

from datetime import datetime
from typing import Optional, List
from dataclasses import dataclass, field
from enum import Enum


class UserRole(str, Enum):
    """用户角色"""
    ADMIN = "admin"
    AUDITOR = "auditor"
    VIEWER = "viewer"


@dataclass
class User:
    """用户实体"""
    id: Optional[int] = None
    username: str = ""
    email: str = ""
    hashed_password: str = ""
    role: UserRole = UserRole.VIEWER
    is_active: bool = True
    is_superuser: bool = False
    mfa_enabled: bool = False
    mfa_secret: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    last_login: Optional[datetime] = None
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.now()
        if self.updated_at is None:
            self.updated_at = datetime.now()
    
    def update_login_time(self):
        """更新最后登录时间"""
        self.last_login = datetime.now()
    
    def deactivate(self):
        """停用用户"""
        self.is_active = False
        self.updated_at = datetime.now()
    
    def activate(self):
        """激活用户"""
        self.is_active = True
        self.updated_at = datetime.now()
    
    def has_permission(self, required_role: UserRole) -> bool:
        """检查用户是否有指定权限"""
        if self.is_superuser:
            return True
        role_hierarchy = {
            UserRole.ADMIN: 3,
            UserRole.AUDITOR: 2,
            UserRole.VIEWER: 1
        }
        return role_hierarchy.get(self.role, 0) >= role_hierarchy.get(required_role, 0)
