"""
API装饰器测试
"""

import pytest
from fastapi import APIRouter
from app.api.decorators import api_route, get_api_router


@pytest.fixture
def test_router():
    """测试路由器"""
    return get_api_router("test")


def test_api_route_decorator():
    """测试API路由装饰器"""
    # 定义测试函数
    @api_route("/test", methods=["GET"], tags=["test"], router_name="test")
    def test_endpoint():
        return {"message": "test"}
    
    # 获取路由器
    router = get_api_router("test")
    
    # 验证路由是否注册成功
    assert len(router.routes) == 1
    assert router.routes[0].path == "/test"
    assert "GET" in router.routes[0].methods
    assert ["test"] == router.routes[0].tags


def test_get_api_router():
    """测试获取API路由器"""
    # 获取默认路由器
    default_router = get_api_router()
    assert isinstance(default_router, APIRouter)
    
    # 获取指定名称的路由器
    named_router = get_api_router("test")
    assert isinstance(named_router, APIRouter)
    assert named_router != default_router