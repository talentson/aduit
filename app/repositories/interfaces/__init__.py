"""
仓储接口模块
"""

from .base import IRepository
from .user_repository import IUserRepository
from .project_repository import IProjectRepository

__all__ = [
    "IRepository",
    "IUserRepository",
    "IProjectRepository",
]
