"""
路由生成器测试
"""

import pytest
from fastapi import APIRouter
from app.api.routes import get_main_router, add_router, add_versioned_router


@pytest.fixture
def test_router():
    """测试路由器"""
    return APIRouter()


def test_get_main_router():
    """测试获取主路由器"""
    # 获取主路由器
    main_router = get_main_router()
    assert isinstance(main_router, APIRouter)


def test_add_router(test_router):
    """测试添加路由器"""
    # 添加路由器
    add_router(test_router, prefix="/test", tags=["test"])
    
    # 获取主路由器并验证
    main_router = get_main_router()
    assert isinstance(main_router, APIRouter)


def test_add_versioned_router(test_router):
    """测试添加版本化路由器"""
    # 添加版本化路由器
    add_versioned_router("v1", test_router)
    
    # 获取主路由器并验证
    main_router = get_main_router()
    assert isinstance(main_router, APIRouter)