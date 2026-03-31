"""
断路器模块
实现断路器模式，防止级联故障
"""

import time
import threading
from enum import Enum
from typing import Any, Callable, Dict, Optional

from app.core.logger import logger


class CircuitState(Enum):
    """断路器状态"""
    CLOSED = "closed"      # 正常状态，允许请求通过
    OPEN = "open"          # 断开状态，拒绝所有请求
    HALF_OPEN = "half_open"  # 半开状态，允许部分请求通过以测试恢复


class CircuitBreakerError(Exception):
    """断路器打开异常"""
    pass


class CircuitBreaker:
    """断路器
    
    实现断路器模式，在服务故障时快速失败
    """
    
    def __init__(
        self,
        name: str = "default",
        failure_threshold: int = 5,
        success_threshold: int = 3,
        recovery_timeout: float = 60.0,
        half_open_max_calls: int = 3
    ):
        """初始化断路器
        
        Args:
            name: 断路器名称
            failure_threshold: 失败次数阈值，达到后断开
            success_threshold: 成功次数阈值，达到后恢复
            recovery_timeout: 恢复超时时间（秒）
            half_open_max_calls: 半开状态最大调用次数
        """
        self.name = name
        self.failure_threshold = failure_threshold
        self.success_threshold = success_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls
        
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time: Optional[float] = None
        self._half_open_calls = 0
        
        self._lock = threading.RLock()
        
        # 统计信息
        self._stats = {
            "total_calls": 0,
            "successful_calls": 0,
            "failed_calls": 0,
            "rejected_calls": 0,
            "state_changes": 0
        }
    
    @property
    def state(self) -> CircuitState:
        """获取当前状态"""
        return self._state
    
    @property
    def is_closed(self) -> bool:
        """是否处于关闭状态"""
        return self._state == CircuitState.CLOSED
    
    @property
    def is_open(self) -> bool:
        """是否处于打开状态"""
        return self._state == CircuitState.OPEN
    
    @property
    def is_half_open(self) -> bool:
        """是否处于半开状态"""
        return self._state == CircuitState.HALF_OPEN
    
    def _can_execute(self) -> bool:
        """检查是否可以执行请求"""
        with self._lock:
            if self._state == CircuitState.CLOSED:
                return True
            
            if self._state == CircuitState.OPEN:
                # 检查是否可以进入半开状态
                if self._can_try_recovery():
                    self._transition_to(CircuitState.HALF_OPEN)
                    return True
                return False
            
            if self._state == CircuitState.HALF_OPEN:
                # 半开状态下限制调用次数
                if self._half_open_calls < self.half_open_max_calls:
                    self._half_open_calls += 1
                    return True
                return False
            
            return False
    
    def _can_try_recovery(self) -> bool:
        """检查是否可以尝试恢复"""
        if self._last_failure_time is None:
            return True
        
        elapsed = time.time() - self._last_failure_time
        return elapsed >= self.recovery_timeout
    
    def _transition_to(self, new_state: CircuitState) -> None:
        """状态转换"""
        old_state = self._state
        self._state = new_state
        self._stats["state_changes"] += 1
        
        # 重置计数器
        if new_state == CircuitState.CLOSED:
            self._failure_count = 0
            self._success_count = 0
        elif new_state == CircuitState.HALF_OPEN:
            self._half_open_calls = 0
            self._success_count = 0
        
        logger.info(f"断路器 [{self.name}] 状态转换: {old_state.value} -> {new_state.value}")
    
    def _on_success(self) -> None:
        """成功回调"""
        with self._lock:
            self._stats["successful_calls"] += 1
            
            if self._state == CircuitState.HALF_OPEN:
                self._success_count += 1
                if self._success_count >= self.success_threshold:
                    self._transition_to(CircuitState.CLOSED)
    
    def _on_failure(self) -> None:
        """失败回调"""
        with self._lock:
            self._stats["failed_calls"] += 1
            self._last_failure_time = time.time()
            
            if self._state == CircuitState.CLOSED:
                self._failure_count += 1
                if self._failure_count >= self.failure_threshold:
                    self._transition_to(CircuitState.OPEN)
            
            elif self._state == CircuitState.HALF_OPEN:
                self._transition_to(CircuitState.OPEN)
    
    async def execute(self, func: Callable, *args, **kwargs) -> Any:
        """执行受保护的函数
        
        Args:
            func: 要执行的异步函数
            *args, **kwargs: 函数参数
            
        Returns:
            函数执行结果
            
        Raises:
            CircuitBreakerError: 断路器打开时抛出
        """
        with self._lock:
            self._stats["total_calls"] += 1
        
        if not self._can_execute():
            with self._lock:
                self._stats["rejected_calls"] += 1
            raise CircuitBreakerError(
                f"断路器 [{self.name}] 处于打开状态，拒绝请求"
            )
        
        try:
            result = await func(*args, **kwargs)
            self._on_success()
            return result
        except Exception as e:
            self._on_failure()
            raise
    
    def execute_sync(self, func: Callable, *args, **kwargs) -> Any:
        """执行受保护的同步函数"""
        with self._lock:
            self._stats["total_calls"] += 1
        
        if not self._can_execute():
            with self._lock:
                self._stats["rejected_calls"] += 1
            raise CircuitBreakerError(
                f"断路器 [{self.name}] 处于打开状态，拒绝请求"
            )
        
        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        except Exception as e:
            self._on_failure()
            raise
    
    def force_open(self) -> None:
        """强制打开断路器"""
        with self._lock:
            self._transition_to(CircuitState.OPEN)
            self._last_failure_time = time.time()
    
    def force_close(self) -> None:
        """强制关闭断路器"""
        with self._lock:
            self._transition_to(CircuitState.CLOSED)
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        with self._lock:
            return {
                "name": self.name,
                "state": self._state.value,
                "failure_count": self._failure_count,
                "success_count": self._success_count,
                "last_failure_time": self._last_failure_time,
                "stats": self._stats.copy(),
                "config": {
                    "failure_threshold": self.failure_threshold,
                    "success_threshold": self.success_threshold,
                    "recovery_timeout": self.recovery_timeout
                }
            }
    
    def reset(self) -> None:
        """重置断路器"""
        with self._lock:
            self._state = CircuitState.CLOSED
            self._failure_count = 0
            self._success_count = 0
            self._last_failure_time = None
            self._half_open_calls = 0


class CircuitBreakerRegistry:
    """断路器注册表
    
    管理多个断路器实例
    """
    
    def __init__(self):
        self._breakers: Dict[str, CircuitBreaker] = {}
        self._lock = threading.RLock()
    
    def get_or_create(
        self,
        name: str,
        failure_threshold: int = 5,
        success_threshold: int = 3,
        recovery_timeout: float = 60.0
    ) -> CircuitBreaker:
        """获取或创建断路器"""
        with self._lock:
            if name not in self._breakers:
                self._breakers[name] = CircuitBreaker(
                    name=name,
                    failure_threshold=failure_threshold,
                    success_threshold=success_threshold,
                    recovery_timeout=recovery_timeout
                )
            return self._breakers[name]
    
    def get(self, name: str) -> Optional[CircuitBreaker]:
        """获取断路器"""
        return self._breakers.get(name)
    
    def get_all_stats(self) -> Dict[str, Dict[str, Any]]:
        """获取所有断路器统计"""
        return {
            name: breaker.get_stats()
            for name, breaker in self._breakers.items()
        }
    
    def reset_all(self) -> None:
        """重置所有断路器"""
        for breaker in self._breakers.values():
            breaker.reset()


# 全局断路器注册表
circuit_breaker_registry = CircuitBreakerRegistry()


# 预定义的断路器
def get_ai_circuit_breaker() -> CircuitBreaker:
    """获取AI服务断路器"""
    return circuit_breaker_registry.get_or_create(
        "ai_service",
        failure_threshold=3,
        success_threshold=2,
        recovery_timeout=30.0
    )


def get_database_circuit_breaker() -> CircuitBreaker:
    """获取数据库断路器"""
    return circuit_breaker_registry.get_or_create(
        "database",
        failure_threshold=5,
        success_threshold=3,
        recovery_timeout=60.0
    )


def get_ollama_circuit_breaker() -> CircuitBreaker:
    """获取Ollama断路器"""
    return circuit_breaker_registry.get_or_create(
        "ollama",
        failure_threshold=3,
        success_threshold=2,
        recovery_timeout=30.0
    )
