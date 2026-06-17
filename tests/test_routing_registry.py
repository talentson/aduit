"""Round 11 测试 - 路由注册表与守卫。"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.routing import Role, RouteRegistry, RouteSpec, get_registry, require_role, rate_limit


def test_registry_basic():
    """基本添加与构建。"""
    reg = RouteRegistry()

    async def handler():
        return {"ok": True}

    reg.add_route("/ping", handler, methods=["GET"], tags=["健康"])
    router = reg.build_router()
    assert len(router.routes) == 1


def test_registry_multiple_methods():
    """同一 path 多 method。"""
    reg = RouteRegistry()

    async def list_handler():
        return []

    async def create_handler(payload: dict):
        return payload

    reg.add_route("/items", list_handler, methods=["GET"])
    reg.add_route("/items", create_handler, methods=["POST"])
    router = reg.build_router()
    assert len(router.routes) == 2


def test_role_hierarchy():
    """superadmin > admin > auditor > user。"""
    from app.routing.registry import _has_role
    assert _has_role("superadmin", Role.ADMIN) is True
    assert _has_role("admin", Role.AUDITOR) is True
    assert _has_role("auditor", Role.ADMIN) is False
    assert _has_role("user", Role.AUDITOR) is False
    assert _has_role(None, Role.USER) is False


def test_decorator_marks():
    """装饰器应能在函数上打标记。"""
    @require_role(Role.ADMIN)
    @rate_limit("30/minute")
    async def delete_user():
        return {"deleted": True}

    assert getattr(delete_user, "_required_role", None) == Role.ADMIN
    assert getattr(delete_user, "_rate_limit", None) == "30/minute"


def test_route_spec_to_kwargs():
    """spec 应能产出 FastAPI kwargs。"""
    spec = RouteSpec(
        path="/x",
        methods=["GET"],
        handler=lambda: None,
        tags=["t"],
        summary="s",
    )
    kw = spec.to_route_kwargs()
    assert kw["tags"] == ["t"]
    assert kw["summary"] == "s"


def test_global_registry_singleton():
    """get_registry 应当返回同一实例。"""
    a = get_registry()
    b = get_registry()
    assert a is b


def test_route_with_admin_guard():
    """集成测试:admin 守卫。"""
    from app.api.deps import get_current_user
    from fastapi import Depends

    reg = RouteRegistry()

    async def admin_only():
        return {"secret": "data"}

    reg.add(RouteSpec(
        path="/admin/secret",
        methods=["GET"],
        handler=admin_only,
        required_role=Role.ADMIN,
    ))
    app = FastAPI()
    app.include_router(reg.build_router())

    # 不带 token - 401
    client = TestClient(app)
    r = client.get("/admin/secret")
    assert r.status_code == 401

    # mock admin
    async def mock_admin_user():
        return {"id": "1", "role": "admin"}

    app.dependency_overrides[get_current_user] = mock_admin_user
    r2 = client.get("/admin/secret")
    assert r2.status_code == 200
    assert r2.json() == {"secret": "data"}


def test_route_insufficient_role():
    """user 角色访问 admin 接口 - 403。"""
    from app.api.deps import get_current_user

    reg = RouteRegistry()

    async def admin_only():
        return {"secret": "data"}

    reg.add(RouteSpec(
        path="/admin/x",
        methods=["GET"],
        handler=admin_only,
        required_role=Role.ADMIN,
    ))
    app = FastAPI()
    app.include_router(reg.build_router())

    async def mock_user():
        return {"id": "1", "role": "user"}

    app.dependency_overrides[get_current_user] = mock_user
    client = TestClient(app)
    r = client.get("/admin/x")
    assert r.status_code == 403
