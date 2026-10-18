"""API 依赖注入 - 统一入口。

Round 3 增强:
  - 显式 re-export get_settings 防止循环 import
  - 删除残留的旧符号注释
"""
from __future__ import annotations

import secrets
from collections.abc import AsyncGenerator

from fastapi import Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

# Round 3: 显式 re-export,让旧代码 `from app.api.deps import get_settings` 仍然工作
from app.core.config import Settings, get_settings
from app.core.container import get_container
from app.core.logging import get_logger

logger = get_logger("audit.deps")


# ─── 配置 ───
def settings_dep() -> Settings:
    """Settings 依赖 - 唯一入口。"""
    return get_settings()


# ─── 兼容旧名称 (避免破坏现有 imports) ───
get_settings_dep = settings_dep


# ─── 数据库 ───
async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """获取数据库 session — 只读/无事务场景,session 由上下文管理器自动关闭。"""
    container = get_container()
    db = container.database()
    session: AsyncSession | None = None
    try:
        async with db.session() as session:
            yield session
    except Exception:
        # session 由 async with 自动回滚和关闭
        raise


async def get_db_transaction() -> AsyncGenerator[AsyncSession, None]:
    """获取事务 session — 写入场景,事务由上下文管理器自动提交/回滚。"""
    container = get_container()
    db = container.database()
    session: AsyncSession | None = None
    try:
        async with db.transaction() as session:
            yield session
    except Exception:
        # transaction 由 async with 自动回滚和关闭
        raise


async def get_db_health() -> dict:
    db = get_container().database()
    try:
        return await db.health()
    except Exception as e:
        return {"status": "disconnected", "message": str(e)}


# ─── 用户认证 ───
def _normalize_user_id(value) -> str:
    """将 JWT sub 字段归一化为字符串。"""
    from app.core.utils import to_uuid_str
    if value is None:
        return ""
    return to_uuid_str(value)


async def get_current_user(
    request: Request,
    session: AsyncSession = Depends(get_db),
):
    """解析 Bearer Token，并**以数据库为准**返回当前用户。

    修复要点:
      - token 提取使用 removeprefix 代替 replace,避免重复替换
      - token 解析逻辑与 auth.py 的 logout 端点保持一致
      - 黑名单检查 fail-closed

    P1 修复（docs/KNOWN_GAPS.md P1-2）: 原实现只解 JWT、完全不查库，`role` 直接
    取自 payload。后果是管理员被降权或被禁用之后，对方手里已签发的 token 在过期前
    （默认 30 分钟）仍然保留 admin 权限；`is_active=False` 也拦不住任何请求。
    现在 role 与 is_active 都取自数据库，JWT 里的 role 仅作为对照值保留在
    `token_role`，便于发现"改库不改 token"的会话。
    """
    if hasattr(request.state, "current_user"):
        return request.state.current_user

    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(401, "Missing or invalid authorization header")

    from app.core.security import decode_token
    # 使用 removeprefix 安全提取 token(与 auth.py logout 保持一致)
    token = auth_header.removeprefix("Bearer ").strip()
    settings = get_settings()
    try:
        payload = decode_token(token, settings.secret_key, expected_type="access")
    except Exception as e:
        raise HTTPException(401, "Invalid credentials") from e

    # R92: 检查 token 是否被吊销
    # P1 修复: 原实现把整个黑名单检查包在 `except Exception: pass` 里
    # ("黑名单不可用不阻塞主流程") —— 这是典型的 fail-open：黑名单后端一旦
    # 故障(Restart/内存损坏/序列化异常)，**所有已登出的 token 会立即恢复有效**，
    # 而用户完全无感。吊销能力存在却在故障时静默失效，等于没有。
    #
    # 现改为 fail-closed：查询失败即拒绝请求。
    # 影响面：黑名单后端不可用时用户需重新登录 —— 这是可接受且正确的代价。
    from app.core.token_blacklist import get_blacklist
    jti = payload.get("jti")
    if jti:
        try:
            revoked = get_blacklist().is_revoked(jti)
        except HTTPException:
            raise
        except Exception as e:
            logger.error(
                "token 黑名单查询失败，按吊销处理 (jti=%s): %s", jti, e, exc_info=True
            )
            raise HTTPException(
                503, "会话校验服务暂时不可用，请稍后重试"
            ) from e
        if revoked:
            raise HTTPException(401, "Token has been revoked")

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(401, "Invalid credentials")

    from app.infrastructure.models import User

    normalized_id = _normalize_user_id(user_id)
    try:
        user = await session.get(User, normalized_id)
    except Exception as e:
        # 查不到就不放行：与黑名单检查一致，采用 fail-closed
        logger.error("用户状态查询失败 (sub=%s): %s", normalized_id, e, exc_info=True)
        raise HTTPException(503, "账号状态校验服务暂时不可用，请稍后重试") from e

    if user is None:
        raise HTTPException(401, "账号不存在或已被删除")
    if not user.is_active:
        raise HTTPException(401, "账号已被禁用，请联系管理员")

    token_role = payload.get("role", "user")
    if token_role != user.role:
        # 权限在签发后被变更：以数据库为准，并留痕便于排查
        logger.info(
            "token role 与库中不一致，按数据库处理: sub=%s token_role=%s db_role=%s",
            normalized_id, token_role, user.role,
        )

    user_info = {
        "id": user.id,
        "username": user.username,
        "role": user.role,
        "token_role": token_role,
    }
    request.state.current_user = user_info
    return user_info


async def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") not in ("admin", "superadmin"):
        raise HTTPException(403, "Admin privileges required")
    return user


def _is_loopback(host: str | None) -> bool:
    if not host:
        return False
    return host in {"::1", "localhost"} or host.startswith("127.")


async def require_metrics_access(request: Request) -> None:
    """指标端点访问控制。

    /metrics 会输出全部路由名、请求量与延迟分布，等同于把内部拓扑对外公开。
    策略：
      1. 设置 METRICS_TOKEN 时，必须携带匹配的 `Authorization: Bearer <token>`；
      2. 未设置时只允许 loopback 来源（本机抓取与开发调试）；
      3. 生产环境未设置 METRICS_TOKEN 一律拒绝，而不是默默对外敞开。
    """
    settings = get_settings()
    token = (settings.metrics_token or "").strip()
    client_host = request.client.host if request.client else None

    if token:
        supplied = request.headers.get("Authorization", "")
        if supplied.startswith("Bearer ") and secrets.compare_digest(
            supplied[len("Bearer ") :].strip(), token
        ):
            return
        raise HTTPException(403, "指标端点需要有效的 Bearer 令牌")

    if _is_loopback(client_host):
        return
    raise HTTPException(403, "指标端点仅允许本机访问；远程抓取请设置 METRICS_TOKEN")


async def get_current_user_optional(
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> dict | None:
    """获取当前用户(可选,无 token 时返回 None,用于聚合 API 等允许匿名的端点)。

    必须把 session 透传给 get_current_user：自 2026-10-17 起后者要查库，
    若沿用 `get_current_user(request)` 的写法，默认参数位置会落进 Depends 对象，
    匿名请求会得到一个 500 而不是 None。
    """
    try:
        return await get_current_user(request, session)
    except HTTPException:
        return None


# ─── 服务注入 (统一通过容器) ───
async def get_ai_service():
    return get_container().ai_service()


async def get_knowledge_service():
    return get_container().knowledge_service()


async def get_audit_service():
    return get_container().audit_service()


async def get_report_service():
    return get_container().report_service()


async def get_vector_store():
    return get_container().vector_store()


async def get_llm_manager():
    return get_container().llm_manager()


async def get_evidence_service():
    return get_container().evidence_service()


async def get_document_service():
    return get_container().document_service()


async def get_cache_dep():
    """Cache 依赖 - 从容器获取单例,避免连接泄漏。"""
    from app.core.container import get_container
    return get_container().cache()


async def get_embedding_health() -> dict:
    """Embedding 健康检查 - 真实检查 vector store 状态。"""
    try:
        from app.core.container import get_container
        container = get_container()
        if not container.has("vector_store"):
            return {"status": "unavailable", "message": "vector_store not registered"}
        vs = container.vector_store()
        if vs is None:
            return {"status": "unavailable", "message": "vector_store is None"}
        if not getattr(vs, "_initialized", False):
            return {"status": "initializing", "message": "vector_store not yet initialized"}
        return {"status": "ready", "backend": getattr(vs, "_backend", "unknown")}
    except Exception as e:
        return {"status": "error", "message": str(e)}


async def get_llm_health() -> dict:
    """LLM 健康检查 - 真实检查 LLM manager 状态。"""
    try:
        from app.core.container import get_container
        container = get_container()
        if not container.has("llm_manager"):
            return {"status": "unavailable", "message": "llm_manager not registered"}
        mgr = container.llm_manager()
        if mgr is None:
            return {"status": "unavailable", "message": "llm_manager is None"}
        primary = getattr(mgr, "primary", None)
        if primary is None:
            return {"status": "ready", "provider": "none", "fallback": "rule_engine"}
        provider = getattr(primary, "provider_name", "unknown")
        return {"status": "ready", "provider": provider}
    except Exception as e:
        return {"status": "error", "message": str(e)}


# Round 3: get_settings 已从 app.core.config 显式 re-export,旧代码可用
# 此处不再保留重复定义


__all__ = [
    "Settings",
    "get_settings",  # 来自 app.core.config (lru_cache 单例)
    "settings_dep",
    "get_settings_dep",
    "get_db",
    "get_db_transaction",
    "get_db_health",
    "get_current_user",
    "get_current_user_optional",
    "require_admin",
    "require_metrics_access",
    "get_ai_service",
    "get_knowledge_service",
    "get_audit_service",
    "get_report_service",
    "get_vector_store",
    "get_llm_manager",
    "get_evidence_service",
    "get_document_service",
    "get_cache_dep",
    "get_embedding_health",
    "get_llm_health",
]
