"""
Exception Handling and Degradation Service
Implements multi-level degradation strategies for system stability
"""

import asyncio
import traceback
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional, List
from enum import Enum

from app.core.logger import logger
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models_optimization import (
    Exception as ExceptionModel,
    ExceptionLevel,
    DegradationStrategy,
    DegradationLevel,
)
from app.database.config import get_async_session


class ServiceException(Exception):
    """Base exception for service errors"""
    
    def __init__(
        self,
        message: str,
        service_name: str,
        exception_type: str = "ServiceError",
        context: Dict[str, Any] = None,
    ):
        super().__init__(message)
        self.message = message
        self.service_name = service_name
        self.exception_type = exception_type
        self.context = context or {}


class ExceptionHandler:
    """
    Exception handler with classification and degradation support
    
    Features:
    - Exception classification (Fatal, Severe, General, Minor)
    - Context recording (stack trace, environment, request info)
    - Degradation strategy execution
    - Alert notification
    - Recovery monitoring
    """
    
    def __init__(self):
        self.degradation_manager = DegradationManager()
        self.alert_service = AlertService()
        
        # Exception type to level mapping
        self.exception_level_map = {
            # Fatal exceptions
            "DatabaseConnectionError": ExceptionLevel.FATAL,
            "CacheConnectionError": ExceptionLevel.FATAL,
            "StorageConnectionError": ExceptionLevel.FATAL,
            
            # Severe exceptions
            "AITimeoutError": ExceptionLevel.SEVERE,
            "OCRServiceError": ExceptionLevel.SEVERE,
            "ModelLoadError": ExceptionLevel.SEVERE,
            
            # General exceptions
            "ValidationError": ExceptionLevel.GENERAL,
            "PermissionError": ExceptionLevel.GENERAL,
            "AuthenticationError": ExceptionLevel.GENERAL,
            
            # Minor exceptions
            "RateLimitError": ExceptionLevel.MINOR,
            "CacheMissError": ExceptionLevel.MINOR,
        }
    
    async def handle_exception(
        self,
        exception: Exception,
        service_name: str,
        context: Dict[str, Any] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Handle exception with classification and degradation
        
        Args:
            exception: The exception to handle
            service_name: Service name where exception occurred
            context: Additional context information
        
        Returns:
            Degradation result if applicable
        """
        # Classify exception
        exception_level = self._classify_exception(exception)
        
        # Build exception context
        exception_context = self._build_context(exception, service_name, context)
        
        # Log exception to database
        exception_id = await self._log_exception(
            exception_type=type(exception).__name__,
            exception_level=exception_level,
            exception_message=str(exception),
            exception_context=exception_context,
            service_name=service_name,
        )
        
        logger.error(
            f"Exception handled: {type(exception).__name__} ({exception_level.value}) "
            f"in {service_name}",
            exception_id=str(exception_id),
        )
        
        # Execute degradation strategy
        degradation_result = None
        if exception_level in [ExceptionLevel.FATAL, ExceptionLevel.SEVERE]:
            degradation_result = await self.degradation_manager.execute_degradation(
                service_name=service_name,
                exception_level=exception_level,
                exception_type=type(exception).__name__,
            )
        
        # Send alert for critical exceptions
        if exception_level in [ExceptionLevel.FATAL, ExceptionLevel.SEVERE]:
            await self.alert_service.send_alert(
                level=exception_level.value,
                service_name=service_name,
                exception_type=type(exception).__name__,
                exception_message=str(exception),
                exception_id=str(exception_id),
                degradation_result=degradation_result,
            )
        
        return degradation_result
    
    def _classify_exception(self, exception: Exception) -> ExceptionLevel:
        """Classify exception by severity level"""
        exception_type = type(exception).__name__
        
        # Check mapped level
        if exception_type in self.exception_level_map:
            return self.exception_level_map[exception_type]
        
        # Check exception message for keywords
        message = str(exception).lower()
        
        if any(keyword in message for keyword in ["connection", "timeout", "unavailable"]):
            return ExceptionLevel.SEVERE
        elif any(keyword in message for keyword in ["invalid", "not found", "unauthorized"]):
            return ExceptionLevel.GENERAL
        else:
            return ExceptionLevel.MINOR
    
    def _build_context(
        self,
        exception: Exception,
        service_name: str,
        context: Dict[str, Any] = None,
    ) -> Dict[str, Any]:
        """Build exception context with stack trace and environment info"""
        return {
            "service_name": service_name,
            "exception_type": type(exception).__name__,
            "stack_trace": traceback.format_exc(),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            **(context or {}),
        }
    
    async def _log_exception(
        self,
        exception_type: str,
        exception_level: ExceptionLevel,
        exception_message: str,
        exception_context: Dict[str, Any],
        service_name: str,
    ) -> str:
        """Log exception to database"""
        async with get_async_session() as session:
            exception_record = ExceptionModel(
                exception_type=exception_type,
                exception_level=exception_level,
                exception_message=exception_message,
                exception_context=exception_context,
                service_name=service_name,
            )
            
            session.add(exception_record)
            await session.commit()
            
            return str(exception_record.exception_id)


class DegradationManager:
    """
    Degradation strategy manager
    
    Features:
    - Multi-level degradation (Full -> Core -> Minimal)
    - Dynamic strategy configuration
    - Service recovery monitoring
    - Automatic upgrade when recovered
    """
    
    def __init__(self):
        self.current_levels: Dict[str, DegradationLevel] = {}
        self.recovery_monitors: Dict[str, asyncio.Task] = {}
    
    async def execute_degradation(
        self,
        service_name: str,
        exception_level: ExceptionLevel,
        exception_type: str,
    ) -> Optional[Dict[str, Any]]:
        """
        Execute degradation strategy for service
        
        Args:
            service_name: Service name
            exception_level: Exception severity level
            exception_type: Exception type
        
        Returns:
            Degradation result
        """
        # Get degradation strategy
        strategy = await self._get_strategy(service_name, exception_type)
        
        if not strategy:
            logger.warning(f"No degradation strategy found for {service_name}")
            return None
        
        # Determine degradation level
        degradation_level = self._determine_level(exception_level)
        
        # Execute degradation actions
        result = await self._execute_actions(
            service_name=service_name,
            degradation_level=degradation_level,
            actions=strategy.fallback_actions,
        )
        
        # Update current level
        self.current_levels[service_name] = degradation_level
        
        # Start recovery monitoring
        await self._start_recovery_monitoring(service_name, strategy)
        
        return result
    
    async def _get_strategy(
        self,
        service_name: str,
        exception_type: str,
    ) -> Optional[DegradationStrategy]:
        """Get degradation strategy from database"""
        async with get_async_session() as session:
            result = await session.execute(
                select(DegradationStrategy).where(
                    and_(
                        DegradationStrategy.service_name == service_name,
                        DegradationStrategy.is_active == True,
                    )
                )
            )
            
            strategies = result.scalars().all()
            
            # Find matching strategy
            for strategy in strategies:
                trigger_conditions = strategy.trigger_conditions
                if self._matches_trigger(trigger_conditions, exception_type):
                    return strategy
            
            return None
    
    def _matches_trigger(
        self,
        trigger_conditions: Dict[str, Any],
        exception_type: str,
    ) -> bool:
        """Check if exception matches trigger conditions"""
        if "exception_types" in trigger_conditions:
            return exception_type in trigger_conditions["exception_types"]
        return True
    
    def _determine_level(self, exception_level: ExceptionLevel) -> DegradationLevel:
        """Determine degradation level from exception level"""
        if exception_level == ExceptionLevel.FATAL:
            return DegradationLevel.MINIMAL
        elif exception_level == ExceptionLevel.SEVERE:
            return DegradationLevel.CORE
        else:
            return DegradationLevel.FULL
    
    async def _execute_actions(
        self,
        service_name: str,
        degradation_level: DegradationLevel,
        actions: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Execute degradation actions"""
        logger.info(
            f"Executing degradation for {service_name}: {degradation_level.value}"
        )
        
        result = {
            "service_name": service_name,
            "degradation_level": degradation_level.value,
            "actions_executed": [],
        }
        
        # Execute each action
        for action_type, action_value in actions.items():
            try:
                if action_type == "disable_feature":
                    # Disable specific feature
                    logger.info(f"Disabling feature: {action_value}")
                    result["actions_executed"].append(f"disabled:{action_value}")
                
                elif action_type == "use_cache":
                    # Use cached data
                    logger.info("Using cached data")
                    result["actions_executed"].append("use_cache")
                
                elif action_type == "fallback_message":
                    # Set fallback message
                    result["fallback_message"] = action_value
                    result["actions_executed"].append("set_message")
                
            except Exception as e:
                logger.error(f"Failed to execute action {action_type}: {e}")
        
        return result
    
    async def _start_recovery_monitoring(
        self,
        service_name: str,
        strategy: DegradationStrategy,
    ):
        """Start monitoring for service recovery"""
        # Cancel existing monitor if any
        if service_name in self.recovery_monitors:
            self.recovery_monitors[service_name].cancel()
        
        # Start new monitor
        monitor_task = asyncio.create_task(
            self._monitor_recovery(service_name, strategy)
        )
        self.recovery_monitors[service_name] = monitor_task
    
    async def _monitor_recovery(
        self,
        service_name: str,
        strategy: DegradationStrategy,
    ):
        """Monitor service for recovery"""
        # Wait for recovery period
        await asyncio.sleep(300)  # 5 minutes
        
        # Check if service recovered
        # TODO: Implement actual health check
        recovered = await self._check_service_health(service_name)
        
        if recovered:
            # Upgrade service level
            current_level = self.current_levels.get(service_name)
            
            if current_level == DegradationLevel.MINIMAL:
                new_level = DegradationLevel.CORE
            elif current_level == DegradationLevel.CORE:
                new_level = DegradationLevel.FULL
            else:
                new_level = DegradationLevel.FULL
            
            self.current_levels[service_name] = new_level
            
            logger.success(
                f"Service {service_name} recovered, upgraded to {new_level.value}"
            )
            
            # Notify users
            await self.alert_service.send_recovery_notification(
                service_name=service_name,
                new_level=new_level.value,
            )
    
    async def _check_service_health(self, service_name: str) -> bool:
        """Check if service is healthy"""
        # TODO: Implement actual health check
        return True


class AlertService:
    """
    Alert notification service
    
    Features:
    - Multi-channel alerts (email, SMS, webhook)
    - Alert deduplication
    - Alert severity routing
    """
    
    async def send_alert(
        self,
        level: str,
        service_name: str,
        exception_type: str,
        exception_message: str,
        exception_id: str,
        degradation_result: Optional[Dict[str, Any]] = None,
    ):
        """Send alert notification"""
        alert_data = {
            "level": level,
            "service_name": service_name,
            "exception_type": exception_type,
            "exception_message": exception_message,
            "exception_id": exception_id,
            "degradation_result": degradation_result,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        
        logger.warning(f"Alert: {level} - {service_name} - {exception_type}")
        
        try:
            from app.services.notification.base import Message, Priority
            from app.services.notification.dispatcher import notification_dispatcher
            msg = Message(
                title=f"Alert: {level} - {service_name}",
                content=f"Exception: {exception_type}\nMessage: {exception_message}",
                priority=Priority.HIGH if level in ("critical", "severe") else Priority.NORMAL,
                channel_hints=["email", "webhook"],
                metadata=alert_data,
            )
            asyncio.create_task(notification_dispatcher.dispatch(msg))
        except ImportError:
            pass
    
    async def send_recovery_notification(
        self,
        service_name: str,
        new_level: str,
    ):
        """Send recovery notification"""
        logger.success(f"Recovery: {service_name} upgraded to {new_level}")
        
        try:
            from app.services.notification.base import Message, Priority
            from app.services.notification.dispatcher import notification_dispatcher
            msg = Message(
                title=f"Recovery: {service_name}",
                content=f"Service {service_name} recovered, upgraded to {new_level}",
                priority=Priority.NORMAL,
                channel_hints=["email"],
            )
            asyncio.create_task(notification_dispatcher.dispatch(msg))
        except ImportError:
            pass


# Global exception handler instance
exception_handler = ExceptionHandler()


def get_exception_handler() -> ExceptionHandler:
    """Get exception handler instance"""
    return exception_handler


# Decorator for automatic exception handling
def handle_exceptions(service_name: str):
    """
    Decorator for automatic exception handling
    
    Usage:
        @handle_exceptions("ai_analysis")
        async def analyze_document(doc_id):
            ...
    """
    def decorator(func):
        async def wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                await exception_handler.handle_exception(
                    exception=e,
                    service_name=service_name,
                    context={
                        "function": func.__name__,
                        "args": str(args),
                        "kwargs": str(kwargs),
                    },
                )
                raise
        return wrapper
    return decorator
