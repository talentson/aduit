"""
性能监控模块
提供性能指标采集、统计和分析功能
"""

import functools
import json
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from app.core.logger import logger


@dataclass
class PerformanceMetric:
    """性能指标"""

    name: str
    start_time: float
    end_time: Optional[float] = None
    duration: Optional[float] = None
    success: bool = True
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def complete(self, success: bool = True, error: str = None):
        """完成指标记录"""
        self.end_time = time.time()
        self.duration = self.end_time - self.start_time
        self.success = success
        self.error = error


class PerformanceCollector:
    """性能指标收集器"""

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return

        self._initialized = True
        self.metrics: Dict[str, List[PerformanceMetric]] = defaultdict(list)
        self.counters: Dict[str, int] = defaultdict(int)
        self.cache_stats: Dict[str, Dict[str, int]] = defaultdict(lambda: {"hits": 0, "misses": 0})
        self._lock = threading.RLock()

        # 配置
        self.max_metrics_per_operation = 1000  # 每个操作最多保留的指标数
        self.slow_threshold = 1.0  # 慢操作阈值（秒）

    def start_metric(self, operation: str, metadata: Dict[str, Any] = None) -> PerformanceMetric:
        """
        开始记录性能指标

        Args:
            operation: 操作名称
            metadata: 元数据

        Returns:
            性能指标对象
        """
        metric = PerformanceMetric(name=operation, start_time=time.time(), metadata=metadata or {})
        return metric

    def end_metric(self, metric: PerformanceMetric, success: bool = True, error: str = None):
        """
        结束记录性能指标

        Args:
            metric: 性能指标对象
            success: 是否成功
            error: 错误信息
        """
        metric.complete(success, error)

        with self._lock:
            # 添加到指标列表
            self.metrics[metric.name].append(metric)

            # 限制保留的指标数量
            if len(self.metrics[metric.name]) > self.max_metrics_per_operation:
                self.metrics[metric.name] = self.metrics[metric.name][
                    -self.max_metrics_per_operation :
                ]

            # 记录慢操作
            if metric.duration > self.slow_threshold:
                logger.warning(
                    f"慢操作检测: {metric.name} 耗时 {metric.duration:.3f}s",
                    extra={"operation": metric.name, "duration": metric.duration},
                )

    def increment_counter(self, counter_name: str, value: int = 1):
        """
        增加计数器

        Args:
            counter_name: 计数器名称
            value: 增加的值
        """
        with self._lock:
            self.counters[counter_name] += value

    def record_cache_hit(self, cache_name: str):
        """
        记录缓存命中

        Args:
            cache_name: 缓存名称
        """
        with self._lock:
            self.cache_stats[cache_name]["hits"] += 1

    def record_cache_miss(self, cache_name: str):
        """
        记录缓存未命中

        Args:
            cache_name: 缓存名称
        """
        with self._lock:
            self.cache_stats[cache_name]["misses"] += 1

    def get_operation_stats(self, operation: str) -> Dict[str, Any]:
        """
        获取操作统计信息

        Args:
            operation: 操作名称

        Returns:
            统计信息
        """
        with self._lock:
            metrics = self.metrics.get(operation, [])

            if not metrics:
                return {
                    "operation": operation,
                    "count": 0,
                    "success_count": 0,
                    "error_count": 0,
                    "avg_duration": 0,
                    "min_duration": 0,
                    "max_duration": 0,
                    "p50_duration": 0,
                    "p95_duration": 0,
                    "p99_duration": 0,
                    "success_rate": 0,
                }

            durations = [m.duration for m in metrics if m.duration is not None]
            success_count = sum(1 for m in metrics if m.success)
            error_count = len(metrics) - success_count

            if not durations:
                return {
                    "operation": operation,
                    "count": len(metrics),
                    "success_count": success_count,
                    "error_count": error_count,
                    "avg_duration": 0,
                    "min_duration": 0,
                    "max_duration": 0,
                    "p50_duration": 0,
                    "p95_duration": 0,
                    "p99_duration": 0,
                    "success_rate": success_count / len(metrics) * 100 if metrics else 0,
                }

            sorted_durations = sorted(durations)
            count = len(durations)

            return {
                "operation": operation,
                "count": len(metrics),
                "success_count": success_count,
                "error_count": error_count,
                "avg_duration": sum(durations) / count,
                "min_duration": min(durations),
                "max_duration": max(durations),
                "p50_duration": sorted_durations[int(count * 0.5)] if count > 0 else 0,
                "p95_duration": sorted_durations[int(count * 0.95)] if count > 0 else 0,
                "p99_duration": sorted_durations[int(count * 0.99)] if count > 0 else 0,
                "success_rate": success_count / len(metrics) * 100 if metrics else 0,
            }

    def get_cache_stats(self, cache_name: str) -> Dict[str, Any]:
        """
        获取缓存统计信息

        Args:
            cache_name: 缓存名称

        Returns:
            统计信息
        """
        with self._lock:
            stats = self.cache_stats.get(cache_name, {"hits": 0, "misses": 0})
            total = stats["hits"] + stats["misses"]

            return {
                "cache_name": cache_name,
                "hits": stats["hits"],
                "misses": stats["misses"],
                "total": total,
                "hit_rate": stats["hits"] / total * 100 if total > 0 else 0,
            }

    def get_all_stats(self) -> Dict[str, Any]:
        """
        获取所有统计信息

        Returns:
            所有统计信息
        """
        with self._lock:
            operations_stats = {op: self.get_operation_stats(op) for op in self.metrics.keys()}

            cache_stats = {cache: self.get_cache_stats(cache) for cache in self.cache_stats.keys()}

            return {
                "operations": operations_stats,
                "caches": cache_stats,
                "counters": dict(self.counters),
                "timestamp": datetime.now().isoformat(),
            }

    def reset_stats(self):
        """重置所有统计信息"""
        with self._lock:
            self.metrics.clear()
            self.counters.clear()
            self.cache_stats.clear()

    def export_metrics(self, filepath: str):
        """
        导出指标到文件

        Args:
            filepath: 文件路径
        """
        stats = self.get_all_stats()

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(stats, f, indent=2, ensure_ascii=False)

        logger.info(f"性能指标已导出到: {filepath}")


# 全局性能收集器实例
performance_collector = PerformanceCollector()


def performance_monitor(operation: str = None, metadata: Dict[str, Any] = None):
    """
    性能监控装饰器

    Args:
        operation: 操作名称（默认使用函数名）
        metadata: 元数据

    Returns:
        装饰器函数
    """

    def decorator(func: Callable) -> Callable:
        op_name = operation or func.__name__

        @functools.wraps(func)
        def sync_wrapper(*args, **kwargs):
            metric = performance_collector.start_metric(op_name, metadata)
            try:
                result = func(*args, **kwargs)
                performance_collector.end_metric(metric, success=True)
                return result
            except Exception as e:
                performance_collector.end_metric(metric, success=False, error=str(e))
                raise

        @functools.wraps(func)
        async def async_wrapper(*args, **kwargs):
            metric = performance_collector.start_metric(op_name, metadata)
            try:
                result = await func(*args, **kwargs)
                performance_collector.end_metric(metric, success=True)
                return result
            except Exception as e:
                performance_collector.end_metric(metric, success=False, error=str(e))
                raise

        # 判断是同步还是异步函数
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper

    return decorator


# 需要导入asyncio
import asyncio


class CacheMonitor:
    """缓存监控装饰器"""

    def __init__(self, cache_name: str):
        """
        初始化缓存监控

        Args:
            cache_name: 缓存名称
        """
        self.cache_name = cache_name

    def record_hit(self):
        """记录缓存命中"""
        performance_collector.record_cache_hit(self.cache_name)

    def record_miss(self):
        """记录缓存未命中"""
        performance_collector.record_cache_miss(self.cache_name)


def monitor_cache(cache_name: str):
    """
    缓存监控装饰器

    Args:
        cache_name: 缓存名称

    Returns:
        装饰器函数
    """
    monitor = CacheMonitor(cache_name)

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            # 这里需要根据实际缓存逻辑判断命中/未命中
            # 简化实现：假设函数返回None表示未命中
            result = func(*args, **kwargs)

            if result is None or (isinstance(result, (list, dict)) and len(result) == 0):
                monitor.record_miss()
            else:
                monitor.record_hit()

            return result

        @functools.wraps(func)
        async def async_wrapper(*args, **kwargs):
            result = await func(*args, **kwargs)

            if result is None or (isinstance(result, (list, dict)) and len(result) == 0):
                monitor.record_miss()
            else:
                monitor.record_hit()

            return result

        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return wrapper

    return decorator


# API响应时间监控中间件
class PerformanceMiddleware:
    """性能监控中间件（用于FastAPI）"""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # 记录开始时间
        start_time = time.time()

        # 提取请求信息
        path = scope.get("path", "")
        method = scope.get("method", "")
        operation = f"{method} {path}"

        # 调用下一个中间件
        await self.app(scope, receive, send)

        # 记录结束时间
        end_time = time.time()
        duration = end_time - start_time

        # 记录指标
        metric = PerformanceMetric(
            name=operation,
            start_time=start_time,
            end_time=end_time,
            duration=duration,
            success=True,
        )

        performance_collector.metrics[operation].append(metric)

        # 记录慢请求
        if duration > performance_collector.slow_threshold:
            logger.warning(
                f"慢请求: {operation} 耗时 {duration:.3f}s",
                extra={"operation": operation, "duration": duration},
            )


# 便捷函数
def get_performance_stats() -> Dict[str, Any]:
    """获取性能统计信息"""
    return performance_collector.get_all_stats()


def reset_performance_stats():
    """重置性能统计信息"""
    performance_collector.reset_stats()


def export_performance_metrics(filepath: str):
    """导出性能指标"""
    performance_collector.export_metrics(filepath)
