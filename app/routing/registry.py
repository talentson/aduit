"""Round 11 — 智能路由注册表与守卫。

设计要点:
  - 集中管理所有业务路由(health / auth / audit / knowledge / document / analysis / report / system)
  - 支持按 prefix 动态挂载
  - RouteGuard:基于角色的访问控制装饰器(admin / auditor / user)
  - rate_limit 装饰:在路由级别声明限流策略
  - 与 FastAPI 路由系统解耦,可在测试中独立验证
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException

from app.core.logging import get_logger

logger = get_logger("audit.routing")


class Role(str, Enum):
    """系统角色 - 单一来源,所有 RouteGuard 引用此枚举。"""

    ADMIN = "admin"
    SUPERADMIN = "superadmin"
    AUDITOR = "auditor"
    USER = "user"


@dataclass
class RouteSpec:
    """路由规格 - 注册表中的最小单元。"""

    path: str
    methods: list[str]
    handler: Callable[..., Any]
    tags: list[str] = field(default_factory=list)
    summary: str = ""
    description: str = ""
    required_role: Role | None = None
    rate_limit: str | None = None
    auth_required: bool = True

    def to_route_kwargs(self) -> dict[str, Any]:
        """转换为 FastAPI route() 接受的参数。"""
        kwargs: dict[str, Any] = {
            "summary": self.summary,
            "description": self.description,
        }
        if self.tags:
            kwargs["tags"] = self.tags
        return kwargs


class RouteRegistry:
    """路由注册表 - 单一入口,所有路由在此声明。

    用法:
        registry = RouteRegistry()
        registry.add(RouteSpec(path="/users", methods=["GET"], handler=..., required_role=Role.ADMIN))
        router = registry.build_router(prefix="/api/v1")
    """

    def __init__(self) -> None:
        self._specs: list[RouteSpec] = []

    def add(self, spec: RouteSpec) -> None:
        """注册一条路由规格。"""
        self._specs.append(spec)
        logger.debug("路由已注册: %s %s", spec.methods, spec.path)

    def add_route(
        self,
        path: str,
        handler: Callable[..., Any],
        methods: list[str] | None = None,
        tags: list[str] | None = None,
        summary: str = "",
        required_role: Role | None = None,
        auth_required: bool = True,
    ) -> None:
        """便捷注册。"""
        self.add(RouteSpec(
            path=path,
            methods=methods or ["GET"],
            handler=handler,
            tags=tags or [],
            summary=summary,
            required_role=required_role,
            auth_required=auth_required,
        ))

    def specs(self) -> list[RouteSpec]:
        return list(self._specs)

    def build_router(self, prefix: str = "") -> APIRouter:
        """构建 FastAPI 路由,带守卫装饰。"""
        router = APIRouter(prefix=prefix)
        for spec in self._specs:
            # 包装 handler:加上守卫(用 Depends 形式注入 user)
            for method in spec.methods:
                final_handler = self._build_guarded_handler(spec, method)
                router.add_api_route(
                    spec.path,
                    final_handler,
                    methods=[method],
                    **spec.to_route_kwargs(),
                )
        return router

    def _build_guarded_handler(self, spec: RouteSpec, method: str):
        """基于 spec 构建受保护的 handler。"""
        import inspect
        from fastapi import Depends

        handler = spec.handler
        is_async = _is_async(handler)
        handler_sig = inspect.signature(handler)
        handler_params = set(handler_sig.parameters.keys())

        if spec.required_role is None:
            # 无守卫,直接返回
            return handler

        # 包装成接受 user 依赖的版本
        from app.api.deps import get_current_user

        if is_async:
            async def guarded(*args, **kwargs):
                user = kwargs.get("current_user")
                if user is None:
                    request = kwargs.get("request")
                    if request is not None and hasattr(request.state, "current_user"):
                        user = request.state.current_user
                if user is None:
                    raise HTTPException(401, "未登录")
                user_role = user.get("role") if isinstance(user, dict) else getattr(user, "role", None)
                if not _has_role(user_role, spec.required_role):
                    raise HTTPException(403, f"需要角色 {spec.required_role.value}")
                # 过滤掉 current_user(原 handler 不需要)
                filtered = {k: v for k, v in kwargs.items() if k in handler_params or k == "request"}
                return await handler(*args, **filtered)
        else:
            def guarded(*args, **kwargs):
                user = kwargs.get("current_user")
                if user is None:
                    request = kwargs.get("request")
                    if request is not None and hasattr(request.state, "current_user"):
                        user = request.state.current_user
                if user is None:
                    raise HTTPException(401, "未登录")
                user_role = user.get("role") if isinstance(user, dict) else getattr(user, "role", None)
                if not _has_role(user_role, spec.required_role):
                    raise HTTPException(403, f"需要角色 {spec.required_role.value}")
                filtered = {k: v for k, v in kwargs.items() if k in handler_params or k == "request"}
                return handler(*args, **filtered)

        # 通过 inspect 让 FastAPI 看到签名
        new_params = []
        for name, param in handler_sig.parameters.items():
            new_params.append(param)
        new_params.append(
            inspect.Parameter(
                "current_user",
                inspect.Parameter.KEYWORD_ONLY,
                annotation=dict,
                default=Depends(get_current_user),
            )
        )
        guarded.__signature__ = handler_sig.replace(parameters=new_params)  # type: ignore[attr-defined]
        guarded.__name__ = getattr(handler, "__name__", "guarded")
        return guarded


# ─── 工具函数 ───
_ROLE_HIERARCHY: dict[Role, int] = {
    Role.USER: 1,
    Role.AUDITOR: 2,
    Role.ADMIN: 3,
    Role.SUPERADMIN: 4,
}


def _has_role(user_role: str | None, required: Role) -> bool:
    """检查用户角色是否 >= 必需角色。"""
    if not user_role:
        return False
    try:
        user_rank = _ROLE_HIERARCHY.get(Role(user_role), 0)
        required_rank = _ROLE_HIERARCHY.get(required, 99)
        return user_rank >= required_rank
    except ValueError:
        return False


def _is_async(fn: Callable[..., Any]) -> bool:
    import inspect
    return inspect.iscoroutinefunction(fn)


# ─── 装饰器工厂 ───
def require_role(role: Role):
    """装饰器:要求最低角色等级。"""
    def _deco(fn: Callable[..., Any]) -> Callable[..., Any]:
        setattr(fn, "_required_role", role)
        return fn
    return _deco


def require_auth(fn: Callable[..., Any]) -> Callable[..., Any]:
    """装饰器:标记需要登录。"""
    setattr(fn, "_auth_required", True)
    return fn


def rate_limit(value: str):
    """装饰器:声明限流(供 slowapi 或自研限流读取)。"""
    def _deco(fn: Callable[..., Any]) -> Callable[..., Any]:
        setattr(fn, "_rate_limit", value)
        return fn
    return _deco


# ─── 全局注册表 ───
_global_registry = RouteRegistry()


def get_registry() -> RouteRegistry:
    """获取全局路由注册表。"""
    return _global_registry


__all__ = [
    "Role",
    "RouteSpec",
    "RouteRegistry",
    "require_role",
    "require_auth",
    "rate_limit",
    "get_registry",
]
