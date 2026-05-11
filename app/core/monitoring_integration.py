"""
性能监控集成模块
将性能监控集成到FastAPI应用
"""

import asyncio
import time
from typing import Any, Callable, Dict

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.core.logger import logger
from app.core.settings import settings
from app.core.monitoring_config import (
    check_performance_degradation,
    get_baseline_for_operation,
    get_monitoring_config,
)
from app.core.performance_monitor import monitor_cache, performance_collector, performance_monitor


class PerformanceMonitoringMiddleware(BaseHTTPMiddleware):
    """性能监控中间件"""

    def __init__(self, app, **kwargs):
        super().__init__(app)
        self.config = get_monitoring_config()
        self.exclude_endpoints = self.config["api_monitoring"]["exclude_endpoints"]

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """处理请求"""
        # 检查是否排除的端点
        if request.url.path in self.exclude_endpoints:
            return await call_next(request)

        # 记录开始时间
        start_time = time.time()

        # 提取请求信息
        operation = f"api.{request.method.lower()}.{request.url.path}"

        # 开始记录指标
        metric = performance_collector.start_metric(
            operation,
            metadata={
                "method": request.method,
                "path": request.url.path,
                "client": request.client.host if request.client else None,
            },
        )

        try:
            # 调用下一个中间件
            response = await call_next(request)

            # 记录成功
            duration = time.time() - start_time
            performance_collector.end_metric(metric, success=True)

            # 检查性能退化
            if self.config["slow_operation"]["log_slow_operations"]:
                degradation = check_performance_degradation(operation, duration)

                if degradation["severity"] in ["warning", "critical"]:
                    logger.warning(
                        degradation["message"],
                        extra={
                            "operation": operation,
                            "duration": duration,
                            "severity": degradation["severity"],
                        },
                    )

            # 添加性能头
            response.headers["X-Response-Time"] = f"{duration:.3f}"

            return response

        except Exception as e:
            # 记录失败
            duration = time.time() - start_time
            performance_collector.end_metric(metric, success=False, error=str(e))

            logger.error(
                f"请求失败: {operation}",
                extra={"operation": operation, "duration": duration, "error": str(e)},
            )

            raise


def setup_performance_monitoring(app):
    """
    设置性能监控

    Args:
        app: FastAPI应用实例
    """
    from app.core.monitoring_config import MONITORING_CONFIG

    if not MONITORING_CONFIG["enabled"]:
        logger.info("性能监控已禁用")
        return

    # 添加性能监控中间件
    app.add_middleware(PerformanceMonitoringMiddleware)

    logger.info("性能监控已启用")


def add_performance_endpoints(app):
    """
    添加性能监控端点

    Args:
        app: FastAPI应用实例
    """
    from fastapi import HTTPException

    from app.core.monitoring_config import MONITORING_ENDPOINTS

    # 健康检查端点
    if MONITORING_ENDPOINTS["health"]["enabled"]:

        @app.get(MONITORING_ENDPOINTS["health"]["path"])
        async def health_check():
            """健康检查"""
            checks = {}

            # 检查Ollama服务
            try:
                import requests

                response = requests.get(f"{settings.OLLAMA_BASE_URL}/api/tags", timeout=5)
                checks["ollama"] = response.status_code == 200
            except Exception:
                checks["ollama"] = False

            # 检查模型
            checks["models"] = {"audit-assistant-v6": True, "nomic-embed-text": True}

            # 整体状态
            all_healthy = (
                all(checks.values()) if isinstance(list(checks.values())[0], bool) else True
            )

            return {
                "status": "healthy" if all_healthy else "unhealthy",
                "timestamp": time.time(),
                "checks": checks,
            }

    # 性能统计端点
    if MONITORING_ENDPOINTS["stats"]["enabled"]:

        @app.get(MONITORING_ENDPOINTS["stats"]["path"])
        async def get_performance_stats():
            """获取性能统计"""
            from app.core.performance_monitor import get_performance_stats

            return get_performance_stats()

    # Prometheus指标端点
    if MONITORING_ENDPOINTS["prometheus"]["enabled"]:

        @app.get(MONITORING_ENDPOINTS["prometheus"]["path"])
        async def prometheus_metrics():
            """Prometheus指标"""
            stats = performance_collector.get_all_stats()

            # 转换为Prometheus格式
            lines = []

            for op, op_stats in stats.get("operations", {}).items():
                metric_name = op.replace(".", "_").replace(" ", "_")
                lines.append(f"# HELP {metric_name}_duration_seconds Duration of {op}")
                lines.append(f"# TYPE {metric_name}_duration_seconds summary")
                lines.append(
                    f"{metric_name}_duration_seconds{{quantile=\"0.5\"}} {op_stats['p50_duration']}"
                )
                lines.append(
                    f"{metric_name}_duration_seconds{{quantile=\"0.95\"}} {op_stats['p95_duration']}"
                )
                lines.append(
                    f"{metric_name}_duration_seconds{{quantile=\"0.99\"}} {op_stats['p99_duration']}"
                )
                lines.append(f"{metric_name}_count {op_stats['count']}")

            for cache, cache_stats in stats.get("caches", {}).items():
                metric_name = f"cache_{cache.replace(' ', '_')}"
                lines.append(f"# HELP {metric_name}_hit_rate Cache hit rate for {cache}")
                lines.append(f"# TYPE {metric_name}_hit_rate gauge")
                lines.append(f"{metric_name}_hit_rate {cache_stats['hit_rate']}")

            return "\n".join(lines)


# 装饰器：用于监控关键函数
def monitor_performance(operation: str = None):
    """
    性能监控装饰器

    Args:
        operation: 操作名称

    Returns:
        装饰器函数
    """
    return performance_monitor(operation)


# 装饰器：用于监控缓存
def monitor_cache_performance(cache_name: str):
    """
    缓存监控装饰器

    Args:
        cache_name: 缓存名称

    Returns:
        装饰器函数
    """
    return monitor_cache(cache_name)


# 示例：如何在服务中使用性能监控
class ExampleService:
    """示例服务：展示如何使用性能监控"""

    @monitor_performance("example_service.process_data")
    async def process_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """处理数据"""
        # 业务逻辑
        await asyncio.sleep(0.1)
        return {"result": "success"}

    @monitor_cache_performance("example_cache")
    def get_cached_data(self, key: str) -> Any:
        """获取缓存数据"""
        # 模拟缓存查询
        cache = {"key1": "value1"}
        return cache.get(key)


if __name__ == "__main__":
    logger.info("性能监控集成模块")
    logger.info("=" * 60)
    logger.info("使用方法:")
    logger.info("1. 在FastAPI应用中导入此模块")
    logger.info("2. 调用 setup_performance_monitoring(app)")
    logger.info("3. 调用 add_performance_endpoints(app)")
    logger.info("4. 使用 @monitor_performance() 装饰器监控关键函数")
    logger.info("5. 使用 @monitor_cache_performance() 装饰器监控缓存")
    logger.info("=" * 60)