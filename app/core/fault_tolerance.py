"""
增强的容错机制和异常处理模块

为审计系统的关键组件提供完善的异常捕获、降级处理和恢复机制，
确保系统在部分组件失效时仍能正常运行。
"""

from app.core.logger import logger
import threading
import time
import traceback
from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum
from functools import wraps
from typing import Any, Callable, Optional, TypeVar, Union

# 配置日志
# logger migrated to app.core.logger
T = TypeVar("T")


class FailureMode(Enum):
    """故障模式"""

    RETRY = "retry"  # 重试
    FALLBACK = "fallback"  # 降级
    SKIP = "skip"  # 跳过
    RAISE = "raise"  # 抛出异常


class ComponentStatus(Enum):
    """组件状态"""

    HEALTHY = "healthy"  # 健康
    DEGRADED = "degraded"  # 降级
    FAILED = "failed"  # 失败
    UNKNOWN = "unknown"  # 未知


@dataclass
class RetryConfig:
    """重试配置"""

    max_attempts: int = 3
    base_delay: float = 1.0  # 基础延迟（秒）
    max_delay: float = 30.0  # 最大延迟（秒）
    exponential_base: float = 2.0  # 指数退避基数
    jitter: bool = True  # 是否添加随机抖动
    exceptions: tuple = (Exception,)  # 需要重试的异常类型


@dataclass
class CircuitBreakerConfig:
    """熔断器配置"""

    failure_threshold: int = 5  # 失败阈值
    recovery_timeout: float = 60.0  # 恢复超时时间（秒）
    expected_exception: type = Exception  # 期望的异常类型


class CircuitBreaker:
    """熔断器模式实现"""

    def __init__(self, config: CircuitBreakerConfig):
        self.config = config
        self.failure_count = 0
        self.last_failure_time = 0
        self.state = "CLOSED"  # CLOSED, OPEN, HALF_OPEN
        self.lock = threading.Lock()

    def call(self, func: Callable[..., T], *args, **kwargs) -> T:
        """调用受保护的函数"""
        with self.lock:
            if self.state == "OPEN":
                if time.time() - self.last_failure_time >= self.config.recovery_timeout:
                    self.state = "HALF_OPEN"
                    logger.info("熔断器进入半开状态")
                else:
                    raise Exception("熔断器打开，拒绝请求")

        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        except self.config.expected_exception as e:
            self._on_failure()
            raise e

    def _on_success(self):
        """成功回调"""
        with self.lock:
            if self.state == "HALF_OPEN":
                self.state = "CLOSED"
                self.failure_count = 0
                logger.info("熔断器恢复正常")

    def _on_failure(self):
        """失败回调"""
        with self.lock:
            self.failure_count += 1
            self.last_failure_time = time.time()

            if self.failure_count >= self.config.failure_threshold:
                self.state = "OPEN"
                logger.warning(f"熔断器打开，失败次数: {self.failure_count}")


class FaultToleranceManager:
    """故障容忍管理器"""

    def __init__(self):
        self.components_status = {}
        self.circuit_breakers = {}
        self.retry_configs = {}
        self.fallback_functions = {}

    def register_component(
        self,
        component_name: str,
        circuit_breaker_config: Optional[CircuitBreakerConfig] = None,
        retry_config: Optional[RetryConfig] = None,
    ):
        """注册组件"""
        self.components_status[component_name] = ComponentStatus.UNKNOWN

        if circuit_breaker_config:
            self.circuit_breakers[component_name] = CircuitBreaker(circuit_breaker_config)

        if retry_config:
            self.retry_configs[component_name] = retry_config

    def register_fallback(self, component_name: str, fallback_func: Callable):
        """注册降级函数"""
        self.fallback_functions[component_name] = fallback_func

    def get_component_status(self, component_name: str) -> ComponentStatus:
        """获取组件状态"""
        return self.components_status.get(component_name, ComponentStatus.UNKNOWN)

    def set_component_status(self, component_name: str, status: ComponentStatus):
        """设置组件状态"""
        self.components_status[component_name] = status


# 全局故障容忍管理器
fault_manager = FaultToleranceManager()


def retry_on_failure(config: Optional[RetryConfig] = None, component: Optional[str] = None):
    """重试装饰器（同步版本）"""

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            retry_config = config or fault_manager.retry_configs.get(component, RetryConfig())

            last_exception = None
            for attempt in range(retry_config.max_attempts):
                try:
                    result = func(*args, **kwargs)
                    if component:
                        fault_manager.set_component_status(component, ComponentStatus.HEALTHY)
                    return result
                except retry_config.exceptions as e:
                    last_exception = e
                    logger.warning(f"函数 {func.__name__} 第 {attempt + 1} 次调用失败: {e}")

                    if attempt < retry_config.max_attempts - 1:
                        delay = _calculate_delay(attempt, retry_config)
                        logger.info(f"等待 {delay:.2f} 秒后重试...")
                        time.sleep(delay)
                    else:
                        if component:
                            fault_manager.set_component_status(component, ComponentStatus.FAILED)
                        logger.error(
                            f"函数 {func.__name__} 重试 {retry_config.max_attempts} 次后仍然失败"
                        )
                        raise last_exception

            raise last_exception  # 这行代码理论上不会执行到

        return wrapper

    return decorator


def async_retry_on_failure(config: Optional[RetryConfig] = None, component: Optional[str] = None):
    """重试装饰器（异步版本）
    
    修复: 添加异步函数的重试支持，使用asyncio.sleep而非time.sleep
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> T:
            import asyncio
            
            retry_config = config or fault_manager.retry_configs.get(component, RetryConfig())

            last_exception = None
            for attempt in range(retry_config.max_attempts):
                try:
                    result = await func(*args, **kwargs)
                    if component:
                        fault_manager.set_component_status(component, ComponentStatus.HEALTHY)
                    return result
                except retry_config.exceptions as e:
                    last_exception = e
                    logger.warning(f"异步函数 {func.__name__} 第 {attempt + 1} 次调用失败: {e}")

                    if attempt < retry_config.max_attempts - 1:
                        delay = _calculate_delay(attempt, retry_config)
                        logger.info(f"等待 {delay:.2f} 秒后重试...")
                        await asyncio.sleep(delay)
                    else:
                        if component:
                            fault_manager.set_component_status(component, ComponentStatus.FAILED)
                        logger.error(
                            f"异步函数 {func.__name__} 重试 {retry_config.max_attempts} 次后仍然失败"
                        )
                        raise last_exception

            raise last_exception

        return wrapper

    return decorator


def _calculate_delay(attempt: int, config: RetryConfig) -> float:
    """计算重试延迟"""
    delay = config.base_delay * (config.exponential_base**attempt)
    delay = min(delay, config.max_delay)

    if config.jitter:
        import random

        delay *= 0.5 + random.random() * 0.5  # 添加 ±25% 的抖动

    return delay


def circuit_breaker(component: str, config: Optional[CircuitBreakerConfig] = None):
    """熔断器装饰器"""

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            cb_config = config or CircuitBreakerConfig()
            circuit_breaker = fault_manager.circuit_breakers.get(
                component, CircuitBreaker(cb_config)
            )

            try:
                result = circuit_breaker.call(func, *args, **kwargs)
                return result
            except Exception as e:
                logger.error(f"组件 {component} 调用失败: {e}")
                # 尝试降级处理
                if component in fault_manager.fallback_functions:
                    logger.info(f"使用降级函数处理 {component}")
                    try:
                        fallback_result = fault_manager.fallback_functions[component](
                            *args, **kwargs
                        )
                        fault_manager.set_component_status(component, ComponentStatus.DEGRADED)
                        return fallback_result
                    except Exception as fallback_error:
                        logger.error(f"降级函数也失败: {fallback_error}")
                        raise e
                else:
                    raise e

        return wrapper

    return decorator


def timeout(seconds: float, fallback_value: Any = None):
    """超时装饰器"""

    def decorator(func: Callable[..., T]) -> Callable[..., Union[T, Any]]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Union[T, Any]:
            result = [None]
            exception = [None]

            def target():
                try:
                    result[0] = func(*args, **kwargs)
                except Exception as e:
                    exception[0] = e

            thread = threading.Thread(target=target)
            thread.daemon = True
            thread.start()
            thread.join(seconds)

            if thread.is_alive():
                logger.warning(f"函数 {func.__name__} 超时 ({seconds}秒)")
                if fallback_value is not None:
                    return fallback_value
                else:
                    raise TimeoutError(f"函数调用超时: {func.__name__}")

            if exception[0]:
                raise exception[0]

            return result[0]

        return wrapper

    return decorator


@contextmanager
def error_handling(
    operation_name: str, failure_mode: FailureMode = FailureMode.RAISE, fallback_result: Any = None
):
    """错误处理上下文管理器"""
    try:
        logger.info(f"开始执行操作: {operation_name}")
        start_time = time.time()
        yield
        duration = time.time() - start_time
        logger.info(f"操作 {operation_name} 成功完成，耗时 {duration:.2f}秒")
    except Exception as e:
        logger.error(f"操作 {operation_name} 失败: {e}")
        logger.debug(f"详细错误信息: {traceback.format_exc()}")

        if failure_mode == FailureMode.RAISE:
            raise
        elif failure_mode == FailureMode.SKIP:
            logger.info(f"跳过操作 {operation_name}")
        elif failure_mode == FailureMode.FALLBACK and fallback_result is not None:
            logger.info(f"使用降级结果处理 {operation_name}")
            return fallback_result
        else:
            raise


# 特定组件的容错处理


class DocumentParserFaultHandler:
    """文档解析器容错处理"""

    @staticmethod
    @retry_on_failure(RetryConfig(max_attempts=3, base_delay=1.0), component="document_parser")
    @timeout(seconds=30, fallback_value={"error": "解析超时"})
    def safe_parse_document(parser, file_path: str, doc_type: str) -> dict:
        """安全的文档解析"""
        return parser.parse_document(file_path, doc_type)

    @staticmethod
    def fallback_parse_document(file_path: str, doc_type: str) -> dict:
        """文档解析降级处理"""
        logger.warning(f"文档解析失败，使用降级处理: {file_path}")
        return {
            "file_path": file_path,
            "doc_type": doc_type,
            "content": f"[解析失败] 无法处理此 {doc_type} 文件",
            "features": {"word_count": 0, "keywords": [], "audit_patterns": []},
            "error": "文档解析组件不可用",
        }


class AIFaultHandler:
    """AI服务容错处理"""

    @staticmethod
    @circuit_breaker(
        component="ai_service",
        config=CircuitBreakerConfig(failure_threshold=3, recovery_timeout=120),
    )
    @timeout(seconds=60, fallback_value={"error": "AI服务超时"})
    def safe_ai_call(ai_service, method: str, *args, **kwargs) -> dict:
        """安全的AI服务调用"""
        if hasattr(ai_service, method):
            func = getattr(ai_service, method)
            return func(*args, **kwargs)
        else:
            raise AttributeError(f"AI服务没有方法: {method}")

    @staticmethod
    def fallback_ai_response(method: str, *args, **kwargs) -> dict:
        """AI服务降级响应"""
        logger.warning(f"AI服务调用失败，使用模拟响应: {method}")

        fallback_responses = {
            "analyze": {
                "issues": [],
                "summary": {"critical_count": 0, "important_count": 0, "general_count": 0},
                "error": "AI分析服务暂时不可用",
            },
            "embed": {"embedding": [0.1] * 768, "error": "向量服务暂时不可用"},  # 模拟向量
            "generate": {
                "content": "[AI生成服务不可用] 请稍后重试",
                "error": "文本生成服务暂时不可用",
            },
        }

        return fallback_responses.get(method, {"error": "未知AI服务方法"})


class DatabaseFaultHandler:
    """数据库容错处理"""

    @staticmethod
    @retry_on_failure(
        RetryConfig(max_attempts=5, base_delay=0.5, exceptions=(ConnectionError, TimeoutError))
    )
    def safe_db_operation(db_func: Callable[..., T], *args, **kwargs) -> T:
        """安全的数据库操作"""
        return db_func(*args, **kwargs)

    @staticmethod
    def fallback_db_result(operation: str) -> list:
        """数据库操作降级结果"""
        logger.warning(f"数据库操作失败，返回空结果: {operation}")
        return []


# 系统健康检查


class HealthChecker:
    """系统健康检查器"""

    def __init__(self):
        self.check_functions = {}

    def register_check(self, name: str, check_func: Callable[[], bool]):
        """注册健康检查函数"""
        self.check_functions[name] = check_func

    def health_check(self) -> dict:
        """执行健康检查"""
        results = {}
        overall_healthy = True

        for name, check_func in self.check_functions.items():
            try:
                is_healthy = check_func()
                results[name] = {
                    "status": "healthy" if is_healthy else "unhealthy",
                    "healthy": is_healthy,
                }
                if not is_healthy:
                    overall_healthy = False
            except Exception as e:
                results[name] = {"status": "error", "healthy": False, "error": str(e)}
                overall_healthy = False

        results["overall_status"] = "healthy" if overall_healthy else "degraded"
        return results


# 初始化健康检查
health_checker = HealthChecker()


# 注册组件和配置
def setup_fault_tolerance():
    """设置故障容忍机制"""
    # 注册文档解析器
    fault_manager.register_component(
        "document_parser",
        CircuitBreakerConfig(failure_threshold=3, recovery_timeout=60),
        RetryConfig(max_attempts=3, base_delay=1.0),
    )
    fault_manager.register_fallback(
        "document_parser", DocumentParserFaultHandler.fallback_parse_document
    )

    # 注册AI服务
    fault_manager.register_component(
        "ai_service",
        CircuitBreakerConfig(failure_threshold=5, recovery_timeout=120),
        RetryConfig(max_attempts=2, base_delay=2.0),
    )
    fault_manager.register_fallback("ai_service", AIFaultHandler.fallback_ai_response)

    # 注册健康检查
    health_checker.register_check(
        "document_parser",
        lambda: fault_manager.get_component_status("document_parser") != ComponentStatus.FAILED,
    )
    health_checker.register_check(
        "ai_service",
        lambda: fault_manager.get_component_status("ai_service") != ComponentStatus.FAILED,
    )


# 在模块导入时初始化
setup_fault_tolerance()
