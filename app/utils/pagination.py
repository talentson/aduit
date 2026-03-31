"""
分页工具模块
提供标准化的分页参数和响应格式
"""

from typing import Any, Dict, Generic, List, Optional, TypeVar
from pydantic import BaseModel, Field
from fastapi import Query


T = TypeVar("T")


class PaginationParams:
    """分页参数"""

    def __init__(
        self,
        page: int = Query(1, ge=1, description="页码"),
        page_size: int = Query(20, ge=1, le=100, description="每页数量"),
    ):
        self.page = page
        self.page_size = page_size
        self.offset = (page - 1) * page_size


class PaginatedResponse(BaseModel, Generic[T]):
    """分页响应"""

    items: List[T]
    total: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool
    has_prev: bool

    @classmethod
    def create(
        cls,
        items: List[T],
        total: int,
        page: int,
        page_size: int,
    ) -> "PaginatedResponse[T]":
        total_pages = (total + page_size - 1) // page_size
        return cls(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            has_next=page < total_pages,
            has_prev=page > 1,
        )


def paginate_query(query, pagination: PaginationParams):
    """对SQLAlchemy查询应用分页"""
    return query.offset(pagination.offset).limit(pagination.page_size)


async def paginate_async_query(session, query, pagination: PaginationParams):
    """对异步SQLAlchemy查询应用分页"""
    from sqlalchemy import func, select

    count_query = select(func.count()).select_from(query.subquery())
    total = await session.scalar(count_query)

    paginated_query = query.offset(pagination.offset).limit(pagination.page_size)
    result = await session.execute(paginated_query)
    items = result.scalars().all()

    return items, total


def create_pagination_links(
    base_url: str,
    page: int,
    total_pages: int,
    **extra_params,
) -> Dict[str, Optional[str]]:
    """创建分页链接"""
    params_str = "&".join(f"{k}={v}" for k, v in extra_params.items())
    if params_str:
        params_str = "&" + params_str

    links = {
        "self": f"{base_url}?page={page}{params_str}",
        "first": f"{base_url}?page=1{params_str}",
        "last": f"{base_url}?page={total_pages}{params_str}",
        "prev": f"{base_url}?page={page - 1}{params_str}" if page > 1 else None,
        "next": f"{base_url}?page={page + 1}{params_str}"
        if page < total_pages
        else None,
    }
    return links
