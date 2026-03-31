"""
JWT Authentication Module
Handles password hashing, token creation, and validation
"""

import os
from datetime import datetime, timedelta, timezone
from typing import Optional, Union

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import User, UserRole, get_db, Permission, RolePermission, UserPermission
from app.utils.security import input_validator, jwt_manager, password_manager, totp_manager

# OAuth2 scheme
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


# Pydantic schemas
class Token(BaseModel):
    """Token response schema"""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    """Token payload data"""

    user_id: int
    username: str
    role: str


class UserCreate(BaseModel):
    """User creation schema"""

    username: str
    email: str
    password: str
    full_name: Optional[str] = None
    role: UserRole = UserRole.VIEWER


class UserResponse(BaseModel):
    """User response schema"""

    id: int
    username: str
    email: str
    full_name: Optional[str]
    role: UserRole
    is_active: bool
    is_superuser: bool
    created_at: datetime

    class Config:
        from_attributes = True


class UserInDB(UserResponse):
    """User with password hash"""

    hashed_password: str


# Password utilities
def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify password against hash"""
    return password_manager.verify_password(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """Hash password"""
    return password_manager.hash_password(password)


# Token utilities
def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create JWT access token"""
    return jwt_manager.create_access_token(data, expires_delta)


def create_refresh_token(data: dict) -> str:
    """Create JWT refresh token"""
    return jwt_manager.create_refresh_token(data)


def decode_token(token: str) -> Optional[TokenData]:
    """Decode and validate JWT token"""
    payload = jwt_manager.decode_token(token)
    if not payload:
        return None

    user_id: int = payload.get("user_id")
    username: str = payload.get("username")
    role: str = payload.get("role")

    if user_id is None or username is None:
        return None

    return TokenData(user_id=user_id, username=username, role=role)


def get_current_user(
    token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
) -> User:
    """Get current authenticated user"""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    token_data = decode_token(token)
    if token_data is None:
        raise credentials_exception

    # 检查Token是否在黑名单中
    try:
        from app.auth.router import is_token_blacklisted
        jti = token_data.jti if hasattr(token_data, 'jti') else None
        if jti and is_token_blacklisted(jti):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token has been revoked",
                headers={"WWW-Authenticate": "Bearer"},
            )
    except HTTPException:
        raise
    except Exception as e:
        from app.core.logger import logger
        logger.warning(f"Token blacklist check failed: {e}")

    result = db.execute(select(User).where(User.username == token_data.username))
    user = result.scalar_one_or_none()

    if user is None:
        raise credentials_exception

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Inactive user")

    return user


def get_current_active_user(current_user: User = Depends(get_current_user)) -> User:
    """Get current active user"""
    if not current_user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Inactive user")
    return current_user


def require_roles(*roles: UserRole):
    """Dependency to check user roles"""

    def role_checker(user: User = Depends(get_current_active_user)):
        if user.role not in roles and not user.is_superuser:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions"
            )
        return user

    return role_checker


def require_permission(resource: str, action: str):
    """Dependency to check user permissions"""

    def permission_checker(
        user: User = Depends(get_current_active_user),
        db: Session = Depends(get_db)
    ):
        if user.is_superuser:
            return user

        result = db.execute(
            select(Permission)
            .join(UserPermission)
            .where(
                UserPermission.user_id == user.id,
                Permission.resource == resource,
                Permission.action == action
            )
        )
        user_permission = result.scalar_one_or_none()
        
        if user_permission:
            return user

        result = db.execute(
            select(Permission)
            .join(RolePermission)
            .where(
                RolePermission.role == user.role,
                Permission.resource == resource,
                Permission.action == action
            )
        )
        role_permission = result.scalar_one_or_none()
        
        if role_permission:
            return user

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions"
        )

    return permission_checker


# Authentication functions
def authenticate_user(db: Session, username: str, password: str) -> Optional[User]:
    """Authenticate user with username and password"""
    result = db.execute(select(User).where(User.username == username))
    user = result.scalar_one_or_none()

    if not user:
        return None
    if not verify_password(password, user.hashed_password):
        return None

    return user


def create_user_token(user: User) -> Token:
    """Create access and refresh tokens for user"""
    token_data = {"user_id": user.id, "username": user.username, "role": user.role.value}

    access_token = create_access_token(token_data)
    refresh_token = create_refresh_token(token_data)

    return Token(access_token=access_token, refresh_token=refresh_token, token_type="bearer")


def register_user(db: Session, user_data: UserCreate) -> User:
    """Register new user"""
    # Check if username exists
    result = db.execute(select(User).where(User.username == user_data.username))
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Username already registered"
        )

    # Check if email exists
    result = db.execute(select(User).where(User.email == user_data.email))
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered"
        )

    # Create user
    hashed_password = get_password_hash(user_data.password)
    new_user = User(
        username=user_data.username,
        email=user_data.email,
        hashed_password=hashed_password,
        full_name=user_data.full_name,
        role=user_data.role,
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return new_user
