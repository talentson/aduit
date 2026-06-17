"""认证 API - 统一入口。

设计原则:
  - 单一 token 构造入口 (_build_token_pair)
  - ID 处理统一走 to_uuid_str
  - 时间侧信道防护: 不论用户是否存在都执行 bcrypt
  - 完整日志记录
  - 暴力破解防护 (R93): 登录失败计数 + 自动锁定
  - 令牌吊销 (R92): logout 时吊销 jti

注意: 此模块不使用 `from __future__ import annotations`。
原因: FastAPI 0.115 + Pydantic 2.12 组合下,PEP 563 延迟注解
     会导致嵌套 Pydantic 模型在 OpenAPI schema 生成时被解析为
     ForwardRef,触发 PydanticUserError。
     显式注解 (无 PEP 563) 可让 Pydantic 在定义时即获取真实类型。
"""
import uuid

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, get_db_transaction
from app.api.response import api_success
from app.core.brute_force import get_guard
from app.core.config import Settings, get_settings
from app.core.limiter import limiter
from app.core.logging import get_logger
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    validate_password_strength,
    verify_password,
)
from app.core.token_blacklist import get_blacklist
# R61: 审计日志 — 延迟导入,避免模块缺失导致整个 auth 模块崩溃
# 原始: from app.core.audit_log import get_audit_logger
# 改为在函数内部按需导入,见 login() 端点中的 _get_audit_logger()
from app.core.utils import to_uuid_str
from app.infrastructure.models import User
from app.api.rate_limits import TIER_LOGIN


logger = get_logger("audit.auth")
router = APIRouter()


# ─── Schemas ───
class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_]+$")
    email: EmailStr = Field(..., max_length=255)
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def _validate_password(cls, v: str) -> str:
        ok, msg = validate_password_strength(v)
        if not ok:
            raise ValueError(msg)
        return v


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=100)
    password: str = Field(..., min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., min_length=10)


# ─── 工具函数 ───
# 真实 bcrypt 生成的 dummy hash(用于时间侧信道防护)
# 启动时一次性生成,缓存到模块级,避免重复 hash 计算
_DUMMY_HASH_CACHE: str | None = None


def _get_dummy_hash() -> str:
    """返回一个真正由 bcrypt 生成的合法 hash,用于登录失败时仍执行 bcrypt 防时间侧信道。"""
    global _DUMMY_HASH_CACHE
    if _DUMMY_HASH_CACHE is None:
        from app.core.security import hash_password
        _DUMMY_HASH_CACHE = hash_password("__dummy_password_for_timing__")
    return _DUMMY_HASH_CACHE


def _build_token_pair(user: User, settings: Settings) -> dict:
    """构造 access/refresh token 对 - 单一事实来源。"""
    return {
        "access_token": create_access_token(
            {"sub": user.id, "role": user.role},
            settings.secret_key,
            settings.access_token_expire_minutes,
        ),
        "refresh_token": create_refresh_token(
            {"sub": user.id},
            settings.secret_key,
            settings.refresh_token_expire_days,
        ),
        "token_type": "bearer",
    }


def _client_ip(request: Request) -> str:
    if not request.client:
        return "unknown"
    return request.client.host


def _get_audit_logger():
    """R61: 延迟导入审计日志,模块缺失时返回 None 而非崩溃。"""
    try:
        from app.core.audit_log import get_audit_logger
        return get_audit_logger()
    except Exception as e:
        logger.debug("审计日志模块不可用(非致命): %s", e)
        return None


# ─── 端点 ───
@router.post("/register")
async def register(
    body: RegisterRequest = Body(...),
    session: AsyncSession = Depends(get_db_transaction),
    settings: Settings = Depends(get_settings),
):
    """注册新用户 (默认 role=user)。"""
    existing = await session.execute(
        select(User).where((User.username == body.username) | (User.email == body.email))
    )
    if existing.scalar_one_or_none():
        raise HTTPException(409, "用户名或邮箱已存在")

    user = User(
        id=str(uuid.uuid4()),
        username=body.username,
        email=body.email,
        hashed_password=hash_password(body.password),
        role="user",
        is_active=True,
    )
    session.add(user)
    await session.flush()

    logger.info("用户注册成功: username=%s role=user", body.username)
    return api_success(data={
        **_build_token_pair(user, settings),
        "user": {"id": user.id, "username": user.username, "role": user.role},
    })


@router.post("/login")
async def login(
    request: Request,
    body: LoginRequest = Body(...),
    session: AsyncSession = Depends(get_db_transaction),
    settings: Settings = Depends(get_settings),
):
    """用户登录 - 返回 access + refresh token。

    安全特性:
      - 统一错误消息 (防止用户名枚举)
      - 无论用户是否存在都执行 bcrypt (时间侧信道防护)
      - 完整审计日志
      - R93 暴力破解防护: 失败次数计数 + 自动锁定

    修复要点:
      - 改用 get_db_transaction 确保事务一致性
    """
    ip = _client_ip(request)
    guard = get_guard()

    # R93: 锁定检查(同时检查用户名和 IP,任一被锁则拒绝)
    user_key = f"user:{body.username}"
    ip_key = f"ip:{ip}"
    for scope, key in (("login", user_key), ("login_ip", ip_key)):
        if guard.is_locked(key, scope=scope):
            remaining = int(guard.lockout_remaining(key, scope=scope))
            logger.warning(
                "登录被拦截(账户/IP 锁定): key=%s scope=%s remaining=%ds ip=%s",
                key, scope, remaining, ip,
            )
            raise HTTPException(
                status_code=429,
                detail=f"登录失败次数过多,请 {remaining} 秒后再试",
                headers={"Retry-After": str(remaining)},
            )

    user = (await session.execute(
        select(User).where(User.username == body.username)
    )).scalar_one_or_none()

    if not user:
        # 仍执行 bcrypt 防止时间侧信道
        verify_password(body.password, _get_dummy_hash())
        # R93: 失败计数
        guard.record_failure(user_key, scope="login")
        guard.record_failure(ip_key, scope="login_ip")
        logger.warning("登录失败 - 用户不存在: username=%s ip=%s", body.username, ip)
        raise HTTPException(401, "用户名或密码错误")

    if not verify_password(body.password, user.hashed_password):
        # R93: 失败计数
        result = guard.record_failure(user_key, scope="login")
        guard.record_failure(ip_key, scope="login_ip")
        if result.get("locked"):
            logger.warning("账户被锁定: username=%s ip=%s until=%d", body.username, ip, int(result.get("locked_until", 0)))
        logger.warning("登录失败 - 密码错误: username=%s ip=%s", body.username, ip)
        raise HTTPException(401, "用户名或密码错误")

    if not user.is_active:
        logger.warning("登录失败 - 账户已禁用: username=%s ip=%s", body.username, ip)
        raise HTTPException(403, "账户已被禁用")

    # R93: 登录成功,清除失败计数
    guard.record_success(user_key, scope="login")
    guard.record_success(ip_key, scope="login_ip")

    logger.info("登录成功: username=%s role=%s ip=%s", body.username, user.role, ip)
    # R61: 审计日志 — 延迟导入,模块缺失时静默跳过
    try:
        audit_logger = _get_audit_logger()
        if audit_logger is not None:
            await audit_logger.log_action(
                action="login",
                user_id=user.id,
                username=user.username,
                method="POST",
                path="/api/v1/auth/login",
                status_code=200,
                ip=ip,
                user_agent=request.headers.get("user-agent"),
                request_id=request.headers.get("X-Request-ID"),
            )
    except Exception:
        pass
    return api_success(data={
        **_build_token_pair(user, settings),
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "role": user.role,
            "is_active": user.is_active,
        },
    })


@router.post("/refresh")
@limiter.limit(TIER_LOGIN)
async def refresh(
    request: Request,
    response: Response,
    body: RefreshRequest = Body(...),
    session: AsyncSession = Depends(get_db_transaction),
    settings: Settings = Depends(get_settings),
):
    """使用 refresh_token 获取新的 access_token。

    修复要点: 改用 get_db_transaction 确保事务一致性。
    """
    try:
        payload = decode_token(body.refresh_token, settings.secret_key, expected_type="refresh")
    except Exception as e:
        logger.warning("刷新令牌失败: %s", e)
        raise HTTPException(401, "无效的刷新令牌")

    sub = payload.get("sub")
    if not sub:
        raise HTTPException(401, "无效的刷新令牌")
    try:
        user_id = to_uuid_str(sub)
    except ValueError:
        raise HTTPException(401, "无效的刷新令牌")

    user = (await session.execute(
        select(User).where(User.id == user_id)
    )).scalar_one_or_none()

    if not user or not user.is_active:
        raise HTTPException(401, "用户不存在或已被禁用")

    return api_success(data={
        "access_token": create_access_token(
            {"sub": user.id, "role": user.role},
            settings.secret_key,
            settings.access_token_expire_minutes,
        ),
        "token_type": "bearer",
    })


@router.get("/me")
async def me(
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """获取当前登录用户信息。"""
    user_id = user["id"]
    db_user = (await session.execute(
        select(User).where(User.id == user_id)
    )).scalar_one_or_none()

    if not db_user:
        raise HTTPException(401, "用户不存在")

    return api_success(data={
        "id": db_user.id,
        "username": db_user.username,
        "email": db_user.email,
        "role": db_user.role,
        "is_active": db_user.is_active,
        "created_at": db_user.created_at.isoformat() if db_user.created_at else None,
    })


class LogoutRequest(BaseModel):
    """登出请求 - 可选字段,允许只传 refresh_token。"""
    refresh_token: str | None = Field(default=None, min_length=10)


@router.post("/logout")
async def logout(
    request: Request,
    body: LogoutRequest = Body(default_factory=LogoutRequest),
    user: dict = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    """登出 - 吊销当前 access_token(以及可选的 refresh_token)。

    R92: 通过 jti 写入黑名单,使 token 立即失效。
    """
    blacklist = get_blacklist()
    revoked_count = 0

    # 1. 吊销当前 access token(从 Authorization header 解析)
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header.replace("Bearer ", "")
        try:
            payload = decode_token(token, settings.secret_key, expected_type="access")
            jti = payload.get("jti")
            exp = payload.get("exp")
            if jti:
                blacklist.add(jti, exp_ts=exp, reason="logout", actor_id=user.get("id"))
                revoked_count += 1
        except Exception:
            pass

    # 2. 吊销可选的 refresh token
    if body.refresh_token:
        try:
            payload = decode_token(body.refresh_token, settings.secret_key, expected_type="refresh")
            jti = payload.get("jti")
            exp = payload.get("exp")
            if jti:
                blacklist.add(jti, exp_ts=exp, reason="logout", actor_id=user.get("id"))
                revoked_count += 1
        except Exception:
            pass

    logger.info("用户登出: user_id=%s revoked=%d", user.get("id"), revoked_count)
    return api_success(data={
        "revoked_count": revoked_count,
        "message": "已登出",
    })


# ─── R92: 校验 token 是否被吊销(供 deps.get_current_user 内部调用) ───
def check_token_revoked(token_payload: dict) -> None:
    """检查 token 是否在黑名单中,若是则抛 AuthError。"""
    jti = token_payload.get("jti")
    if jti and get_blacklist().is_revoked(jti):
        from app.core.errors import unauthorized
        raise unauthorized("token 已被吊销,请重新登录")
