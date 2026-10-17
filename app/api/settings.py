"""用户设置 API — 通知偏好与界面设置。

前端 settings.ts 调用的端点:
  GET/PUT /settings/notifications  — 通知偏好
  GET/PUT /settings/system         — 界面/系统偏好

设计:
  - 用户级设置,存储在 SystemSetting 表中,key 格式: user_settings:{user_id}:{category}
  - 无需 admin 权限,用户只能管理自己的设置
  - 默认值在 _DEFAULT_* 中定义
"""
from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db_transaction
from app.api.response import api_success
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.infrastructure.models import SystemSetting

logger = get_logger("audit.settings_api")

router = APIRouter()


# ─── 默认值 ───

_DEFAULT_NOTIFICATION_SETTINGS: dict = {
    "email_notifications": True,
    "in_app_notifications": True,
    "audit_task_assigned": True,
    "audit_task_completed": True,
    "evidence_created": True,
    "report_generated": True,
    "workpaper_reviewed": True,
    "system_maintenance": False,
}

_DEFAULT_SYSTEM_SETTINGS: dict = {
    "theme": "light",
    "language": "zh-CN",
    "timezone": "Asia/Shanghai",
    "date_format": "YYYY-MM-DD",
    "page_size": 20,
    "auto_save_draft": True,
    "show_tutorial": True,
}


# ─── Schemas ───

class NotificationSettings(BaseModel):
    """通知偏好设置。"""
    email_notifications: bool = Field(default=True, description="邮件通知")
    in_app_notifications: bool = Field(default=True, description="站内通知")
    audit_task_assigned: bool = Field(default=True, description="审计任务分配通知")
    audit_task_completed: bool = Field(default=True, description="审计任务完成通知")
    evidence_created: bool = Field(default=True, description="证据创建通知")
    report_generated: bool = Field(default=True, description="报告生成通知")
    workpaper_reviewed: bool = Field(default=True, description="工作底稿审核通知")
    system_maintenance: bool = Field(default=False, description="系统维护通知")


class UpdateNotificationSettingsRequest(BaseModel):
    """更新通知偏好 — 所有字段可选。"""
    email_notifications: bool | None = None
    in_app_notifications: bool | None = None
    audit_task_assigned: bool | None = None
    audit_task_completed: bool | None = None
    evidence_created: bool | None = None
    report_generated: bool | None = None
    workpaper_reviewed: bool | None = None
    system_maintenance: bool | None = None


class SystemSettings(BaseModel):
    """系统/界面偏好设置。"""
    theme: str = Field(default="light", description="主题: light/dark/auto")
    language: str = Field(default="zh-CN", description="语言")
    timezone: str = Field(default="Asia/Shanghai", description="时区")
    date_format: str = Field(default="YYYY-MM-DD", description="日期格式")
    page_size: int = Field(default=20, ge=5, le=100, description="默认分页大小")
    auto_save_draft: bool = Field(default=True, description="自动保存草稿")
    show_tutorial: bool = Field(default=True, description="显示教程提示")


class UpdateSystemSettingsRequest(BaseModel):
    """更新系统偏好 — 所有字段可选。"""
    theme: str | None = Field(default=None, description="主题: light/dark/auto")
    language: str | None = Field(default=None, description="语言")
    timezone: str | None = Field(default=None, description="时区")
    date_format: str | None = Field(default=None, description="日期格式")
    page_size: int | None = Field(default=None, ge=5, le=100, description="默认分页大小")
    auto_save_draft: bool | None = Field(default=None, description="自动保存草稿")
    show_tutorial: bool | None = Field(default=None, description="显示教程提示")


# ─── 辅助函数 ───

async def _get_user_setting(session: AsyncSession, user_id: str, category: str) -> dict:
    """从 SystemSetting 表读取用户设置,不存在则返回默认值。"""
    key = f"user_settings:{user_id}:{category}"
    result = await session.execute(
        select(SystemSetting).where(SystemSetting.key == key)
    )
    setting = result.scalar_one_or_none()
    if not setting:
        # 返回默认值
        if category == "notifications":
            return _DEFAULT_NOTIFICATION_SETTINGS.copy()
        elif category == "system":
            return _DEFAULT_SYSTEM_SETTINGS.copy()
        return {}
    # 解析存储的 JSON
    import json
    try:
        return json.loads(setting.value)
    except AppError:
        raise
    except Exception:
        # 存储值不是合法 JSON,返回默认值
        logger.warning("用户设置解析失败,返回默认值: key=%s", key)
        if category == "notifications":
            return _DEFAULT_NOTIFICATION_SETTINGS.copy()
        elif category == "system":
            return _DEFAULT_SYSTEM_SETTINGS.copy()
        return {}


async def _save_user_setting(session: AsyncSession, user_id: str, category: str, value: dict) -> None:
    """保存用户设置到 SystemSetting 表(upsert 语义)。"""
    import json
    key = f"user_settings:{user_id}:{category}"
    result = await session.execute(
        select(SystemSetting).where(SystemSetting.key == key)
    )
    setting = result.scalar_one_or_none()
    json_value = json.dumps(value, ensure_ascii=False)
    if setting:
        setting.value = json_value
    else:
        new_setting = SystemSetting(
            key=key,
            value=json_value,
            description=f"用户 {user_id} 的 {category} 设置",
        )
        session.add(new_setting)
    await session.flush()


def _merge_dict(base: dict, updates: dict) -> dict:
    """将 updates 中的非 None 字段合并到 base。"""
    result = base.copy()
    for k, v in updates.items():
        if v is not None:
            result[k] = v
    return result


# ─── 路由 ───

@router.get("/notifications", summary="获取通知偏好设置")
async def get_notification_settings(
    request: Request,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """获取当前用户的通知偏好设置。"""
    settings = await _get_user_setting(session, user["id"], "notifications")
    return api_success(data=settings)


@router.put("/notifications", summary="更新通知偏好设置")
async def update_notification_settings(
    request: Request,
    body: UpdateNotificationSettingsRequest = Body(default_factory=UpdateNotificationSettingsRequest),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """更新当前用户的通知偏好设置(部分更新)。"""
    current = await _get_user_setting(session, user["id"], "notifications")
    # 仅更新非 None 字段
    updates = body.model_dump(exclude_none=True)
    merged = _merge_dict(current, updates)
    await _save_user_setting(session, user["id"], "notifications", merged)
    logger.info("通知偏好已更新: user_id=%s fields=%s", user["id"], list(updates.keys()))
    return api_success(data=merged)


@router.get("/system", summary="获取系统/界面偏好设置")
async def get_system_settings(
    request: Request,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """获取当前用户的系统/界面偏好设置。"""
    settings = await _get_user_setting(session, user["id"], "system")
    return api_success(data=settings)


@router.put("/system", summary="更新系统/界面偏好设置")
async def update_system_settings(
    request: Request,
    body: UpdateSystemSettingsRequest = Body(default_factory=UpdateSystemSettingsRequest),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """更新当前用户的系统/界面偏好设置(部分更新)。"""
    current = await _get_user_setting(session, user["id"], "system")
    updates = body.model_dump(exclude_none=True)
    merged = _merge_dict(current, updates)
    await _save_user_setting(session, user["id"], "system", merged)
    logger.info("系统偏好已更新: user_id=%s fields=%s", user["id"], list(updates.keys()))
    return api_success(data=merged)
