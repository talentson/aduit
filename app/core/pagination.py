"""
分页参数标准化模块
提供统一的分页参数定义和响应格式
"""

from typing import Generic, TypeVar, List, Optional
from pydantic import BaseModel, Field
from fastapi import Query

T = TypeVar("T")


class PaginationParams(BaseModel):
    """标准分页参数
    
    支持两种分页模式:
    1. offset/limit 模式 (默认)
    2. page/page_size 模式
    
    内部统一使用 offset/limit 进行数据库查询
    """
    offset: int = Field(default=0, ge=0, description="偏移量")
    limit: int = Field(default=20, ge=1, le=100, description="每页数量")
    
    @property
    def page(self) -> int:
        """计算当前页码 (从1开始)"""
        return (self.offset // self.limit) + 1
    
    @property
    def page_size(self) -> int:
        """每页数量"""
        return self.limit
    
    @classmethod
    def from_page(cls, page: int = 1, page_size: int = 20) -> "PaginationParams":
        """从页码模式创建分页参数"""
        page = max(1, page)
        page_size = max(1, min(100, page_size))
        return cls(
            offset=(page - 1) * page_size,
            limit=page_size
        )


def get_pagination_params(
    offset: int = Query(0, ge=0, description="偏移量"),
    limit: int = Query(20, ge=1, le=100, description="每页数量")
) -> PaginationParams:
    """FastAPI依赖项: 获取分页参数 (offset/limit模式)"""
    return PaginationParams(offset=offset, limit=limit)


def get_page_params(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页数量")
) -> PaginationParams:
    """FastAPI依赖项: 获取分页参数 (page/page_size模式)"""
    return PaginationParams.from_page(page=page, page_size=page_size)


class PaginatedResponse(BaseModel, Generic[T]):
    """标准分页响应
    
    包含数据和分页元信息
    """
    items: List[T] = Field(default_factory=list, description="数据列表")
    total: int = Field(description="总数量")
    offset: int = Field(description="当前偏移量")
    limit: int = Field(description="每页数量")
    
    @property
    def page(self) -> int:
        """当前页码"""
        return (self.offset // self.limit) + 1
    
    @property
    def page_count(self) -> int:
        """总页数"""
        return (self.total + self.limit - 1) // self.limit if self.limit > 0 else 0
    
    @property
    def has_more(self) -> bool:
        """是否还有更多数据"""
        return self.offset + len(self.items) < self.total
    
    @classmethod
    def create(
        cls,
        items: List[T],
        total: int,
        params: PaginationParams
    ) -> "PaginatedResponse[T]":
        """创建分页响应"""
        return cls(
            items=items,
            total=total,
            offset=params.offset,
            limit=params.limit
        )