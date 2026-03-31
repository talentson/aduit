"""
Authentication Module
Exports JWT authentication and authorization utilities
"""

from app.auth.jwt import (
    Token,
    TokenData,
    UserCreate,
    UserInDB,
    UserResponse,
    UserRole,
    authenticate_user,
    create_access_token,
    create_refresh_token,
    create_user_token,
    decode_token,
    get_current_active_user,
    get_current_user,
    get_password_hash,
    oauth2_scheme,
    register_user,
    require_roles,
    verify_password,
)
from app.database import UserRole

__all__ = [
    # Password utilities
    "verify_password",
    "get_password_hash",
    # Token utilities
    "create_access_token",
    "create_refresh_token",
    "decode_token",
    # Dependencies
    "get_current_user",
    "get_current_active_user",
    "require_roles",
    # Auth functions
    "authenticate_user",
    "create_user_token",
    "register_user",
    # Schemas
    "Token",
    "TokenData",
    "UserCreate",
    "UserResponse",
    "UserInDB",
    # Other
    "oauth2_scheme",
    "UserRole",
]
