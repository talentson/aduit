"""
项目仓储接口
"""

from abc import abstractmethod
from typing import List, Optional
from datetime import datetime

from .base import IRepository
from app.domain.entities import AuditProject, ProjectStatus


class IProjectRepository(IRepository[AuditProject, int]):
    """项目仓储接口"""
    
    @abstractmethod
    async def get_by_status(self, status: ProjectStatus, skip: int = 0, limit: int = 100) -> List[AuditProject]:
        """根据状态获取项目"""
        pass
    
    @abstractmethod
    async def get_by_creator(self, user_id: int, skip: int = 0, limit: int = 100) -> List[AuditProject]:
        """根据创建者获取项目"""
        pass
    
    @abstractmethod
    async def get_by_assignee(self, user_id: int, skip: int = 0, limit: int = 100) -> List[AuditProject]:
        """根据负责人获取项目"""
        pass
    
    @abstractmethod
    async def search_by_name(self, name: str, skip: int = 0, limit: int = 100) -> List[AuditProject]:
        """根据名称搜索项目"""
        pass
    
    @abstractmethod
    async def get_active_projects(self, skip: int = 0, limit: int = 100) -> List[AuditProject]:
        """获取活跃项目"""
        pass
    
    @abstractmethod
    async def count_by_status(self, status: ProjectStatus) -> int:
        """根据状态统计项目数"""
        pass
