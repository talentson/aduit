"""R181: 平台管理 API — 集成 API Key / Webhook / 通知 / 租户管理。

所有端点需管理员权限(role=admin)。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.api.response import api_success
from app.core.api_keys import (
    APIKey,
    generate_api_key,
    get_api_key_store,
    verify_api_key,
)
from app.core.audit_log import get_audit_logger
from app.core.logging import get_logger
from app.core.notifications import get_notification_center, notify
from app.core.tenants import (
    Tenant,
    TenantLimits,
    get_tenant_registry,
)
from app.core.webhooks import (
    Webhook,
    get_webhook_dispatcher,
    get_webhook_registry,
)

logger = get_logger("audit.admin")
router = APIRouter(tags=["平台管理(管理员)"])


def _require_admin(user: dict) -> None:
    role = user.get("role", "user")
    if role not in ("admin", "superadmin"):
        raise HTTPException(status_code=403, detail="需要管理员权限")


# ─── API Key 管理 ───
class CreateAPIKeyRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    scopes: list[str] = Field(default_factory=lambda: ["read"])
    expires_in_days: int | None = Field(default=None, ge=1, le=365)


class RevokeAPIKeyRequest(BaseModel):
    key_id: str


@router.post("/api-keys", response_model=None)
async def create_api_key(
    body: CreateAPIKeyRequest = Body(...),
    user: dict = Depends(get_current_user),
):
    """R181: 创建 API Key(返回明文一次,仅此可见)。"""
    _require_admin(user)
    ak, plaintext = generate_api_key(
        name=body.name,
        scopes=body.scopes,
        user_id=user.get("id", ""),
        expires_in_days=body.expires_in_days,
    )
    get_api_key_store().add(ak)
    await get_audit_logger().log_action(
        action="create",
        user_id=user.get("id"),
        username=user.get("username"),
        resource=f"api_key:{ak.id}",
        method="POST",
        path="/api/v1/admin/api-keys",
    )
    return api_success(data={
        "key": ak.to_dict(),
        "secret": plaintext,  # 一次性返回,务必保存
        "warning": "请妥善保存 secret,刷新页面后将无法再看到",
    })


@router.get("/api-keys", response_model=None)
async def list_api_keys(user: dict = Depends(get_current_user)):
    """R182: 列出当前用户的 API Key。"""
    _require_admin(user)
    keys = get_api_key_store().list_for_user(user.get("id", ""))
    return api_success(data={
        "items": [k.to_dict() for k in keys],
        "total": len(keys),
    })


@router.post("/api-keys/revoke", response_model=None)
async def revoke_api_key(
    body: RevokeAPIKeyRequest = Body(...),
    user: dict = Depends(get_current_user),
):
    """R183: 撤销 API Key。"""
    _require_admin(user)
    ok = get_api_key_store().revoke(body.key_id)
    return api_success(data={"revoked": ok})


# ─── Webhook 管理 ───
class RegisterWebhookRequest(BaseModel):
    url: str = Field(..., pattern=r"^https?://")
    events: list[str] = Field(..., min_length=1)
    description: str = ""


@router.post("/webhooks", response_model=None)
async def register_webhook(
    body: RegisterWebhookRequest = Body(...),
    user: dict = Depends(get_current_user),
):
    """R184: 注册 Webhook。"""
    _require_admin(user)
    import secrets
    webhook = Webhook(
        url=body.url,
        secret=secrets.token_urlsafe(24),
        events=body.events,
        user_id=user.get("id", ""),
        description=body.description,
    )
    get_webhook_registry().register(webhook)
    return api_success(data={
        "id": webhook.id,
        "url": webhook.url,
        "events": webhook.events,
        "secret": webhook.secret,  # 一次性返回
    })


@router.get("/webhooks", response_model=None)
async def list_webhooks(user: dict = Depends(get_current_user)):
    """R185: 列出 Webhook 订阅。"""
    _require_admin(user)
    items = get_webhook_registry().list_for_user(user.get("id", ""))
    return api_success(data={
        "items": [
            {
                "id": w.id,
                "url": w.url,
                "events": w.events,
                "active": w.active,
                "description": w.description,
            }
            for w in items
        ],
    })


@router.get("/webhooks/{webhook_id}/logs", response_model=None)
async def webhook_logs(
    webhook_id: str,
    user: dict = Depends(get_current_user),
):
    """R186: 查看投递日志。"""
    _require_admin(user)
    logs = get_webhook_registry().get_logs(webhook_id=webhook_id, limit=100)
    return api_success(data={
        "items": [l.to_dict() for l in logs],
        "total": len(logs),
    })


# ─── 通知管理 ───
@router.get("/notifications", response_model=None)
async def list_my_notifications(
    only_unread: bool = False,
    user: dict = Depends(get_current_user),
):
    """R187: 列出我的通知。"""
    notifs = get_notification_center().list_for_user(
        user.get("id", ""), only_unread=only_unread, limit=100
    )
    return api_success(data={
        "items": [n.to_dict() for n in notifs],
        "unread_count": get_notification_center().count_unread(user.get("id", "")),
    })


@router.post("/notifications/mark-read", response_model=None)
async def mark_notification_read(
    body: dict = Body(...),
    user: dict = Depends(get_current_user),
):
    """R188: 标记已读。"""
    notif_id = body.get("id")
    if not notif_id:
        raise HTTPException(status_code=400, detail="缺少 id")
    ok = get_notification_center().mark_read(user.get("id", ""), notif_id)
    return api_success(data={"marked": ok})


# ─── 租户管理 ───
class CreateTenantRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    slug: str = Field(..., pattern=r"^[a-z0-9-]{1,64}$")
    plan: str = Field(default="free")
    limits: dict | None = None


@router.post("/tenants", response_model=None)
async def create_tenant(
    body: CreateTenantRequest = Body(...),
    user: dict = Depends(get_current_user),
):
    """R189: 创建租户(仅超管)。"""
    role = user.get("role", "user")
    if role != "superadmin":
        raise HTTPException(status_code=403, detail="需要超管权限")
    limits = TenantLimits(**(body.limits or {}))
    tenant = Tenant(
        name=body.name,
        slug=body.slug,
        plan=body.plan,
        limits=limits,
    )
    get_tenant_registry().add(tenant)
    return api_success(data=tenant.to_dict())


@router.get("/tenants", response_model=None)
async def list_tenants(user: dict = Depends(get_current_user)):
    """R190: 列出所有租户。"""
    _require_admin(user)
    items = [t.to_dict() for t in get_tenant_registry().list_all()]
    return api_success(data={"items": items, "total": len(items)})


@router.get("/platform-stats", response_model=None)
async def platform_stats(user: dict = Depends(get_current_user)):
    """R191: 平台综合统计。"""
    _require_admin(user)
    return api_success(data={
        "api_keys": get_api_key_store().stats(),
        "webhooks": get_webhook_registry().stats(),
        "notifications": get_notification_center().stats(),
        "tenants": get_tenant_registry().stats(),
    })


__all__ = ["router"]
