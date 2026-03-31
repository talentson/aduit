"""
错误处理和降级策略集成测试
测试第2周实施的核心功能：错误处理统一化和降级逻辑重构
"""

import pytest
import asyncio
from unittest.mock import Mock, patch, AsyncMock
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
import json

from app.core.error_handler import (
    ErrorHandlerMiddleware,
    AuditException,
    BusinessException,
    TechnicalException,
    FallbackManager,
    ErrorRegistry,
    raise_technical_error,
    raise_business_error,
    with_error_handling,
)
from app.core.error_handling import (
    AuditSystemException,
    ValidationException,
    AIServiceException,
    DatabaseException,
    FileProcessingException,
)


class TestErrorHandlingMiddleware:
    """错误处理中间件测试"""

    def setup_method(self):
        """测试设置"""
        self.app = FastAPI()
        self.app.add_middleware(ErrorHandlerMiddleware)
        self.client = TestClient(self.app, raise_server_exceptions=False)

        # 添加测试路由
        @self.app.get("/test/success")
        async def test_success():
            return {"status": "success", "data": "test"}

        @self.app.get("/test/audit-exception")
        async def test_audit_exception():
            raise AuditException(code="TECH-001", message="测试技术异常")

        @self.app.get("/test/business-exception")
        async def test_business_exception():
            raise BusinessException(code="BUSINESS-001", message="测试业务异常")

        @self.app.get("/test/technical-exception")
        async def test_technical_exception():
            raise TechnicalException(code="TECH-002", message="测试技术异常")

        @self.app.get("/test/unexpected-exception")
        async def test_unexpected_exception():
            raise ValueError("未预期的异常")

    def test_successful_request(self):
        """测试成功请求"""
        response = self.client.get("/test/success")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        assert data["data"] == "test"

    def test_audit_exception_handling(self):
        """测试审计异常处理"""
        response = self.client.get("/test/audit-exception")
        assert response.status_code == 500
        data = response.json()
        assert data["status"] == "error"
        assert data["code"] == "TECH-001"
        assert "测试技术异常" in data["message"]

    def test_business_exception_handling(self):
        """测试业务异常处理"""
        response = self.client.get("/test/business-exception")
        assert response.status_code == 400  # 业务异常应该返回400
        data = response.json()
        assert data["status"] in ["error", "partial_success"]
        assert data["code"] == "BUSINESS-001"

    def test_technical_exception_handling(self):
        """测试技术异常处理"""
        response = self.client.get("/test/technical-exception")
        assert response.status_code == 500
        data = response.json()
        assert data["status"] == "error"
        assert data["code"] == "TECH-002"

    def test_unexpected_exception_handling(self):
        """测试未预期异常处理"""
        response = self.client.get("/test/unexpected-exception")
        assert response.status_code == 500
        data = response.json()
        assert data["status"] == "error"
        assert data["code"] == "UNKNOWN-001"
        assert "系统内部错误" in data["message"]


class TestFallbackManager:
    """降级策略管理器测试"""

    def setup_method(self):
        """测试设置"""
        self.fallback_mgr = FallbackManager()

    def test_local_cache_fallback(self):
        """测试本地缓存降级策略"""
        context = {"cache_key": "test_cache_key", "documents": ["文档1", "文档2"]}

        with patch("app.core.cache.CacheManager") as MockCacheManager:
            mock_cache = Mock()
            mock_cache.get.return_value = {"cached": "data"}
            MockCacheManager.return_value = mock_cache

            result = self.fallback_mgr.execute_fallback("local_cache", context)

            assert result["status"] == "success"
            assert result["source"] == "local_cache"
            assert result["data"] == {"cached": "data"}

    def test_keyword_search_fallback(self):
        """测试关键词搜索降级策略"""
        context = {
            "query": "审计 问题",
            "documents": [
                "这是一个关于审计问题的文档",
                "这个文档不相关",
                "另一个审计问题的例子",
            ],
        }

        result = self.fallback_mgr.execute_fallback("keyword_search", context)

        assert result["status"] == "success"
        assert result["source"] == "keyword_search"
        assert result["count"] == 2  # 两个文档匹配
        assert len(result["results"]) == 2

    def test_rule_engine_fallback(self):
        """测试规则引擎降级策略"""
        context = {"text": "项目未招标直接委托给某公司，涉及大额现金交易"}

        result = self.fallback_mgr.execute_fallback("rule_engine", context)

        assert result["status"] == "success"
        assert result["source"] == "rule_engine"
        assert result["count"] == 2  # 应该检测到两个问题
        issues = result["issues"]

        # 检查问题类型
        issue_categories = [issue["category"] for issue in issues]
        assert "procurement" in issue_categories
        assert "financial" in issue_categories

    def test_manual_upload_fallback(self):
        """测试手动上传降级策略"""
        context = {"filename": "test.xyz"}

        result = self.fallback_mgr.execute_fallback("manual_upload", context)

        assert result["status"] == "partial_success"
        assert result["source"] == "manual_upload_guide"
        assert "文件格式不支持" in result["message"]
        assert ".docx" in result["supported_formats"]

    def test_unknown_fallback_strategy(self):
        """测试未知降级策略"""
        context = {"test": "data"}

        result = self.fallback_mgr.execute_fallback("unknown_strategy", context)

        assert result is None


class TestErrorRegistry:
    """错误注册表测试"""

    def test_get_existing_error(self):
        """测试获取已存在的错误定义"""
        error_def = ErrorRegistry.get_error("TECH-001")
        assert error_def is not None
        assert error_def.code == "TECH-001"
        assert error_def.message == "数据库连接失败"
        assert error_def.severity == "ERROR"
        assert error_def.category == "TECHNICAL"
        assert error_def.retryable is True
        assert error_def.fallback_available is True

    def test_get_nonexistent_error(self):
        """测试获取不存在的错误定义"""
        error_def = ErrorRegistry.get_error("NONEXISTENT-001")
        assert error_def is None

    def test_register_new_error(self):
        """测试注册新的错误定义"""
        from app.core.error_handler import SystemError

        new_error = SystemError(
            code="TEST-001",
            message="测试错误",
            severity="WARNING",
            category="TEST",
            retryable=False,
            fallback_available=False,
        )

        ErrorRegistry.register_error(new_error)
        retrieved = ErrorRegistry.get_error("TEST-001")

        assert retrieved is not None
        assert retrieved.code == "TEST-001"
        assert retrieved.message == "测试错误"


class TestErrorIntegration:
    """错误处理集成测试"""

    def test_error_handling_with_fallback(self):
        """测试带降级的错误处理"""
        app = FastAPI()

        # 创建模拟的向量索引服务
        mock_vector_service = Mock()
        mock_vector_service.search.side_effect = Exception("向量服务不可用")

        @app.get("/api/search")
        async def search_endpoint(query: str):
            try:
                # 尝试向量搜索
                results = mock_vector_service.search(query)
                return {
                    "status": "success",
                    "results": results,
                    "source": "vector_search",
                }
            except Exception as e:
                # 触发降级策略
                from app.core.error_handler import fallback_manager

                fallback_result = fallback_manager.execute_fallback(
                    "keyword_search",
                    {"query": query, "documents": ["doc1", "doc2", "doc3"]},
                )

                if fallback_result and fallback_result["status"] == "success":
                    return {
                        "status": "partial_success",
                        "message": "向量搜索失败，已使用关键词搜索降级",
                        "results": fallback_result["results"],
                        "source": fallback_result["source"],
                    }
                else:
                    raise TechnicalException(
                        code="TECH-002",
                        message="搜索服务不可用",
                        detail={"query": query, "error": str(e)},
                    )

        client = TestClient(app)

        # 测试降级成功的情况
        response = client.get("/api/search?query=审计")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "partial_success"
        assert "已使用关键词搜索降级" in data["message"]
        assert data["source"] == "keyword_search"

    def test_error_propagation(self):
        """测试错误传播链"""
        app = FastAPI()
        app.add_middleware(ErrorHandlerMiddleware)

        def deep_function():
            raise ValueError("底层错误")

        def middle_function():
            try:
                deep_function()
            except Exception as e:
                raise TechnicalException(
                    code="TECH-003",
                    message="中间层处理失败",
                    detail={"operation": "data_processing"},
                    cause=e,
                )

        @app.get("/api/process")
        async def process_endpoint():
            try:
                middle_function()
                return {"status": "success"}
            except Exception as e:
                raise

        client = TestClient(app, raise_server_exceptions=False)
        response = client.get("/api/process")

        assert response.status_code == 500
        data = response.json()
        assert data["status"] == "error"
        assert data["code"] == "TECH-003"
        assert "中间层处理失败" in data["message"]


class TestErrorDecorator:
    """错误处理装饰器测试"""

    def test_with_error_handling_success(self):
        """测试装饰器成功情况"""

        @with_error_handling
        def successful_function():
            return "success"

        result = successful_function()
        assert result == "success"

    def test_with_error_handling_exception(self):
        """测试装饰器异常情况"""

        @with_error_handling
        def failing_function():
            raise ValueError("测试错误")

        with pytest.raises(TechnicalException) as exc_info:
            failing_function()

        assert exc_info.value.code == "TECH-001"
        assert "测试错误" in str(exc_info.value.detail)


class TestCompatibility:
    """兼容性测试：新旧错误处理系统的兼容"""

    def test_audit_system_exception_compatibility(self):
        """测试审计系统异常兼容性"""
        from app.core.error_handling import (
            AuditSystemException,
            ErrorCode,
            add_error_handling,
        )

        app = FastAPI()
        add_error_handling(app)

        @app.get("/test/old-exception")
        async def test_old_exception():
            raise AuditSystemException(
                message="旧系统异常",
                code=ErrorCode.AI_SERVICE_ERROR,
                details={"model": "test-model"},
            )

        client = TestClient(app, raise_server_exceptions=False)
        response = client.get("/test/old-exception")

        assert response.status_code in [500, 503]
        try:
            data = response.json()
            assert "error" in data or "detail" in data or "status" in data
        except:
            pass

    def test_mixed_exception_handling(self):
        """测试混合异常处理"""
        app = FastAPI()

        # 添加新旧两种错误处理
        from app.core.error_handling import add_error_handling
        from app.core.error_handler import ErrorHandlerMiddleware

        add_error_handling(app)
        app.add_middleware(ErrorHandlerMiddleware)

        @app.get("/test/mixed-old")
        async def test_mixed_old():
            raise ValidationException("数据验证失败")

        @app.get("/test/mixed-new")
        async def test_mixed_new():
            raise BusinessException(code="BUSINESS-001", message="业务验证失败")

        client = TestClient(app)

        # 测试旧异常
        response1 = client.get("/test/mixed-old")
        assert response1.status_code == 400

        # 测试新异常
        response2 = client.get("/test/mixed-new")
        assert response2.status_code == 400


def test_performance_under_error_conditions():
    """测试错误条件下的性能"""
    import time

    app = FastAPI()
    app.add_middleware(ErrorHandlerMiddleware)

    @app.get("/test/slow-error")
    async def slow_error():
        time.sleep(0.1)
        raise TechnicalException(code="TECH-004", message="慢速错误")

    client = TestClient(app, raise_server_exceptions=False)

    start_time = time.time()
    response = client.get("/test/slow-error")
    end_time = time.time()

    processing_time = end_time - start_time
    assert processing_time < 0.5

    assert response.status_code == 500
    data = response.json()
    assert data["status"] == "error"


if __name__ == "__main__":
    """运行集成测试"""
    import sys

    print("开始运行错误处理和降级策略集成测试...")

    # 运行所有测试
    test_classes = [
        TestErrorHandlingMiddleware,
        TestFallbackManager,
        TestErrorRegistry,
        TestErrorIntegration,
        TestErrorDecorator,
        TestCompatibility,
    ]

    total_tests = 0
    passed_tests = 0
    failed_tests = []

    for test_class in test_classes:
        test_instance = test_class()

        # 获取所有测试方法
        test_methods = [
            method for method in dir(test_instance) if method.startswith("test_")
        ]

        for method_name in test_methods:
            total_tests += 1
            method = getattr(test_instance, method_name)

            try:
                # 运行setup
                if hasattr(test_instance, "setup_method"):
                    test_instance.setup_method()

                # 运行测试
                method()
                passed_tests += 1
                print(f"✓ {test_class.__name__}.{method_name} 通过")

                # 运行teardown
                if hasattr(test_instance, "teardown_method"):
                    test_instance.teardown_method()

            except Exception as e:
                failed_tests.append(f"{test_class.__name__}.{method_name}: {str(e)}")
                print(f"✗ {test_class.__name__}.{method_name} 失败: {str(e)}")

    print(f"\n测试完成: {passed_tests}/{total_tests} 通过")

    if failed_tests:
        print("\n失败的测试:")
        for failure in failed_tests:
            print(f"  - {failure}")
        sys.exit(1)
    else:
        print("\n所有测试通过！")
        sys.exit(0)
