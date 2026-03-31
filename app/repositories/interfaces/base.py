"""
仓储基类接口
定义所有仓储的通用接口
"""

from abc import ABC, abstractmethod
from typing import TypeVar, Generic, List, Optional, Any

T = TypeVar('T')
ID = TypeVar('ID')


class IRepository(ABC, Generic[T, ID]):
    """仓储接口基类"""
    
    @abstractmethod
    async def get_by_id(self, id: ID) -> Optional[T]:
        """根据ID获取实体"""
        pass
    
    @abstractmethod
    async def get_all(self, skip: int = 0, limit: int = 100) -> List[T]:
        """获取所有实体（分页）"""
        pass
    
    @abstractmethod
    async def create(self, entity: T) -> T:
        """创建实体"""
        pass
    
    @abstractmethod
    async def update(self, entity: T) -> T:
        """更新实体"""
        pass
    
    @abstractmethod
    async def delete(self, id: ID) -> bool:
        """删除实体"""
        pass
    
    @abstractmethod
    async def exists(self, id: ID) -> bool:
        """检查实体是否存在"""
        pass
    
    @abstractmethod
    async def count(self) -> int:
        """获取实体总数"""
        pass
