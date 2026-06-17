from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_db_transaction, require_admin
from app.api.response import api_success
from app.api.schemas import PaginatedResponse
from app.core.utils import safe_uuid
from app.infrastructure.models import SystemSetting

router = APIRouter(tags=["system_settings"])


class SystemSettingCreate(BaseModel):
    key: str = Field(..., min_length=1, max_length=255)
    value: str = Field(..., min_length=1, max_length=10000)
    description: str | None = Field(default=None, max_length=2000)


class SystemSettingUpdate(BaseModel):
    value: str = Field(..., min_length=1, max_length=10000)
    description: str | None = Field(default=None, max_length=2000)


class SystemSettingResponse(BaseModel):
    id: str
    key: str
    value: str
    description: str | None = None
    updated_by: str | None = None
    created_at: str | None = None
    updated_at: str | None = None

    model_config = {"from_attributes": True}


def _setting_to_response(setting: SystemSetting) -> dict:
    return {
        "id": str(setting.id),
        "key": setting.key,
        "value": setting.value,
        "description": setting.description,
        "updated_by": str(setting.updated_by) if setting.updated_by else None,
        "created_at": setting.created_at.isoformat() if setting.created_at else None,
        "updated_at": setting.updated_at.isoformat() if setting.updated_at else None,
    }


@router.get("/settings")
async def list_settings(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(get_db),
    user: dict = Depends(require_admin),
):
    count_q = select(func.count(SystemSetting.id))
    total = (await session.execute(count_q)).scalar_one()

    result = await session.execute(
        select(SystemSetting)
        .order_by(SystemSetting.key.asc())
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    items = [_setting_to_response(r) for r in result.scalars().all()]
    return api_success(data=PaginatedResponse.of(items=items, total=total, page=page, page_size=page_size).model_dump())


@router.get("/settings/{key}")
async def get_setting(
    request: Request,
    key: str,
    session: AsyncSession = Depends(get_db),
    user: dict = Depends(require_admin),
):
    result = await session.execute(
        select(SystemSetting).where(SystemSetting.key == key)
    )
    setting = result.scalar_one_or_none()
    if not setting:
        raise HTTPException(404, f"系统设置 '{key}' 不存在")
    return api_success(data=_setting_to_response(setting))


@router.put("/settings/{key}")
async def upsert_setting(
    request: Request,
    key: str,
    payload: SystemSettingUpdate,
    user: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_transaction),
):
    result = await session.execute(
        select(SystemSetting).where(SystemSetting.key == key)
    )
    setting = result.scalar_one_or_none()

    updated_by = safe_uuid(user.get("id"))

    if setting:
        setting.value = payload.value
        setting.description = payload.description
        if updated_by:
            setting.updated_by = updated_by
    else:
        setting = SystemSetting(
            id=str(uuid.uuid4()),
            key=key,
            value=payload.value,
            description=payload.description,
            updated_by=updated_by,
        )
        session.add(setting)

    await session.flush()
    return api_success(data=_setting_to_response(setting))


@router.delete("/settings/{key}")
async def delete_setting(
    request: Request,
    key: str,
    user: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_db_transaction),
):
    result = await session.execute(
        select(SystemSetting).where(SystemSetting.key == key)
    )
    setting = result.scalar_one_or_none()
    if not setting:
        raise HTTPException(404, f"系统设置 '{key}' 不存在")
    await session.delete(setting)
    await session.flush()
    return api_success(data={"deleted": True, "key": key})


@router.get("/metrics", summary="Prometheus metrics", description="Prometheus 文本格式指标端点")
async def prometheus_metrics(request: Request):
    """Prometheus 指标端点 - 暴露 HTTP 请求计数、延迟、错误、慢请求。

    路径加入限流白名单,不计入 IP 全局限流。
    """
    from app.core.metrics import metrics as _metrics

    return PlainTextResponse(
        content=_metrics.render_prometheus(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )