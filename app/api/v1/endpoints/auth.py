"""
认证API端点
"""

from datetime import timedelta
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field

from app.services.interfaces import IUserService
from app.api.deps import get_user_service, get_current_user
from app.domain.entities import User, UserRole
from app.core.config import settings
from app.core.exceptions import AuthenticationException, ValidationException

router = APIRouter(prefix="/auth", tags=["认证"])


class UserRegisterRequest(BaseModel):
    """用户注册请求"""
    username: str = Field(..., min_length=3, max_length=50, description="用户名")
    email: EmailStr = Field(..., description="邮箱")
    password: str = Field(..., min_length=6, max_length=100, description="密码")
    
    class Config:
        json_schema_extra = {
            "example": {
                "username": "john_doe",
                "email": "john@example.com",
                "password": "securepassword123"
            }
        }


class UserLoginRequest(BaseModel):
    """用户登录请求"""
    username: str = Field(..., description="用户名")
    password: str = Field(..., description="密码")
    
    class Config:
        json_schema_extra = {
            "example": {
                "username": "john_doe",
                "password": "securepassword123"
            }
        }


class TokenResponse(BaseModel):
    """Token响应"""
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: dict


class UserResponse(BaseModel):
    """用户响应"""
    id: int
    username: str
    email: str
    role: str
    is_active: bool
    is_superuser: bool
    created_at: Optional[str]
    last_login: Optional[str]


class ApiResponse(BaseModel):
    """标准API响应"""
    success: bool
    data: Optional[dict] = None
    message: str
    error: Optional[dict] = None


def create_access_token(user_id: int) -> str:
    """创建JWT访问令牌"""
    from jose import jwt
    from datetime import datetime
    
    expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode = {"sub": str(user_id), "exp": expire}
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return encoded_jwt


@router.post("/register", response_model=ApiResponse, status_code=status.HTTP_201_CREATED)
async def register(
    request: UserRegisterRequest,
    user_service: IUserService = Depends(get_user_service)
) -> ApiResponse:
    """
    用户注册
    
    - **username**: 用户名（3-50字符，只能包含字母、数字、下划线）
    - **email**: 有效的邮箱地址
    - **password**: 密码（至少6个字符）
    """
    try:
        user = await user_service.register(
            username=request.username,
            email=request.email,
            password=request.password,
            role=UserRole.VIEWER
        )
        
        return ApiResponse(
            success=True,
            data={
                "user": {
                    "id": user.id,
                    "username": user.username,
                    "email": user.email,
                    "role": user.role.value,
                    "created_at": user.created_at.isoformat() if user.created_at else None
                }
            },
            message="注册成功",
            error=None
        )
    except ValidationException as e:
        raise HTTPException(status_code=400, detail=e.message)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/login", response_model=ApiResponse)
async def login(
    request: UserLoginRequest,
    user_service: IUserService = Depends(get_user_service)
) -> ApiResponse:
    """
    用户登录
    
    - **username**: 用户名
    - **password**: 密码
    
    成功返回JWT访问令牌
    """
    try:
        user = await user_service.authenticate(
            username=request.username,
            password=request.password
        )
        
        access_token = create_access_token(user.id)
        
        return ApiResponse(
            success=True,
            data={
                "access_token": access_token,
                "token_type": "bearer",
                "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
                "user": {
                    "id": user.id,
                    "username": user.username,
                    "email": user.email,
                    "role": user.role.value,
                    "is_active": user.is_active,
                    "last_login": user.last_login.isoformat() if user.last_login else None
                }
            },
            message="登录成功",
            error=None
        )
    except AuthenticationException as e:
        raise HTTPException(status_code=401, detail=e.message)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/me", response_model=ApiResponse)
async def get_current_user_info(
    current_user: User = Depends(get_current_user)
) -> ApiResponse:
    """获取当前登录用户信息"""
    return ApiResponse(
        success=True,
        data={
            "user": {
                "id": current_user.id,
                "username": current_user.username,
                "email": current_user.email,
                "role": current_user.role.value,
                "is_active": current_user.is_active,
                "is_superuser": current_user.is_superuser,
                "created_at": current_user.created_at.isoformat() if current_user.created_at else None,
                "last_login": current_user.last_login.isoformat() if current_user.last_login else None
            }
        },
        message="获取成功",
        error=None
    )


@router.post("/refresh", response_model=ApiResponse)
async def refresh_token(
    current_user: User = Depends(get_current_user)
) -> ApiResponse:
    """刷新访问令牌"""
    access_token = create_access_token(current_user.id)
    
    return ApiResponse(
        success=True,
        data={
            "access_token": access_token,
            "token_type": "bearer",
            "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
        },
        message="刷新成功",
        error=None
    )
