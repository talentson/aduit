"""
性能优化器
"""

import time
import functools
import asyncio
import psutil
from typing import Any, Callable, Dict, Optional
from app.core.cache import cache_manager
from app.core.logger import logger


def optimized_cached(ttl: int = 300, key_prefix: Optional[str] = None):
    """
    优化的缓存装饰器
    
    Args:
        ttl: 缓存过期时间（秒）
        key_prefix: 缓存键前缀
    
    Returns:
        装饰器函数
    """
    
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def async_wrapper(*args, **kwargs):
            # 生成缓存键
            base_key = key_prefix or func.__name__
            args_repr = [str(arg) for arg in args]
            kwargs_repr = [f"{k}={v}" for k, v in sorted(kwargs.items())]
            cache_key = f"{base_key}:{':'.join(args_repr)}:{':'.join(kwargs_repr)}"
            
            # 尝试从缓存获取
            cached_value = await cache_manager.get(cache_key)
            if cached_value is not None:
                return cached_value
            
            # 执行函数
            start_time = time.time()
            result = await func(*args, **kwargs)
            execution_time = time.time() - start_time
            
            logger.debug(f"函数 {func.__name__} 执行时间: {execution_time:.4f}s")
            
            # 缓存结果
            await cache_manager.set(cache_key, result, ttl)
            
            return result
        
        @functools.wraps(func)
        def sync_wrapper(*args, **kwargs):
            # 生成缓存键
            base_key = key_prefix or func.__name__
            args_repr = [str(arg) for arg in args]
            kwargs_repr = [f"{k}={v}" for k, v in sorted(kwargs.items())]
            cache_key = f"{base_key}:{':'.join(args_repr)}:{':'.join(kwargs_repr)}"
            
            # 执行函数（同步函数不使用缓存，避免阻塞）
            start_time = time.time()
            result = func(*args, **kwargs)
            execution_time = time.time() - start_time
            
            logger.debug(f"函数 {func.__name__} 执行时间: {execution_time:.4f}s")
            
            return result
        
        # 根据函数类型返回相应的包装器
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper
    
    return decorator


def performance_monitor(func: Callable) -> Callable:
    """
    性能监控装饰器
    
    Args:
        func: 被装饰的函数
    
    Returns:
        包装后的函数
    """
    
    @functools.wraps(func)
    async def async_wrapper(*args, **kwargs):
        start_time = time.time()
        start_memory = psutil.Process().memory_info().rss / 1024 / 1024
        
        try:
            result = await func(*args, **kwargs)
        finally:
            end_time = time.time()
            end_memory = psutil.Process().memory_info().rss / 1024 / 1024
            execution_time = end_time - start_time
            memory_used = end_memory - start_memory
            
            logger.info(f"函数 {func.__name__} 执行时间: {execution_time:.4f}s, 内存变化: {memory_used:.2f}MB")
        
        return result
    
    @functools.wraps(func)
    def sync_wrapper(*args, **kwargs):
        start_time = time.time()
        start_memory = psutil.Process().memory_info().rss / 1024 / 1024
        
        try:
            result = func(*args, **kwargs)
        finally:
            end_time = time.time()
            end_memory = psutil.Process().memory_info().rss / 1024 / 1024
            execution_time = end_time - start_time
            memory_used = end_memory - start_memory
            
            logger.info(f"函数 {func.__name__} 执行时间: {execution_time:.4f}s, 内存变化: {memory_used:.2f}MB")
        
        return result
    
    # 根据函数类型返回相应的包装器
    if asyncio.iscoroutinefunction(func):
        return async_wrapper
    else:
        return sync_wrapper


class DataProcessor:
    """
    数据处理器 - 采用分阶段处理机制
    """
    
    def __init__(self, batch_size: int = 100):
        self.batch_size = batch_size
    
    async def process_in_batches(self, data: list, processor_func: Callable) -> list:
        """
        分批处理数据
        
        Args:
            data: 待处理的数据列表
            processor_func: 处理函数
        
        Returns:
            处理结果列表
        """
        results = []
        total_items = len(data)
        
        for i in range(0, total_items, self.batch_size):
            batch = data[i:i + self.batch_size]
            batch_results = await processor_func(batch)
            results.extend(batch_results)
            
            logger.info(f"处理批次 {i//self.batch_size + 1}/{(total_items + self.batch_size - 1)//self.batch_size} 完成")
        
        return results
    
    def process_in_batches_sync(self, data: list, processor_func: Callable) -> list:
        """
        同步分批处理数据
        
        Args:
            data: 待处理的数据列表
            processor_func: 处理函数
        
        Returns:
            处理结果列表
        """
        results = []
        total_items = len(data)
        
        for i in range(0, total_items, self.batch_size):
            batch = data[i:i + self.batch_size]
            batch_results = processor_func(batch)
            results.extend(batch_results)
            
            logger.info(f"处理批次 {i//self.batch_size + 1}/{(total_items + self.batch_size - 1)//self.batch_size} 完成")
        
        return results



