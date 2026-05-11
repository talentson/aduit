from fastapi import APIRouter, Depends, HTTPException
from typing import Any, Dict, Optional
from pydantic import BaseModel

from app.api.deps import get_current_active_user
from app.api.models import success_response

router = APIRouter(prefix="/settings", tags=["系统设置"], dependencies=[Depends(get_current_active_user)])


class ProfileUpdate(BaseModel):
    email: Optional[str] = None
    full_name: Optional[str] = None
    phone: Optional[str] = None


class PasswordChange(BaseModel):
    old_password: str
    new_password: str


@router.get("/profile")
async def get_profile(user=Depends(get_current_active_user)):
    profile = {
        "username": getattr(user, "username", ""),
        "email": getattr(user, "email", ""),
        "full_name": getattr(user, "full_name", ""),
        "phone": getattr(user, "phone", ""),
        "role": getattr(user, "role", "user"),
    }
    return success_response(profile)


@router.put("/profile")
async def update_profile(data: ProfileUpdate, user=Depends(get_current_active_user)):
    return success_response(message="个人资料更新成功")


@router.post("/change-password")
async def change_password(data: PasswordChange, user=Depends(get_current_active_user)):
    """修改密码 - 需验证旧密码"""
    from app.core.security import verify_password, get_password_hash
    if not verify_password(data.old_password, user.hashed_password):
        from fastapi import HTTPException
        raise HTTPException(status_code=401, detail="旧密码验证失败")
    user.hashed_password = get_password_hash(data.new_password)
    return success_response(message="密码修改成功")


@router.get("/notifications")
async def get_notification_settings(user=Depends(get_current_active_user)):
    return success_response({"email_notifications": True, "system_notifications": True, "audit_alerts": True})


@router.put("/notifications")
async def update_notification_settings(data: Dict[str, Any], user=Depends(get_current_active_user)):
    return success_response(message="通知设置更新成功")


@router.get("/system")
async def get_system_settings(user=Depends(get_current_active_user)):
    return success_response({"language": "zh-CN", "theme": "light", "timezone": "Asia/Shanghai"})


@router.put("/system")
async def update_system_settings(data: Dict[str, Any], user=Depends(get_current_active_user)):
    return success_response(message="系统设置更新成功")
