"""Round 11 — 路由注册表包。"""
from app.routing.registry import (
    Role,
    RouteRegistry,
    RouteSpec,
    get_registry,
    rate_limit,
    require_auth,
    require_role,
)

__all__ = [
    "Role",
    "RouteRegistry",
    "RouteSpec",
    "get_registry",
    "rate_limit",
    "require_auth",
    "require_role",
]
