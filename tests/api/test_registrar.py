"""
API注册器测试
"""

import pytest
from fastapi import APIRouter
from app.api.registrar import api_registration_manager


@pytest.fixture
def test_router():
    """测试路由器"""
    return APIRouter()


def test_register_module():
    """测试注册模块"""
    # 测试注册一个不存在的模块
    result = api_registration_manager.register_module("non_existent_module")
    assert result is False


def test_register_versioned_api(test_router):
    """测试注册版本化API"""
    # 注册版本化API
    api_registration_manager.register_versioned_api("v1", test_router)
    
    # 验证版本化API是否注册成功
    router = api_registration_manager.get_versioned_router("v1")
    assert router is test_router
    
    # 测试获取不存在的版本
    non_existent_router = api_registration_manager.get_versioned_router("v2")
    assert non_existent_router is None


def test_check_route_conflicts():
    """测试检查路由冲突"""
    # 检查路由冲突
    conflicts = api_registration_manager.check_route_conflicts()
    assert isinstance(conflicts, list)