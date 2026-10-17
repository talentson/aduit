"""R52-R55: API 分页与光标工具。

设计:
  - 同时支持 offset (page/page_size) 和 cursor (next_cursor) 模式
  - cursor 模式性能稳定,O(1) 复杂度,适合大数据集
  - 默认 page_size=20, max=100
"""
from __future__ import annotations

import base64
import json
from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageRequest(BaseModel):
    """分页请求参数。"""
    page: int = Field(default=1, ge=1, le=10000, description="页码(1-based)")
    page_size: int = Field(default=20, ge=1, le=100, description="每页数量(1-100)")


class OffsetPaginatedResponse(BaseModel, Generic[T]):
    """Offset 模式分页响应(向后兼容)。"""
    items: list[T]
    total: int
    page: int
    page_size: int
    has_more: bool


def encode_cursor(data: dict) -> str:
    """R52: 编码游标(base64-url 安全的 JSON)。"""
    raw = json.dumps(data, separators=(",", ":"), sort_keys=True)
    return base64.urlsafe_b64encode(raw.encode("utf-8")).rstrip(b"=").decode("ascii")


def decode_cursor(cursor: str) -> dict | None:
    """R52: 解码游标,失败返回 None。"""
    try:
        # 补回 = padding
        padding = "=" * (4 - len(cursor) % 4)
        raw = base64.urlsafe_b64decode(cursor + padding)
        return json.loads(raw)
    except Exception:
        return None


def paginate_offset(items: list, total: int, page: int, page_size: int) -> dict:
    """R52: 构建 offset 分页响应。"""
    total_pages = (total + page_size - 1) // page_size if page_size > 0 else 0
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "has_more": page * page_size < total,
        "total_pages": total_pages,  # R150: 与前端 PaginatedResponse.totalPages 对齐
    }


__all__ = [
    "PageRequest",
    "OffsetPaginatedResponse",
    "encode_cursor",
    "decode_cursor",
    "paginate_offset",
]
