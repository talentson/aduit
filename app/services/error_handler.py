"""
审计AI系统异常处理模块
提供异常分类、多级降级策略、熔断器等能力
"""

import time
from app.core.logger import logger
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Type
from dataclasses import dataclass, field
from functools import wraps
import asyncio

# logger migrated to app.core.logger
class ErrorType(Enum):
    """异常类型分类"""
    TRANSIENT = "transient"      # 临时性错误，可重试
    RESOURCE = "resource"        # 资源不足，需要扩容
    CONFIG = "config"           # 配置错误，需要修复
    DATA = "data"               # 数据错误，需要校正
    UNKNOWN = "unknown"         # 未知错误


class ServiceStatus(Enum):
    """服务状态"""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    FAILED = "failed"


@dataclass
class ErrorContext:
    """错误上下文"""
    error: Exception
    error_type: ErrorType
    service_name: str
    operation: str
    timestamp: float = field(default_factory=time.time)
    retry_count: int = 0
    original_error: str = ""


@dataclass
class RetryConfig:
    """重试配置"""
    max_retries: int = 3
    base_delay: float = 1.0      # 基础延迟（秒）
    max_delay: float = 30.0      # 最大延迟（秒）
    exponential_base: float = 2.0  # 指数退避基数
    jitter: bool = True          # 是否添加随机抖动


class CircuitBreaker:
    """熔断器实现"""
    
    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: float = 60.0,
        half_open_max_calls: int = 3
    ):
        self.failure_threshold = failure_threshold  # 触发熔断的失败次数
        self.recovery_timeout = recovery_timeout    # 恢复超时时间
        self.half_open_max_calls = half_open_max_calls  # 半开状态最大调用次数
        
        self.failure_count = 0
        self.last_failure_time: Optional[float] = None
        self.state = "closed"  # closed, open, half-open
        self.half_open_calls = 0
    
    def call(self, func: Callable, *args, **kwargs):
        """执行函数调用"""
        if self.state == "open":
            if self._should_attempt_reset():
                self.state = "half-open"
                self.half_open_calls = 0
            else:
                raise CircuitBreakerOpenError("Circuit breaker is open")
        
        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        except Exception as e:
            self._on_failure()
            raise
    
    def _should_attempt_reset(self) -> bool:
        """判断是否应该尝试恢复"""
        if self.last_failure_time is None:
            return True
        return time.time() - self.last_failure_time >= self.recovery_timeout
    
    def _on_success(self):
        """调用成功处理"""
        if self.state == "half-open":
            self.half_open_calls += 1
            if self.half_open_calls >= self.half_open_max_calls:
                self.state = "closed"
                self.failure_count = 0
                logger.info("Circuit breaker reset to closed state")
        elif self.state == "closed":
            self.failure_count = 0
    
    def _on_failure(self):
        """调用失败处理"""
        self.failure_count += 1
        self.last_failure_time = time.time()
        
        if self.state == "half-open":
            self.state = "open"
            logger.warning("Circuit breaker opened after half-open call failed")
        elif self.failure_count >= self.failure_threshold:
            self.state = "open"
            logger.warning(f"Circuit breaker opened after {self.failure_count} failures")


class CircuitBreakerOpenError(Exception):
    """熔断器打开异常"""
    pass


class DegradationLevel(Enum):
    """降级级别"""
    FULL = "full"           # 完整功能
    LIMITED = "limited"     # 限制功能
    BASIC = "basic"         # 基础功能
    EMERGENCY = "emergency" # 应急模式


class ServiceDegradationManager:
    """服务降级管理器"""
    
    def __init__(self):
        self.services: Dict[str, ServiceStatus] = {}
        self.degradation_level: DegradationLevel = DegradationLevel.FULL
        self.fallback_handlers: Dict[str, Callable] = {}
        self.circuit_breakers: Dict[str, CircuitBreaker] = {}
        
        # 服务优先级（数字越小优先级越高）
        self.service_priority = {
            "llm_service": 1,
            "document_parser": 2,
            "rules_database": 3,
            "knowledge_base": 4,
        }
    
    def register_circuit_breaker(self, service_name: str, **config):
        """注册熔断器"""
        self.circuit_breakers[service_name] = CircuitBreaker(**config)
    
    def register_fallback(self, service_name: str, handler: Callable):
        """注册降级处理函数"""
        self.fallback_handlers[service_name] = handler
    
    def get_circuit_breaker(self, service_name: str) -> Optional[CircuitBreaker]:
        """获取熔断器"""
        return self.circuit_breakers.get(service_name)
    
    def update_service_status(self, service_name: str, status: ServiceStatus):
        """更新服务状态"""
        self.services[service_name] = status
        self._update_degradation_level()
    
    def _update_degradation_level(self):
        """更新降级级别"""
        failed_services = [
            name for name, status in self.services.items()
            if status == ServiceStatus.FAILED
        ]
        
        if not failed_services:
            self.degradation_level = DegradationLevel.FULL
        elif len(failed_services) <= 1:
            self.degradation_level = DegradationLevel.LIMITED
        elif len(failed_services) <= 2:
            self.degradation_level = DegradationLevel.BASIC
        else:
            self.degradation_level = DegradationLevel.EMERGENCY
        
        logger.info(f"Degradation level updated to: {self.degradation_level.value}")
    
    def get_available_services(self) -> List[str]:
        """获取可用的服务列表"""
        available = []
        for name, status in self.services.items():
            if status != ServiceStatus.FAILED:
                available.append(name)
        return sorted(available, key=lambda x: self.service_priority.get(x, 999))
    
    def execute_with_fallback(
        self,
        service_name: str,
        primary_func: Callable,
        *args,
        **kwargs
    ):
        """使用降级策略执行函数"""
        # 检查服务是否可用
        if service_name in self.services:
            status = self.services[service_name]
            if status == ServiceStatus.FAILED:
                fallback = self.fallback_handlers.get(service_name)
                if fallback:
                    logger.warning(f"Service {service_name} failed, using fallback")
                    return fallback(*args, **kwargs)
                raise ServiceUnavailableError(f"Service {service_name} is unavailable")
        
        # 使用熔断器执行
        cb = self.get_circuit_breaker(service_name)
        if cb:
            try:
                return cb.call(primary_func, *args, **kwargs)
            except CircuitBreakerOpenError:
                fallback = self.fallback_handlers.get(service_name)
                if fallback:
                    return fallback(*args, **kwargs)
                raise
        
        return primary_func(*args, **kwargs)


class ServiceUnavailableError(Exception):
    """服务不可用异常"""
    pass


# 全局降级管理器实例
degradation_manager = ServiceDegradationManager()


def classify_error(error: Exception) -> ErrorType:
    """错误分类"""
    error_msg = str(error).lower()
    
    # 网络相关错误 - 临时性
    if any(keyword in error_msg for keyword in ["timeout", "connection", "network", "reset"]):
        return ErrorType.TRANSIENT
    
    # 资源相关错误
    if any(keyword in error_msg for keyword in ["memory", "cpu", "disk", "quota", "limit"]):
        return ErrorType.RESOURCE
    
    # 配置相关错误
    if any(keyword in error_msg for keyword in ["config", "not found", "missing", "invalid"]):
        return ErrorType.CONFIG
    
    # 数据相关错误
    if any(keyword in error_msg for keyword in ["parse", "format", "invalid", "null", "empty"]):
        return ErrorType.DATA
    
    return ErrorType.UNKNOWN


def calculate_retry_delay(retry_count: int, config: RetryConfig) -> float:
    """计算重试延迟（指数退避）"""
    delay = config.base_delay * (config.exponential_base ** retry_count)
    delay = min(delay, config.max_delay)
    
    if config.jitter:
        import random
        delay = delay * (0.5 + random.random())
    
    return delay


def with_retry(
    max_retries: int = 3,
    retry_on: List[Type[Exception]] = None,
    retry_config: RetryConfig = None
):
    """重试装饰器"""
    if retry_config is None:
        retry_config = RetryConfig(max_retries=max_retries)
    if retry_on is None:
        retry_on = [Exception]
    
    def decorator(func: Callable):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            last_error = None
            for attempt in range(retry_config.max_retries + 1):
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
                    # 检查是否应该重试
                    should_retry = any(isinstance(e, exc_type) for exc_type in retry_on)
                    if not should_retry or attempt >= retry_config.max_retries:
                        raise
                    
                    last_error = e
                    delay = calculate_retry_delay(attempt, retry_config)
                    logger.warning(
                        f"Retry attempt {attempt + 1}/{retry_config.max_retries} "
                        f"for {func.__name__} after {delay:.2f}s: {str(e)}"
                    )
                    await asyncio.sleep(delay)
            
            raise last_error
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            last_error = None
            for attempt in range(retry_config.max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    # 检查是否应该重试
                    should_retry = any(isinstance(e, exc_type) for exc_type in retry_on)
                    if not should_retry or attempt >= retry_config.max_retries:
                        raise
                    
                    last_error = e
                    delay = calculate_retry_delay(attempt, retry_config)
                    logger.warning(
                        f"Retry attempt {attempt + 1}/{retry_config.max_retries} "
                        f"for {func.__name__} after {delay:.2f}s: {str(e)}"
                    )
                    time.sleep(delay)
            
            raise last_error
        
        # 根据函数类型选择包装器
        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper
    
    return decorator


def with_circuit_breaker(service_name: str, **cb_config):
    """熔断器装饰器"""
    cb = CircuitBreaker(**cb_config)
    degradation_manager.register_circuit_breaker(service_name, **cb_config)
    
    def decorator(func: Callable):
        @wraps(func)
        def wrapper(*args, **kwargs):
            return degradation_manager.execute_with_fallback(
                service_name, func, *args, **kwargs
            )
        return wrapper
    return decorator


# 预定义的重试配置
RETRY_CONFIGS = {
    "fast": RetryConfig(max_retries=2, base_delay=0.5, max_delay=2.0),
    "normal": RetryConfig(max_retries=3, base_delay=1.0, max_delay=10.0),
    "slow": RetryConfig(max_retries=5, base_delay=2.0, max_delay=30.0),
    "ai": RetryConfig(max_retries=3, base_delay=5.0, max_delay=60.0),
}
