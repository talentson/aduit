"""
缓存装饰器
为服务方法提供统一的缓存功能
"""

import hashlib
import json
import functools
from typing import Any, Callable, Optional
from datetime import datetime

from app.core.logger import logger


def cached(
    ttl: int = 3600,
    key_prefix: str = "",
    skip_none: bool = True,
):
    def decorator(func: Callable):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            from app.core.cache import get_cache_manager

            cache_mgr = get_cache_manager()

            cache_key = _generate_cache_key(key_prefix, func.__name__, *args, **kwargs)

            cached_value = cache_mgr.get(cache_key)
            if cached_value is not None:
                return cached_value
            if cached_value is None and skip_none:
                pass

            result = func(*args, **kwargs)

            if result is not None or not skip_none:
                cache_mgr.set(cache_key, result, ttl)

            return result

        return wrapper

    return decorator


def async_cached(
    ttl: int = 3600,
    key_prefix: str = "",
    skip_none: bool = True,
):
    def decorator(func: Callable):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            from app.core.cache import get_cache_manager

            cache_mgr = get_cache_manager()

            cache_key = _generate_cache_key(key_prefix, func.__name__, *args, **kwargs)

            cached_value = cache_mgr.get(cache_key)
            if cached_value is not None:
                return cached_value

            result = await func(*args, **kwargs)

            if result is not None or not skip_none:
                cache_mgr.set(cache_key, result, ttl)

            return result

        return wrapper

    return decorator


def invalidate_cache(key_pattern: str):
    def decorator(func: Callable):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            result = func(*args, **kwargs)

            try:
                from app.core.cache import get_cache_manager

                cache_mgr = get_cache_manager()
                cache_mgr.clear()
                logger.info(f"缓存已清除: {key_pattern}")
            except Exception as e:
                logger.warning(f"缓存清除失败: {e}")

            return result

        return wrapper

    return decorator


def _generate_cache_key(prefix: str, func_name: str, *args, **kwargs) -> str:
    key_parts = [prefix, func_name]

    for arg in args:
        if hasattr(arg, "__dict__"):
            key_parts.append(str(id(arg)))
        else:
            key_parts.append(str(arg))

    for k in sorted(kwargs.keys()):
        key_parts.append(f"{k}={kwargs[k]}")

    key_string = "|".join(key_parts)
    return hashlib.md5(key_string.encode()).hexdigest()


def cache_result(ttl: int = 3600):
    def decorator(func: Callable):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            from app.core.cache import get_cache_manager

            cache_mgr = get_cache_manager()
            cache_key = _generate_cache_key("", func.__name__, *args, **kwargs)

            result = func(*args, **kwargs)
            cache_mgr.set(cache_key, result, ttl)

            return result

        return wrapper

    return decorator
