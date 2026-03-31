"""统一认证中间件 — 提供路由级认证保护"""
from typing import Optional, Set

# 公开端点白名单（无需认证）
PUBLIC_PATHS: Set[str] = {
    "/api/v1/auth/login",
    "/api/v1/auth/register",
    "/health",
    "/health/",
}


def is_public_path(path: str) -> bool:
    """检查路径是否在公开白名单中"""
    return path in PUBLIC_PATHS or any(path.startswith(p) for p in PUBLIC_PATHS if p.endswith("/"))
