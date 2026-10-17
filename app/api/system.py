from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, get_db_transaction, require_admin, require_metrics_access
from app.api.response import api_success
from app.api.schemas import PaginatedResponse
from app.core.config import get_settings
from app.core.exceptions import AppError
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

    updated_by = str(safe_uuid(user.get("id"))) if safe_uuid(user.get("id")) else None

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


@router.get(
    "/metrics",
    summary="Prometheus metrics",
    description="Prometheus 文本格式指标端点（受 require_metrics_access 保护）",
    dependencies=[Depends(require_metrics_access)],
)
async def prometheus_metrics(request: Request):
    """Prometheus 指标端点 - 暴露 HTTP 请求计数、延迟、错误、慢请求。

    路径加入限流白名单,不计入 IP 全局限流。
    """
    from app.core.metrics import metrics as _metrics

    return PlainTextResponse(
        content=_metrics.render_prometheus(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )


@router.get("/config", summary="获取公共系统配置")
async def get_public_config(
    request: Request,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """获取公共系统配置 — 需登录,供前端初始化使用。

    返回安全的公开配置项,不包含敏感信息。
    """
    try:
        settings = get_settings()

        config = {
            "default_audit_type": "financial",
            "max_upload_size": 50 * 1024 * 1024,
            "session_timeout": 3600,
            "llm_provider": getattr(settings, "llm_provider", "auto"),
            "version": _read_app_version(),
            "env": settings.env,
            "debug": settings.debug,
        }

        try:
            result = await session.execute(
                select(SystemSetting).where(SystemSetting.key.like("public_config:%"))
            )
            for setting in result.scalars().all():
                key = setting.key.replace("public_config:", "", 1)
                try:
                    import json
                    config[key] = json.loads(setting.value)
                except AppError:
                    raise
                except Exception:
                    config[key] = setting.value
        except AppError:
            raise
        except Exception:
            pass

        return api_success(data=config)
    except AppError:
        raise
    except Exception as e:
        from app.core.logging import get_logger
        logger = get_logger("audit.system_api")
        logger.error("获取公共配置失败: %s", e, exc_info=True)
        raise HTTPException(500, "获取系统配置失败")


def _read_app_version() -> str:
    """读取应用版本号。"""
    try:
        import tomllib
        from pathlib import Path
        candidate = Path(__file__).resolve().parent.parent.parent / "pyproject.toml"
        if candidate.exists():
            with open(candidate, "rb") as f:
                data = tomllib.load(f)
            return data.get("project", {}).get("version", "7.0.0")
    except AppError:
        raise
    except Exception:
        pass
    return "7.0.0"
