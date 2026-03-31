"""
Authentication API Routes
Handles login, registration, token refresh, and logout
"""

import os
import time
import threading
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status, Request, Body
from sqlalchemy.orm import Session

from app.auth.jwt import (
    Token,
    UserCreate,
    UserResponse,
    authenticate_user,
    create_access_token,
    create_refresh_token,
    create_user_token,
    decode_token,
    get_current_user,
    get_password_hash,
    register_user,
)
from app.utils.security import totp_manager
from app.database import User, get_db
from app.core.audit_log import audit_logger

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])

# 内存 Token 黑名单: {jti: expire_timestamp}
TOKEN_BLACKLIST: dict[str, float] = {}
_blacklist_lock = threading.Lock()
_redis_client = None


def _get_redis_client():
    global _redis_client
    if _redis_client is None:
        redis_url = os.getenv("REDIS_URL")
        if redis_url:
            import redis
            _redis_client = redis.from_url(redis_url, decode_responses=True)
    return _redis_client


def _clean_expired_blacklist():
    """清理内存中过期的 token 黑名单条目"""
    now = time.time()
    expired = [jti for jti, exp in TOKEN_BLACKLIST.items() if exp < now]
    for jti in expired:
        del TOKEN_BLACKLIST[jti]


def is_token_blacklisted(jti: str) -> bool:
    with _blacklist_lock:
        _clean_expired_blacklist()
        return jti in TOKEN_BLACKLIST


def blacklist_token(jti: str, exp: int):
    """将 token 加入黑名单，exp 用于设置 Redis 过期时间"""
    with _blacklist_lock:
        TOKEN_BLACKLIST[jti] = float(exp)
        _clean_expired_blacklist()
    redis_client = _get_redis_client()
    if redis_client:
        redis_client.sadd("token_blacklist", jti)
        # 设置黑名单过期时间，避免无限增长
        ttl = max(0, exp - int(time.time()))
        if ttl > 0:
            redis_client.expire("token_blacklist", ttl)


@router.post("/login")
def login(
    request: Request,
    username: str = Body(...),
    password: str = Body(...),
    db: Session = Depends(get_db)
):
    """
    OAuth2 compatible token login

    Use username as username and password as password
    """
    # 获取IP地址和用户代理
    ip_address = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("user-agent", "unknown")
    
    user = authenticate_user(db, username, password)

    if not user:
        # 记录登录失败事件
        audit_logger.log_security_event(
            event_type="LOGIN_FAILURE",
            severity="HIGH",
            message=f"Failed login attempt for username: {username}",
            ip_address=ip_address,
            user_agent=user_agent,
            details={"username": username}
        )
        
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Update last login
    user.last_login = datetime.now(timezone.utc)
    db.commit()

    # 记录登录成功事件
    audit_logger.log_security_event(
        event_type="LOGIN_SUCCESS",
        severity="INFO",
        message=f"User logged in: {user.username}",
        user_id=user.id,
        username=user.username,
        ip_address=ip_address,
        user_agent=user_agent,
        details={"user_id": user.id, "role": user.role.value}
    )

    # Check if MFA is enabled
    if user.mfa_enabled and user.mfa_secret:
        return {
            "requires_mfa": True,
            "user_id": user.id,
            "username": user.username
        }
    else:
        return create_user_token(user)


@router.post("/register", response_model=UserResponse)
def register(
    request: Request,
    user_data: UserCreate, 
    db: Session = Depends(get_db)
):
    """Register new user"""
    # 获取IP地址和用户代理
    ip_address = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("user-agent", "unknown")
    
    try:
        user = register_user(db, user_data)
        
        # 记录注册成功事件
        audit_logger.log_security_event(
            event_type="REGISTER_SUCCESS",
            severity="INFO",
            message=f"New user registered: {user.username}",
            user_id=user.id,
            username=user.username,
            ip_address=ip_address,
            user_agent=user_agent,
            details={"email": user.email, "role": user.role.value}
        )
        
        return user
    except HTTPException as e:
        # 记录注册失败事件
        audit_logger.log_security_event(
            event_type="REGISTER_FAILURE",
            severity="MEDIUM",
            message=f"Failed registration attempt for username: {user_data.username}",
            ip_address=ip_address,
            user_agent=user_agent,
            details={"username": user_data.username, "email": user_data.email, "error": str(e)}
        )
        raise
    except Exception as e:
        # 记录注册失败事件
        audit_logger.log_security_event(
            event_type="REGISTER_FAILURE",
            severity="MEDIUM",
            message=f"Failed registration attempt for username: {user_data.username}",
            ip_address=ip_address,
            user_agent=user_agent,
            details={"username": user_data.username, "email": user_data.email, "error": str(e)}
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/refresh", response_model=Token)
def refresh_token(refresh_token: str):
    """Refresh access token using refresh token"""
    from app.auth.jwt import decode_token

    token_data = decode_token(refresh_token)
    if not token_data or token_data.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Create new tokens
    token_data_dict = {
        "user_id": token_data.user_id,
        "username": token_data.username,
        "role": token_data.role,
    }

    new_access_token = create_access_token(token_data_dict)
    new_refresh_token = create_refresh_token(token_data_dict)

    return Token(
        access_token=new_access_token, refresh_token=new_refresh_token, token_type="bearer"
    )


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    """Get current user info"""
    return current_user


@router.post("/logout")
def logout(
    request: Request,
    current_user: User = Depends(get_current_user)
):
    """Logout current user"""
    ip_address = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("user-agent", "unknown")

    audit_logger.log_security_event(
        event_type="LOGOUT",
        severity="INFO",
        message=f"User logged out: {current_user.username}",
        user_id=current_user.id,
        username=current_user.username,
        ip_address=ip_address,
        user_agent=user_agent
    )

    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:]
        try:
            payload = decode_token(token)
            jti = payload.get("jti")
            exp = payload.get("exp", 0)
            if jti:
                blacklist_token(jti, int(exp))
        except Exception:
            pass

    return {"message": "Successfully logged out"}


@router.post("/change-password")
def change_password(
    request: Request,
    old_password: str = Body(..., embed=True),
    new_password: str = Body(..., embed=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Change user password"""
    # 获取IP地址和用户代理
    ip_address = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("user-agent", "unknown")
    
    from app.auth.jwt import get_password_hash, verify_password

    if not verify_password(old_password, current_user.hashed_password):
        # 记录密码修改失败事件
        audit_logger.log_security_event(
            event_type="PASSWORD_CHANGE_FAILURE",
            severity="MEDIUM",
            message=f"Failed password change attempt for user: {current_user.username}",
            user_id=current_user.id,
            username=current_user.username,
            ip_address=ip_address,
            user_agent=user_agent,
            details={"error": "Incorrect old password"}
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Incorrect old password"
        )

    current_user.hashed_password = get_password_hash(new_password)
    db.commit()

    # 记录密码修改成功事件
    audit_logger.log_security_event(
        event_type="PASSWORD_CHANGE_SUCCESS",
        severity="INFO",
        message=f"Password changed for user: {current_user.username}",
        user_id=current_user.id,
        username=current_user.username,
        ip_address=ip_address,
        user_agent=user_agent
    )

    return {"message": "Password changed successfully"}


@router.post("/admin/create-user", response_model=UserResponse)
def admin_create_user(
    user_data: UserCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Admin only: Create new user"""
    from app.auth.jwt import UserRole

    if not current_user.is_superuser and current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Only admins can create users"
        )

    try:
        user = register_user(db, user_data)
        return user
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/mfa/verify", response_model=Token)
def verify_mfa(
    user_id: int = Body(...),
    token: str = Body(...),
    db: Session = Depends(get_db)
):
    """
    Verify MFA token and return access tokens
    """
    if not user_id or not token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="user_id and token are required"
        )
    # Get user
    from sqlalchemy import select
    result = db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found"
        )

    # Verify TOTP token
    if not totp_manager.verify_totp(user.mfa_secret, token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid MFA token"
        )

    return create_user_token(user)


@router.post("/mfa/verify-recovery")
def verify_recovery_code(
    user_id: int = Body(...),
    recovery_code: str = Body(...),
    db: Session = Depends(get_db)
):
    """
    Verify recovery code and return access tokens
    """
    # Get user
    from sqlalchemy import select
    result = db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found"
        )

    # Verify recovery code
    if not totp_manager.verify_recovery_code(user.mfa_recovery_codes, recovery_code):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid recovery code"
        )

    # Remove used recovery code
    user.mfa_recovery_codes.remove(recovery_code)
    db.commit()

    return create_user_token(user)


@router.post("/mfa/setup")
def setup_mfa(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Setup MFA for current user
    """
    # Generate secret and recovery codes
    secret = totp_manager.generate_secret()
    recovery_codes = totp_manager.generate_recovery_codes()

    # Update user
    current_user.mfa_secret = secret
    current_user.mfa_recovery_codes = recovery_codes
    # Don't enable MFA yet - user needs to verify first

    db.commit()

    # Generate QR code URL
    qr_code_url = totp_manager.generate_qr_code_url(secret, current_user.email)

    return {
        "secret": secret,
        "qr_code_url": qr_code_url,
        "recovery_codes": recovery_codes,
        "message": "Please scan the QR code with your authenticator app and verify the setup"
    }


@router.post("/mfa/enable")
def enable_mfa(
    token: str = Body(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Enable MFA after verification
    """
    if not current_user.mfa_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="MFA not set up"
        )

    # Verify token
    if not totp_manager.verify_totp(current_user.mfa_secret, token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid MFA token"
        )

    # Enable MFA
    current_user.mfa_enabled = True
    db.commit()

    return {"message": "MFA enabled successfully"}


@router.post("/mfa/disable")
def disable_mfa(
    password: str = Body(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Disable MFA for current user
    """
    from app.auth.jwt import verify_password

    # Verify password
    if not verify_password(password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect password"
        )

    # Disable MFA
    current_user.mfa_enabled = False
    current_user.mfa_secret = None
    current_user.mfa_recovery_codes = []
    db.commit()

    return {"message": "MFA disabled successfully"}
