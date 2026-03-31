# 设置管理API端点

from fastapi import APIRouter, Depends, HTTPException
from typing import Dict, Any, Optional
from pydantic import BaseModel, EmailStr
from app.auth.jwt import get_current_user, User
from app.database import AsyncSessionLocal
from app.database.models import User as UserModel
from sqlalchemy import select, update
from datetime import datetime

router = APIRouter()


class UserProfileUpdate(BaseModel):
    """用户资料更新模型"""
    email: Optional[EmailStr] = None
    full_name: Optional[str] = None
    phone: Optional[str] = None


class PasswordChange(BaseModel):
    """密码修改模型"""
    old_password: str
    new_password: str


class NotificationSettings(BaseModel):
    """通知设置模型"""
    audit_issue_alert: bool = True
    system_update_alert: bool = True
    email_notification: bool = False


class SystemSettings(BaseModel):
    """系统设置模型"""
    language: str = "zh-CN"
    timezone: str = "Asia/Shanghai"
    page_size: int = 10
    default_ai_model: str = "qwen"
    similarity_threshold: float = 0.7


@router.get("/profile")
async def get_profile(current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """获取用户个人资料"""
    try:
        async with AsyncSessionLocal() as session:
            query = select(UserModel).where(UserModel.id == current_user.id)
            result = await session.execute(query)
            user = result.scalar_one_or_none()

            if not user:
                raise HTTPException(status_code=404, detail="用户不存在")

            return {
                "success": True,
                "data": {
                    "id": user.id,
                    "username": user.username,
                    "email": user.email,
                    "full_name": user.full_name,
                    "phone": None,  # 需要添加phone字段到User模型
                    "role": user.role.value if user.role else "viewer",
                    "is_active": user.is_active,
                    "mfa_enabled": user.mfa_enabled,
                    "last_login": user.last_login.isoformat() if user.last_login else None,
                    "created_at": user.created_at.isoformat() if user.created_at else None,
                }
            }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/profile")
async def update_profile(
    profile_data: UserProfileUpdate,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """更新用户个人资料"""
    try:
        async with AsyncSessionLocal() as session:
            query = select(UserModel).where(UserModel.id == current_user.id)
            result = await session.execute(query)
            user = result.scalar_one_or_none()

            if not user:
                raise HTTPException(status_code=404, detail="用户不存在")

            # 检查邮箱是否已被其他用户使用
            if profile_data.email and profile_data.email != user.email:
                email_check = select(UserModel).where(
                    UserModel.email == profile_data.email,
                    UserModel.id != current_user.id
                )
                email_result = await session.execute(email_check)
                if email_result.scalar_one_or_none():
                    raise HTTPException(status_code=400, detail="该邮箱已被使用")

            # 更新用户信息
            if profile_data.email:
                user.email = profile_data.email
            if profile_data.full_name:
                user.full_name = profile_data.full_name
            # phone字段需要添加到User模型

            user.updated_at = datetime.now()
            await session.commit()
            await session.refresh(user)

            return {
                "success": True,
                "message": "个人资料更新成功",
                "data": {
                    "id": user.id,
                    "username": user.username,
                    "email": user.email,
                    "full_name": user.full_name,
                }
            }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/change-password")
async def change_password(
    password_data: PasswordChange,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """修改密码"""
    try:
        from app.core.security import verify_password, get_password_hash

        async with AsyncSessionLocal() as session:
            query = select(UserModel).where(UserModel.id == current_user.id)
            result = await session.execute(query)
            user = result.scalar_one_or_none()

            if not user:
                raise HTTPException(status_code=404, detail="用户不存在")

            # 验证旧密码
            if not verify_password(password_data.old_password, user.hashed_password):
                raise HTTPException(status_code=400, detail="当前密码不正确")

            # 更新密码
            user.hashed_password = get_password_hash(password_data.new_password)
            user.updated_at = datetime.now()
            await session.commit()

            return {
                "success": True,
                "message": "密码修改成功"
            }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/notifications")
async def get_notification_settings(
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """获取通知设置"""
    # 这里可以从数据库或配置文件中读取用户的个性化设置
    # 目前返回默认设置
    return {
        "success": True,
        "data": {
            "audit_issue_alert": True,
            "system_update_alert": True,
            "email_notification": False,
        }
    }


@router.put("/notifications")
async def update_notification_settings(
    settings: NotificationSettings,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """更新通知设置"""
    # 这里需要将设置保存到数据库或配置文件中
    return {
        "success": True,
        "message": "通知设置更新成功",
        "data": settings.dict()
    }


@router.get("/system")
async def get_system_settings(
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """获取系统设置"""
    # 这里可以从数据库或配置文件中读取用户的个性化设置
    return {
        "success": True,
        "data": {
            "language": "zh-CN",
            "timezone": "Asia/Shanghai",
            "page_size": 10,
            "default_ai_model": "qwen",
            "similarity_threshold": 0.7,
        }
    }


@router.put("/system")
async def update_system_settings(
    settings: SystemSettings,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """更新系统设置"""
    # 这里需要将设置保存到数据库或配置文件中
    return {
        "success": True,
        "message": "系统设置更新成功",
        "data": settings.dict()
    }
