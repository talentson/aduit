"""
API路由管理器
提供统一的APIRouter管理和版本注册功能
"""

from fastapi import APIRouter

_main_router: APIRouter | None = None


def get_main_router() -> APIRouter:
    """获取主路由器实例"""
    global _main_router
    if _main_router is None:
        from app.api.router import api_router

        _main_router = api_router
    return _main_router


def add_router(router: APIRouter, prefix: str = "", tags: list[str] | None = None) -> None:
    """添加子路由器到主路由器"""
    main_router = get_main_router()
    main_router.include_router(router, prefix=prefix, tags=tags or [])


def add_versioned_router(version: str, router: APIRouter) -> None:
    """添加版本化路由到主路由器"""
    main_router = get_main_router()
    prefix = f"/api/{version}"
    main_router.include_router(router, prefix=prefix, tags=[f"v{version}"])
