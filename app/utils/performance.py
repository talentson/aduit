import functools
import threading
import time
import json
import os
from functools import lru_cache
from typing import Any, Callable, Dict, Optional, Union

import redis


class EnhancedCacheManager:
    """增强缓存管理器，支持Redis和本地缓存的双层缓存"""

    def __init__(self, default_ttl: int = 300):
        """初始化缓存管理器

        Args:
            default_ttl: 默认缓存过期时间（秒）
        """
        self.local_cache = {}
        self.ttl = default_ttl
        self.lock = threading.RLock()
        self.redis_client = None
        
        # 尝试初始化Redis连接
        import io
        import sys
        old_stdout = sys.stdout
        old_stderr = sys.stderr
        redis_connected = False
        try:
            sys.stdout = io.StringIO()
            sys.stderr = io.StringIO()
            redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
            self.redis_client = redis.from_url(redis_url, decode_responses=True)
            self.redis_client.ping()
            redis_connected = True
        except Exception as e:
            self.redis_client = None
        finally:
            sys.stdout = old_stdout
            sys.stderr = old_stderr
        
        if redis_connected:
            logger.info("Redis连接成功")
        else:
            logger.info("Redis连接失败，将使用本地缓存")

    def _generate_key(self, key: str) -> str:
        """生成缓存键"""
        return f"audit_system:{key}"

    def get(self, key: str) -> Optional[Any]:
        """获取缓存值，优先从本地缓存获取，再从Redis获取"""
        cache_key = self._generate_key(key)
        
        # 先尝试从本地缓存获取
        with self.lock:
            if cache_key in self.local_cache:
                value, timestamp = self.local_cache[cache_key]
                # 检查缓存是否过期
                if time.time() - timestamp < self.ttl:
                    return value
                # 过期缓存清理
                del self.local_cache[cache_key]
        
        # 再尝试从Redis获取
        if self.redis_client:
            try:
                cached_value = self.redis_client.get(cache_key)
                if cached_value:
                    # 反序列化
                    value = json.loads(cached_value)
                    # 更新到本地缓存
                    with self.lock:
                        self.local_cache[cache_key] = (value, time.time())
                    return value
            except Exception as e:
                logger.info(f"Redis获取缓存失败: {e}")
        
        return None

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        """设置缓存值，同时更新本地缓存和Redis"""
        cache_key = self._generate_key(key)
        ttl = ttl or self.ttl
        
        # 更新本地缓存
        with self.lock:
            self.local_cache[cache_key] = (value, time.time())
        
        # 更新Redis
        if self.redis_client:
            try:
                # 序列化
                serialized_value = json.dumps(value, ensure_ascii=False)
                self.redis_client.setex(cache_key, ttl, serialized_value)
            except Exception as e:
                logger.info(f"Redis设置缓存失败: {e}")

    def delete(self, key: str) -> None:
        """删除缓存，同时删除本地缓存和Redis中的缓存"""
        cache_key = self._generate_key(key)
        
        # 删除本地缓存
        with self.lock:
            if cache_key in self.local_cache:
                del self.local_cache[cache_key]
        
        # 删除Redis缓存
        if self.redis_client:
            try:
                self.redis_client.delete(cache_key)
            except Exception as e:
                logger.info(f"Redis删除缓存失败: {e}")

    def clear(self) -> None:
        """清空缓存，同时清空本地缓存和Redis中的缓存"""
        # 清空本地缓存
        with self.lock:
            self.local_cache.clear()
        
        # 清空Redis缓存（只清空当前系统的缓存）
        if self.redis_client:
            try:
                keys = self.redis_client.keys("audit_system:*")
                if keys:
                    self.redis_client.delete(*keys)
            except Exception as e:
                logger.info(f"Redis清空缓存失败: {e}")

    def size(self) -> Dict[str, int]:
        """获取缓存大小"""
        local_size = len(self.local_cache)
        redis_size = 0
        
        if self.redis_client:
            try:
                redis_size = len(self.redis_client.keys("audit_system:*"))
            except Exception as e:
                logger.info(f"Redis获取缓存大小失败: {e}")
        
        return {
            "local": local_size,
            "redis": redis_size,
            "total": local_size + redis_size
        }


# 创建全局缓存管理器实例
cache_manager = EnhancedCacheManager()


def cached(ttl: int = 300, key_prefix: Optional[str] = None):
    """缓存装饰器"""

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            # 生成缓存键
            base_key = key_prefix or func.__name__
            # 生成更稳定的缓存键
            args_repr = [str(arg) for arg in args]
            kwargs_repr = [f"{k}={v}" for k, v in sorted(kwargs.items())]
            cache_key = f"{base_key}:{':'.join(args_repr)}:{':'.join(kwargs_repr)}"

            # 尝试从缓存获取
            cached_value = cache_manager.get(cache_key)
            if cached_value is not None:
                return cached_value

            # 执行函数
            result = func(*args, **kwargs)

            # 缓存结果
            cache_manager.set(cache_key, result, ttl)

            return result

        return wrapper

    return decorator


def measure_performance(func: Callable) -> Callable:
    """性能测量装饰器"""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start_time = time.time()
        result = func(*args, **kwargs)
        end_time = time.time()
        execution_time = end_time - start_time
        logger.info(f"{func.__name__} 执行时间: {execution_time:.4f} 秒")
        return result

    return wrapper


def optimize_concurrency(func: Callable) -> Callable:
    """并发优化装饰器"""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        # 这里可以添加并发优化逻辑
        # 例如使用线程池、异步处理等
        return func(*args, **kwargs)

    return wrapper


def batch_process(items, batch_size: int = 100, process_func: Callable = None):
    """批量处理函数"""
    results = []
    for i in range(0, len(items), batch_size):
        batch = items[i : i + batch_size]
        if process_func:
            batch_results = process_func(batch)
            results.extend(batch_results)
    return results
