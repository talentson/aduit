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
from datetime import UTC, datetime

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, get_db_transaction
from app.api.rate_limits import TIER_LOGIN
from app.api.response import api_success
from app.core.brute_force import get_guard
from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.limiter import limiter
from app.core.logging import get_logger
from app.core.security import (
    create_access_token,
    create_mfa_temp_token,
    create_refresh_token,
    decode_token,
    decrypt_mfa_secret,
    encrypt_mfa_secret,
    generate_totp_secret,
    get_totp_provisioning_uri,
    hash_password,
    validate_password_strength,
    verify_password,
    verify_totp,
)
from app.core.token_blacklist import get_blacklist

# R61: audit log - lazy import to avoid module-missing crash; see _get_audit_logger() in login()
from app.core.utils import to_uuid_str
from app.infrastructure.models import User
from app.services import user_lookup
from app.services.chain_audit import record_standalone_event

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
    # R51-R60: Add pattern validation to limit username charset and prevent injection attempts.
    # Allow letters, digits, underscore, dot, hyphen, @ (for email-style login).
    # \w in Python 3 matches Unicode word chars (includes CJK), so Chinese usernames work.
    username: str = Field(..., min_length=1, max_length=100, pattern=r"^[\w.\-@]+$")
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
    """R61: 延迟导入审计日志,模块缺失时返回 None 而非崩溃。

    Task 4 之前这里是 `logger.debug` —— 审计模块起不来等于"留痕整条链路静默消失"，
    debug 级别在生产根本看不见。改成 error；调用方拿到 None 时必须给响应打
    `X-Audit-Warning: degraded`（R6），不许当没事发生。
    """
    try:
        from app.core.audit_log import get_audit_logger
        return get_audit_logger()
    except AppError:
        raise
    except Exception as e:
        logger.error("审计日志模块不可用，本次请求不会留痕: %s", e, exc_info=True)
        return None


def _mark_audit_degraded(response: Response) -> None:
    """R6: 审计写入失败不阻断登录，但必须在响应上留下可见的痕迹。

    只加响应头、不改状态码、不改响应体：登录本身是成功的，客户端与网关可以把这个头
    当成告警采集。之所以不能静默：今天的两处 `except Exception: pass` 让"审计没写进去"
    与"审计写进去了"在外部完全无法区分。
    """
    response.headers["X-Audit-Warning"] = "degraded"


# ─── N114: 自助动作（改密 / 换邮箱 / MFA 启停）的链上留痕 ───
#
# 这四个动作都是**特权写**：能改 `users` 表的人可以静默换掉别人的密码或关掉别人的 MFA。
# 修前它们只写 `logger`，链上一行都没有（登录侧 `:240 :253 :264` 与登出 `:467` 都进链），
# 于是"谁在什么时候改了谁的凭据"这条复核链在最要紧的四个动作上留白。
#
# 两条路径与登录侧同口径：
#   - **成功**：`log_in_transaction()`，与业务写同一个事务（要么都在要么都不在），
#     写在 savepoint 里，留痕失败只回滚留痕、不带走已经改好的密码/邮箱/MFA；
#   - **拒绝**：`record_standalone_event()`，独立短事务，因为这一次请求马上就要 raise、
#     整笔回滚，蹭请求 session 等于把痕迹一起回滚掉。
# 两条路都**不许静默**：写不上就在响应上说出来（成功侧 `trail=degraded` + `X-Audit-Warning`
# 头；拒绝侧 `X-Audit-Warning: degraded` 头），与 `logout` 的 `trail` 字段同一个口径。


async def _record_self_service_change(
    session: AsyncSession,
    request: Request,
    response: Response,
    *,
    action: str,
    user_id: str | None,
    username: str | None,
    payload: dict,
) -> str:
    """成功侧留痕：与业务写同事务；写不上返回 `"degraded"` 并给响应打标记。"""
    audit_logger = _get_audit_logger()
    if audit_logger is None:
        _mark_audit_degraded(response)
        return "degraded"
    try:
        await audit_logger.log_in_transaction(
            session,
            action=action,  # type: ignore[arg-type]
            user_id=user_id,
            username=username,
            resource="auth",
            method=request.method,
            path=request.url.path,
            status_code=200,
            ip=_client_ip(request),
            user_agent=request.headers.get("user-agent"),
            request_id=request.headers.get("X-Request-ID"),
            extra=payload,
        )
        return "ok"
    except AppError:
        raise
    except Exception as e:  # noqa: BLE001 - 留痕失败不许升级成 500，但必须可见
        logger.error(
            "自助动作留痕写入失败（动作本身已生效）: action=%s user_id=%s: %s",
            action, user_id, e, exc_info=True,
        )
        _mark_audit_degraded(response)
        return "degraded"


async def _refuse_with_trail(
    request: Request,
    *,
    action: str,
    reason: str,
    status_code: int,
    detail: str,
    user_id: str | None = None,
    username: str | None = None,
    payload: dict | None = None,
) -> None:
    """拒绝侧留痕：先写链（独立短事务），再按原状态码拒绝。

    留痕写不上时响应头带 `X-Audit-Warning: degraded`：拒绝的结论不变（安全优先），
    但"这次拒绝有没有留下痕迹"必须让调用方看得见。
    """
    written = await record_standalone_event(
        action=action,
        status_code=status_code,
        reason=reason,
        user_id=user_id,
        username=username,
        resource="auth",
        method=request.method,
        path=request.url.path,
        payload=payload or {},
    )
    headers = None if written else {"X-Audit-Warning": "degraded"}
    raise HTTPException(status_code, detail, headers=headers)

# ─── 端点 ───
@router.post("/register")
# R51-R60: Add strict rate limiting to prevent account creation spam and credential stuffing.
@limiter.limit(TIER_LOGIN)
async def register(
    request: Request,
    response: Response,
    body: RegisterRequest = Body(...),
    session: AsyncSession = Depends(get_db_transaction),
    settings: Settings = Depends(get_settings),
):
    """注册新用户 (默认 role=user)。"""
    existing = await user_lookup.conflicting_account(session, body.username, body.email)
    if existing:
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
# R51-R60: Add strict rate limiting (5/minute) to login endpoint to complement brute-force protection.
# Defense in depth: brute_force guard tracks failures, limiter caps total attempts (incl. successes).
@limiter.limit(TIER_LOGIN)
async def login(
    request: Request,
    response: Response,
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

    user = await user_lookup.by_username(session, body.username)

    if not user:
        # 仍执行 bcrypt 防止时间侧信道
        verify_password(body.password, _get_dummy_hash())
        # R93: 失败计数
        guard.record_failure(user_key, scope="login")
        guard.record_failure(ip_key, scope="login_ip")
        logger.warning("登录失败 - 用户不存在: username=%s ip=%s", body.username, ip)
        # D1-B：留痕必须**在 raise 之前**、且走独立事务 —— 请求以异常收尾时整笔回滚，
        # 蹭请求 session 的话这一行会跟着消失（链上以前只有成功的登录）。
        await record_standalone_event(
            action="login_failed", status_code=401, reason="user_not_found",
            username=body.username, method="POST", path="/api/v1/auth/login",
        )
        raise HTTPException(401, "用户名或密码错误")

    if not verify_password(body.password, user.hashed_password):
        # R93: 失败计数
        result = guard.record_failure(user_key, scope="login")
        guard.record_failure(ip_key, scope="login_ip")
        if result.get("locked"):
            logger.warning("账户被锁定: username=%s ip=%s until=%d", body.username, ip, int(result.get("locked_until", 0)))
        logger.warning("登录失败 - 密码错误: username=%s ip=%s", body.username, ip)
        await record_standalone_event(
            action="login_failed", status_code=401, reason="bad_password",
            user_id=str(user.id), username=user.username, method="POST",
            path="/api/v1/auth/login",
            payload={"locked": bool(result.get("locked")),
                     "failures": int(result.get("failures") or 0)},
        )
        raise HTTPException(401, "用户名或密码错误")

    if not user.is_active:
        logger.warning("登录失败 - 账户已禁用: username=%s ip=%s", body.username, ip)
        await record_standalone_event(
            action="login_failed", status_code=403, reason="account_disabled",
            user_id=str(user.id), username=user.username, method="POST",
            path="/api/v1/auth/login",
        )
        raise HTTPException(403, "账户已被禁用")

    # R93: 登录成功,清除失败计数
    guard.record_success(user_key, scope="login")
    guard.record_success(ip_key, scope="login_ip")

    # MFA检查：如果用户启用MFA，返回mfa_required状态
    if user.mfa_enabled and user.mfa_secret:
        mfa_temp = create_mfa_temp_token(user.id, settings.secret_key)
        logger.info("登录成功(待MFA验证): username=%s ip=%s", body.username, ip)
        return api_success(data={
            "mfa_required": True,
            "mfa_token": mfa_temp,
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "role": user.role,
                "is_active": user.is_active,
                "mfa_enabled": True,
            },
        })

    logger.info("登录成功: username=%s role=%s ip=%s", body.username, user.role, ip)
    # 更新last_login（业务写在前面：留痕失败只该让响应带上 degraded，不该让登录失败）
    user.last_login = datetime.now(UTC)
    await session.flush()

    # R61 → Phase 1 Task 4: 登录留痕写进 audit_events 哈希链，用的就是本请求的 session，
    # 所以"登录成功"与"这次登录的留痕"在同一次提交里，要么都在要么都不在。
    # 为什么不用 buffer 路径（get_audit_logger().log_action）：那条路要另开一个连接提交，
    # 而本事务已经在上面 SELECT 时建立了 WAL 读快照，别的连接一提交，这里随后的 UPDATE
    # 立刻 `database is locked`（实测 SQLite WAL，见 task-4-report.md 发现 A）。
    # 留痕本身写在这笔事务的 SAVEPOINT 里（修复轮 FIX-A）：留痕写失败只回滚留痕这一次
    # 子写入，上面已经 flush 的 last_login 不受影响；反过来如果不这样做，调用方 catch
    # 住异常返回 200 时，业务写会跟着被污染的整笔事务一起消失（评审复现：0 行存活）。
    # R6: 失败不再 `except Exception: pass` —— 记 error 并给响应打 degraded 标记。
    audit_logger = _get_audit_logger()
    if audit_logger is None:
        _mark_audit_degraded(response)
    else:
        try:
            await audit_logger.log_in_transaction(
                session,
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
        except AppError:
            raise
        except Exception as e:
            logger.error("审计写入失败: %s", e, exc_info=True)
            _mark_audit_degraded(response)

    return api_success(data={
        **_build_token_pair(user, settings),
        "mfa_required": False,
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "role": user.role,
            "is_active": user.is_active,
            "mfa_enabled": user.mfa_enabled,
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
    except AppError:
        raise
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

    user = await user_lookup.by_id(session, user_id)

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
    db_user = await user_lookup.by_id(session, user_id)

    if not db_user:
        raise HTTPException(401, "用户不存在")

    return api_success(data={
        "id": db_user.id,
        "username": db_user.username,
        "email": db_user.email,
        "role": db_user.role,
        "is_active": db_user.is_active,
        "mfa_enabled": db_user.mfa_enabled,
        "last_login": db_user.last_login.isoformat() if db_user.last_login else None,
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
        except AppError:
            raise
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
        except AppError:
            raise
        except Exception:
            pass

    logger.info("用户登出: user_id=%s revoked=%d", user.get("id"), revoked_count)
    # 会话结束是"这段时间是谁在用这个账户"的右端点（D5 V2）。这个端点没有注入 session，
    # 而且吊销走的是内存黑名单，所以留痕同样走独立短事务那扇门；写不上不许影响登出本身。
    trail_written = await record_standalone_event(
        action="logout",
        status_code=200,
        reason="session_ended",
        user_id=str(user.get("id") or ""),
        username=user.get("username"),
        resource="auth",
        path=request.url.path,
        method="POST",
        payload={"revoked_count": revoked_count,
                 "actor": {"id": str(user.get("id") or ""), "username": user.get("username"),
                           "role": user.get("role")}},
    )
    return api_success(data={
        "revoked_count": revoked_count,
        "message": "已登出",
        # 同上：登出这条留痕写没写上，客户端要看得见（写不上仍是 200，但不静默）
        "trail": "ok" if trail_written else "degraded",
    })


# ─── 用户资料与改密 ───

class UpdateProfileRequest(BaseModel):
    """更新用户资料 — 仅支持 email(User 模型现有字段)。
    full_name/phone 字段后端模型暂不支持,传入会被忽略并提示。

    R101-R110: 使用 lenient email 校验(允许 .local/.test 等 TLD),
    因为默认 admin 邮箱为 admin@audit.local,EmailStr 会拒绝。
    """
    email: str | None = Field(default=None, max_length=255)
    full_name: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=30)

    @field_validator("email")
    @classmethod
    def _validate_email_lenient(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip().lower()
        if not v or "@" not in v or "." not in v.split("@", 1)[1]:
            raise ValueError("邮箱格式不正确")
        return v



@router.put("/profile")
async def update_profile(
    request: Request,
    response: Response,
    body: UpdateProfileRequest = Body(...),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """更新当前用户资料。

    仅支持 email 更新(User 模型现有字段)。
    full_name/phone 暂未在模型中实现,传入会被忽略。

    N114: 换邮箱是特权写，成功与 409 拒绝都进哈希链（改前只有 `logger` 一行）。
    """
    user_id = user["id"]
    db_user = await user_lookup.by_id(session, user_id)
    if not db_user:
        raise HTTPException(404, "用户不存在")

    updated_fields: list[str] = []
    if body.email is not None and body.email != db_user.email:
        # 检查邮箱是否已被占用
        existing = await user_lookup.other_with_email(session, body.email, exclude_user_id=user_id)
        if existing:
            await _refuse_with_trail(
                request,
                action="profile_update_denied",
                reason="email_conflict",
                status_code=409,
                detail="该邮箱已被其他用户占用",
                user_id=str(db_user.id),
                username=db_user.username,
                payload={"actor": {"id": str(db_user.id), "username": db_user.username,
                                   "role": db_user.role}},
            )
        db_user.email = body.email
        updated_fields.append("email")

    # full_name/phone 暂不支持,但不报错(向前兼容)
    ignored = [f for f in ("full_name", "phone") if getattr(body, f, None) is not None]
    if ignored and not updated_fields:
        logger.info("update_profile: 字段 %s 暂不支持,已忽略", ignored)

    if not updated_fields:
        # 无状态变化 ⇒ 无特权写可留痕（不伪造一条"改过了"的记录）
        return api_success(data={
            "id": db_user.id,
            "username": db_user.username,
            "email": db_user.email,
            "role": db_user.role,
            "message": "无更新字段(或字段暂不支持)",
        })

    trail = await _record_self_service_change(
        session, request, response,
        action="profile_update",
        user_id=str(db_user.id),
        username=db_user.username,
        payload={
            "fields": updated_fields,
            "email": db_user.email,
            "actor": {"id": str(db_user.id), "username": db_user.username,
                      "role": db_user.role},
        },
    )
    logger.info("用户资料更新: user_id=%s fields=%s trail=%s", user_id, updated_fields, trail)
    return api_success(data={
        "id": db_user.id,
        "username": db_user.username,
        "email": db_user.email,
        "role": db_user.role,
        "is_active": db_user.is_active,
        "trail": trail,
    })


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def _validate_new_password(cls, v: str) -> str:
        ok, msg = validate_password_strength(v)
        if not ok:
            raise ValueError(msg)
        return v


@router.post("/change-password")
@limiter.limit(TIER_LOGIN)
async def change_password(
    request: Request,
    response: Response,
    body: ChangePasswordRequest = Body(...),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """修改当前用户密码。

    要求提供当前密码验证身份,新密码需满足强度规则。
    """
    user_id = user["id"]
    db_user = await user_lookup.by_id(session, user_id)
    if not db_user:
        raise HTTPException(404, "用户不存在")

    if not verify_password(body.current_password, db_user.hashed_password):
        await _refuse_with_trail(
            request,
            action="password_change_denied",
            reason="bad_current_password",
            status_code=401,
            detail="当前密码错误",
            user_id=str(db_user.id),
            username=db_user.username,
            payload={"actor": {"id": str(db_user.id), "username": db_user.username,
                               "role": db_user.role}},
        )

    if body.current_password == body.new_password:
        await _refuse_with_trail(
            request,
            action="password_change_denied",
            reason="same_as_current",
            status_code=400,
            detail="新密码不能与当前密码相同",
            user_id=str(db_user.id),
            username=db_user.username,
            payload={"actor": {"id": str(db_user.id), "username": db_user.username,
                               "role": db_user.role}},
        )

    db_user.hashed_password = hash_password(body.new_password)
    # 留痕与业务写同事务（log_in_transaction 先 flush 业务写、再写 savepoint 内的链行），
    # 所以"密码改了"与"这次改动有痕迹"要么一起提交、要么一起回滚。
    trail = await _record_self_service_change(
        session, request, response,
        action="password_change",
        user_id=str(db_user.id),
        username=db_user.username,
        payload={"actor": {"id": str(db_user.id), "username": db_user.username,
                           "role": db_user.role}},
    )
    logger.info("用户密码已修改: user_id=%s username=%s trail=%s", user_id, db_user.username, trail)
    return api_success(data={"message": "密码修改成功", "trail": trail})


# ─── MFA 双因素认证 (TOTP RFC 6238) ───

class MFASetupResponse(BaseModel):
    secret: str
    provisioning_uri: str


class MFAEnableRequest(BaseModel):
    code: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")


class MFADisableRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)


class MFAVerifyRequest(BaseModel):
    mfa_token: str = Field(..., min_length=10)
    code: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")


@router.post("/mfa/setup")
@limiter.limit(TIER_LOGIN)
async def mfa_setup(
    request: Request,
    response: Response,
    user_dict: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
    settings: Settings = Depends(get_settings),
):
    """生成MFA TOTP密钥和配置URI（尚未启用，需调用/mfa/enable验证后激活）。"""
    user_id = user_dict["id"]
    db_user = await user_lookup.by_id(session, user_id)
    if not db_user:
        raise HTTPException(404, "用户不存在")
    if db_user.mfa_enabled:
        raise HTTPException(400, "MFA已启用，如需重新配置请先禁用")

    secret = generate_totp_secret()
    db_user.mfa_secret = encrypt_mfa_secret(secret, settings.secret_key)
    uri = get_totp_provisioning_uri(secret, db_user.username, issuer="AuditSystem")
    logger.info("MFA setup: user_id=%s username=%s", user_id, db_user.username)
    # P1 修复: 原实现把 provisioning URI(含 TOTP 明文共享密钥)拼进一个
    # 第三方二维码服务 URL 后返回给前端:
    #     qr_url = f"https://api.qrserver.com/v1/create-qr-code/?...&data={uri}"
    #
    # 前端用 antd 的 <QRCode value={...}/> 在本地渲染，因此不会真的去请求该服务
    # (无主动出网泄漏)，但存在两个严重后果：
    #   1. 功能失效 —— 二维码内容变成一个 https URL，而标准验证器
    #      (Google/Microsoft Authenticator、Aegis、1Password) 期望扫到
    #      otpauth://totp/... 才会注册。扫这个码无法完成绑定，且多数应用会
    #      直接当成网页链接处理 → 反而会把密钥送到第三方。
    #   2. 潜在泄漏 —— 该 URL 会驻留在浏览器状态/日志/复制粘贴中，一旦被访问
    #      即等于把 2FA 共享密钥交给境外第三方。
    #
    # 现只返回 otpauth URI，由前端本地生成二维码。
    # 保留 qr_code_url 字段一个版本周期并指向同一个 URI，以兼容尚未更新的前端
    # (旧前端拿到 URI 后同样能正确渲染二维码，只是字段名有误导性)。
    return api_success(data={
        "secret": secret,
        "provisioning_uri": uri,
        "qr_code_url": uri,  # DEPRECATED: 语义已改为 provisioning_uri 的别名
    })


@router.post("/mfa/enable")
@limiter.limit(TIER_LOGIN)
async def mfa_enable(
    request: Request,
    response: Response,
    body: MFAEnableRequest = Body(...),
    user_dict: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
    settings: Settings = Depends(get_settings),
):
    """验证TOTP码并启用MFA。"""
    user_id = user_dict["id"]
    db_user = await user_lookup.by_id(session, user_id)
    if not db_user:
        raise HTTPException(404, "用户不存在")
    if db_user.mfa_enabled:
        # 已经是开启态：没有状态变化，不是一次“开启”，不伪造一条链上记录
        return api_success(data={"message": "MFA已启用", "mfa_enabled": True})
    if not db_user.mfa_secret:
        await _refuse_with_trail(
            request,
            action="mfa_enable_denied",
            reason="no_pending_secret",
            status_code=400,
            detail="请先调用 /mfa/setup 生成密钥",
            user_id=str(db_user.id),
            username=db_user.username,
            payload={"actor": {"id": str(db_user.id), "username": db_user.username,
                               "role": db_user.role}},
        )
    decrypted_secret = decrypt_mfa_secret(db_user.mfa_secret, settings.secret_key)
    if not verify_totp(decrypted_secret, body.code):
        await _refuse_with_trail(
            request,
            action="mfa_enable_denied",
            reason="bad_totp",
            status_code=400,
            detail="验证码错误",
            user_id=str(db_user.id),
            username=db_user.username,
            payload={"actor": {"id": str(db_user.id), "username": db_user.username,
                               "role": db_user.role}},
        )
    db_user.mfa_enabled = True
    trail = await _record_self_service_change(
        session, request, response,
        action="mfa_enabled",
        user_id=str(db_user.id),
        username=db_user.username,
        payload={"mfa_enabled": True,
                 "actor": {"id": str(db_user.id), "username": db_user.username,
                           "role": db_user.role}},
    )
    logger.info("MFA启用成功: user_id=%s username=%s trail=%s", user_id, db_user.username, trail)
    return api_success(data={"message": "MFA已启用", "mfa_enabled": True, "trail": trail})


@router.post("/mfa/disable")
@limiter.limit(TIER_LOGIN)
async def mfa_disable(
    request: Request,
    response: Response,
    body: MFADisableRequest = Body(...),
    user_dict: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_transaction),
):
    """验证当前密码后禁用MFA。"""
    user_id = user_dict["id"]
    db_user = await user_lookup.by_id(session, user_id)
    if not db_user:
        raise HTTPException(404, "用户不存在")
    if not verify_password(body.current_password, db_user.hashed_password):
        await _refuse_with_trail(
            request,
            action="mfa_disable_denied",
            reason="bad_password",
            status_code=401,
            detail="当前密码错误",
            user_id=str(db_user.id),
            username=db_user.username,
            payload={"actor": {"id": str(db_user.id), "username": db_user.username,
                               "role": db_user.role}},
        )
    was_enabled = bool(db_user.mfa_enabled)
    db_user.mfa_enabled = False
    db_user.mfa_secret = None
    trail = await _record_self_service_change(
        session, request, response,
        action="mfa_disabled",
        user_id=str(db_user.id),
        username=db_user.username,
        # was_enabled=False 时这次“禁用”只是幂等的空动作，链上行内写清楚，
        # 不让“我关掉了它”与“它本来就没开”在链上不可分。
        payload={"mfa_enabled": False, "was_enabled": was_enabled,
                 "actor": {"id": str(db_user.id), "username": db_user.username,
                           "role": db_user.role}},
    )
    logger.info("MFA已禁用: user_id=%s username=%s was_enabled=%s trail=%s",
                user_id, db_user.username, was_enabled, trail)
    return api_success(data={"message": "MFA已禁用", "mfa_enabled": False, "trail": trail})


@router.post("/mfa/verify")
@limiter.limit(TIER_LOGIN)
async def mfa_verify(
    request: Request,
    response: Response,
    body: MFAVerifyRequest = Body(...),
    session: AsyncSession = Depends(get_db_transaction),
    settings: Settings = Depends(get_settings),
):
    """登录后MFA二阶段验证：验证mfa_token+TOTP码，返回完整token对。"""
    try:
        payload = decode_token(body.mfa_token, settings.secret_key, expected_type="mfa_pending")
    except Exception as e:
        logger.warning("MFA验证失败 - 无效临时token: %s", e)
        raise HTTPException(401, "MFA验证会话已过期，请重新登录")
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(401, "无效的MFA验证会话")
    try:
        user_id = to_uuid_str(user_id)
    except ValueError:
        raise HTTPException(401, "无效的MFA验证会话")

    db_user = await user_lookup.by_id(session, user_id)
    if not db_user or not db_user.is_active:
        raise HTTPException(401, "用户不存在或已禁用")
    if not db_user.mfa_enabled or not db_user.mfa_secret:
        raise HTTPException(400, "该用户未启用MFA")
    decrypted_secret = decrypt_mfa_secret(db_user.mfa_secret, settings.secret_key)
    if not verify_totp(decrypted_secret, body.code):
        logger.warning("MFA验证失败 - 验证码错误: user_id=%s", user_id)
        raise HTTPException(400, "验证码错误")

    db_user.last_login = datetime.now(UTC)
    # FIX-A：业务写必须**先 flush 落进本事务、再写留痕**。留痕写在 savepoint 里，
    # 失败时只回滚留痕自己；如果 last_login 还挂在 session 里没 flush，它就会推迟到
    # savepoint 内部才发出 SQL，于是"留痕写失败 → 业务写一起回滚"，和登录那条缺陷同形。
    await session.flush()
    logger.info("MFA验证成功，登录完成: user_id=%s username=%s", user_id, db_user.username)
    # Phase 1 Task 4 + R6：与 login 同一条链、同一个事务（留痕写在其 SAVEPOINT 里）；
    # 失败记 error + degraded 响应头，不再 `except Exception: pass`。
    audit_logger = _get_audit_logger()
    if audit_logger is None:
        _mark_audit_degraded(response)
    else:
        try:
            await audit_logger.log_in_transaction(
                session,
                action="login_mfa",
                user_id=db_user.id,
                username=db_user.username,
                method="POST",
                path="/api/v1/auth/mfa/verify",
                status_code=200,
                ip=_client_ip(request),
                user_agent=request.headers.get("user-agent"),
                request_id=request.headers.get("X-Request-ID"),
            )
        except AppError:
            raise
        except Exception as e:
            logger.error("审计写入失败: %s", e, exc_info=True)
            _mark_audit_degraded(response)

    return api_success(data={
        **_build_token_pair(db_user, settings),
        "mfa_required": False,
        "user": {
            "id": db_user.id,
            "username": db_user.username,
            "email": db_user.email,
            "role": db_user.role,
            "is_active": db_user.is_active,
            "mfa_enabled": True,
        },
    })


# ─── R92: 校验 token 是否被吊销(供 deps.get_current_user 内部调用) ───
def check_token_revoked(token_payload: dict) -> None:
    """检查 token 是否在黑名单中,若是则抛 AuthError。"""
    jti = token_payload.get("jti")
    if jti and get_blacklist().is_revoked(jti):
        from app.core.errors import unauthorized
        raise unauthorized("token 已被吊销,请重新登录")
