"""R101: 批量操作 API — 知识库条目的批量新增/删除/导入。

设计:
  - 单次请求最多 100 条,超出 400 拒绝
  - 事务一致性:要么全成功,要么全失败
  - 详细返回:成功/失败/错误
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db_transaction
from app.api.response import api_success
from app.core.audit_log import get_audit_logger
from app.core.logging import get_logger
from app.infrastructure.repositories.repository import KnowledgeRepository

logger = get_logger("audit.bulk")
router = APIRouter(tags=["knowledge-bulk"])


class BulkCreateItem(BaseModel):
    title: str = Field(..., min_length=1, max_length=500)
    content: str = Field(..., min_length=1, max_length=50000)
    category: str = Field(default="general", max_length=100)


class BulkCreateRequest(BaseModel):
    items: list[BulkCreateItem] = Field(..., min_length=1, max_length=100)


class BulkCreateResponse(BaseModel):
    success: int
    failed: int
    ids: list[str]
    errors: list[dict[str, Any]] = Field(default_factory=list)


@router.post("/create", response_model=None)
async def bulk_create(
    body: BulkCreateRequest = Body(...),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """R101: 批量创建知识库条目。"""
    repo = KnowledgeRepository()
    created = await repo.bulk_create(
        session,
        [item.model_dump() for item in body.items],
    )
    await session.flush()
    ids = [item.id for item in created]

    # 审计
    audit = get_audit_logger()
    await audit.log_action(
        action="create",
        user_id=user.get("id"),
        username=user.get("username"),
        resource=f"knowledge_bulk:{len(ids)}",
        method="POST",
        path="/api/v1/knowledge-bulk/create",
        status_code=200,
        extra={"count": len(ids)},
    )

    return api_success(data=BulkCreateResponse(
        success=len(ids),
        failed=0,
        ids=ids,
    ).model_dump())


class BulkDeleteRequest(BaseModel):
    ids: list[str] = Field(..., min_length=1, max_length=100)

    @field_validator("ids")
    @classmethod
    def _validate_ids(cls, v: list[str]) -> list[str]:
        # 过滤空串
        return [x for x in v if x and isinstance(x, str)]


@router.post("/delete", response_model=None)
async def bulk_delete(
    body: BulkDeleteRequest = Body(...),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """R101: 批量删除知识库条目。"""
    repo = KnowledgeRepository()
    deleted = await repo.bulk_delete(session, body.ids)

    audit = get_audit_logger()
    await audit.log_action(
        action="delete",
        user_id=user.get("id"),
        username=user.get("username"),
        resource=f"knowledge_bulk:{deleted}",
        method="POST",
        path="/api/v1/knowledge-bulk/delete",
        status_code=200,
        extra={"requested": len(body.ids), "deleted": deleted},
    )

    return api_success(data={
        "requested": len(body.ids),
        "deleted": deleted,
    })


__all__ = ["router"]
