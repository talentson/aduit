"""
Unit Tests for Exception Handling and Degradation Service
"""

import pytest
import asyncio
from datetime import datetime
from unittest.mock import Mock, AsyncMock, patch

from app.services.exception_service import (
    ExceptionHandler,
    DegradationManager,
    ExceptionLevel,
    DegradationLevel,
    ServiceException,
    handle_exceptions,
)


class TestExceptionHandler:
    """Test exception handler functionality"""
    
    @pytest.fixture
    def handler(self):
        """Create exception handler instance"""
        return ExceptionHandler()
    
    def test_classify_exception_fatal(self, handler):
        """Test classification of fatal exceptions"""
        exception = ConnectionError("Database connection failed")
        level = handler._classify_exception(exception)
        assert level == ExceptionLevel.FATAL
    
    def test_classify_exception_severe(self, handler):
        """Test classification of severe exceptions"""
        exception = TimeoutError("AI analysis timeout")
        level = handler._classify_exception(exception)
        assert level == ExceptionLevel.SEVERE
    
    def test_classify_exception_general(self, handler):
        """Test classification of general exceptions"""
        exception = ValueError("Invalid input data")
        level = handler._classify_exception(exception)
        assert level == ExceptionLevel.GENERAL
    
    def test_classify_exception_minor(self, handler):
        """Test classification of minor exceptions"""
        exception = Exception("Unknown error")
        level = handler._classify_exception(exception)
        assert level == ExceptionLevel.MINOR
    
    def test_build_context(self, handler):
        """Test exception context building"""
        exception = ValueError("Test error")
        context = handler._build_context(
            exception=exception,
            service_name="test_service",
            context={"user_id": "123"},
        )
        
        assert context["service_name"] == "test_service"
        assert context["exception_type"] == "ValueError"
        assert "stack_trace" in context
        assert context["user_id"] == "123"
        assert "timestamp" in context
    
    @pytest.mark.asyncio
    async def test_handle_exception(self, handler):
        """Test exception handling flow"""
        exception = TimeoutError("AI timeout")
        
        with patch.object(handler, '_log_exception', new_callable=AsyncMock) as mock_log:
            mock_log.return_value = "exception-123"
            
            with patch.object(handler.degradation_manager, 'execute_degradation', new_callable=AsyncMock) as mock_degrade:
                mock_degrade.return_value = {"degraded": True}
                
                with patch.object(handler.alert_service, 'send_alert', new_callable=AsyncMock):
                    result = await handler.handle_exception(
                        exception=exception,
                        service_name="ai_service",
                        context={"request_id": "req-123"},
                    )
                    
                    # Verify degradation was called for severe exception
                    assert result is not None
                    mock_degrade.assert_called_once()
                    
                    # Verify exception was logged
                    mock_log.assert_called_once()


class TestDegradationManager:
    """Test degradation manager functionality"""
    
    @pytest.fixture
    def manager(self):
        """Create degradation manager instance"""
        return DegradationManager()
    
    def test_determine_level_fatal(self, manager):
        """Test degradation level determination for fatal exceptions"""
        level = manager._determine_level(ExceptionLevel.FATAL)
        assert level == DegradationLevel.MINIMAL
    
    def test_determine_level_severe(self, manager):
        """Test degradation level determination for severe exceptions"""
        level = manager._determine_level(ExceptionLevel.SEVERE)
        assert level == DegradationLevel.CORE
    
    def test_determine_level_general(self, manager):
        """Test degradation level determination for general exceptions"""
        level = manager._determine_level(ExceptionLevel.GENERAL)
        assert level == DegradationLevel.FULL
    
    @pytest.mark.asyncio
    async def test_execute_actions(self, manager):
        """Test degradation action execution"""
        actions = {
            "disable_feature": "advanced_analysis",
            "use_cache": True,
            "fallback_message": "Service degraded",
        }
        
        result = await manager._execute_actions(
            service_name="ai_service",
            degradation_level=DegradationLevel.CORE,
            actions=actions,
        )
        
        assert result["service_name"] == "ai_service"
        assert result["degradation_level"] == "核心功能"
        assert len(result["actions_executed"]) > 0
        assert "fallback_message" in result
    
    def test_matches_trigger(self, manager):
        """Test trigger condition matching"""
        # Test matching exception type
        trigger = {"exception_types": ["TimeoutError", "ConnectionError"]}
        assert manager._matches_trigger(trigger, "TimeoutError") is True
        assert manager._matches_trigger(trigger, "ValueError") is False
        
        # Test no specific trigger
        trigger = {}
        assert manager._matches_trigger(trigger, "AnyError") is True


class TestServiceException:
    """Test custom service exception"""
    
    def test_service_exception_creation(self):
        """Test service exception creation"""
        exception = ServiceException(
            message="AI service failed",
            service_name="ai_service",
            exception_type="AIError",
            context={"model": "llama3"},
        )
        
        assert str(exception) == "AI service failed"
        assert exception.service_name == "ai_service"
        assert exception.exception_type == "AIError"
        assert exception.context["model"] == "llama3"


class TestHandleExceptionsDecorator:
    """Test exception handling decorator"""
    
    @pytest.mark.asyncio
    async def test_decorator_success(self):
        """Test decorator with successful function"""
        @handle_exceptions("test_service")
        async def successful_function():
            return "success"
        
        result = await successful_function()
        assert result == "success"
    
    @pytest.mark.asyncio
    async def test_decorator_exception(self):
        """Test decorator with exception"""
        @handle_exceptions("test_service")
        async def failing_function():
            raise ValueError("Test error")
        
        with patch('app.services.exception_service.exception_handler.handle_exception', new_callable=AsyncMock):
            with pytest.raises(ValueError):
                await failing_function()


class TestExceptionLevelEnum:
    """Test exception level enumeration"""
    
    def test_exception_levels(self):
        """Test exception level values"""
        assert ExceptionLevel.FATAL.value == "致命"
        assert ExceptionLevel.SEVERE.value == "严重"
        assert ExceptionLevel.GENERAL.value == "一般"
        assert ExceptionLevel.MINOR.value == "轻微"


class TestDegradationLevelEnum:
    """Test degradation level enumeration"""
    
    def test_degradation_levels(self):
        """Test degradation level values"""
        assert DegradationLevel.FULL.value == "完全功能"
        assert DegradationLevel.CORE.value == "核心功能"
        assert DegradationLevel.MINIMAL.value == "最小功能"


# Integration tests
class TestExceptionHandlingIntegration:
    """Integration tests for exception handling"""
    
    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_full_exception_flow(self):
        """Test complete exception handling flow"""
        handler = ExceptionHandler()
        
        # Simulate exception
        exception = TimeoutError("AI analysis timeout after 30s")
        
        # Handle exception
        with patch.object(handler, '_log_exception', new_callable=AsyncMock) as mock_log:
            mock_log.return_value = "exception-uuid"
            
            with patch.object(handler.degradation_manager, '_get_strategy', new_callable=AsyncMock) as mock_strategy:
                mock_strategy.return_value = Mock(
                    trigger_conditions={},
                    fallback_actions={
                        "disable_feature": "advanced_analysis",
                        "use_cache": True,
                    }
                )
                
                result = await handler.handle_exception(
                    exception=exception,
                    service_name="ai_analysis",
                )
                
                # Verify exception was logged
                mock_log.assert_called_once()
                
                # Verify result contains degradation info
                if result:
                    assert "service_name" in result
                    assert "degradation_level" in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
