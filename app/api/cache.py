"""
缓存模块
负责优化注册过程性能，实现注册缓存，减少内存使用
"""

import time
from typing import Dict, Optional, Any, List
from functools import lru_cache


class RegistrationCache:
    """注册缓存类"""
    
    def __init__(self):
        self._cache: Dict[str, Dict[str, Any]] = {}
        self._ttl: int = 3600  # 默认缓存时间1小时
    
    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        """设置缓存
        
        Args:
            key: 缓存键
            value: 缓存值
            ttl: 缓存时间（秒），默认使用全局ttl
        """
        ttl = ttl or self._ttl
        self._cache[key] = {
            "value": value,
            "expires_at": time.time() + ttl
        }
    
    def get(self, key: str) -> Optional[Any]:
        """获取缓存
        
        Args:
            key: 缓存键
            
        Returns:
            缓存值或None
        """
        if key not in self._cache:
            return None
        
        item = self._cache[key]
        if time.time() > item["expires_at"]:
            # 缓存过期，删除
            del self._cache[key]
            return None
        
        return item["value"]
    
    def delete(self, key: str) -> bool:
        """删除缓存
        
        Args:
            key: 缓存键
            
        Returns:
            是否删除成功
        """
        if key in self._cache:
            del self._cache[key]
            return True
        return False
    
    def clear(self) -> None:
        """清空缓存"""
        self._cache.clear()
    
    def get_keys(self) -> List[str]:
        """获取所有缓存键
        
        Returns:
            缓存键列表
        """
        # 清理过期缓存
        self._clean_expired()
        return list(self._cache.keys())
    
    def _clean_expired(self) -> None:
        """清理过期缓存"""
        expired_keys = []
        current_time = time.time()
        
        for key, item in self._cache.items():
            if current_time > item["expires_at"]:
                expired_keys.append(key)
        
        for key in expired_keys:
            del self._cache[key]


# 创建全局注册缓存实例
registration_cache = RegistrationCache()


@lru_cache(maxsize=128)
def cached_route_generator(route_key: str) -> Any:
    """路由生成缓存装饰器
    
    Args:
        route_key: 路由键
        
    Returns:
        缓存的路由生成结果
    """
    # 这里可以缓存路由生成的结果
    pass


def cache_route_generation(func):
    """路由生成缓存装饰器
    
    Args:
        func: 路由生成函数
        
    Returns:
        缓存的函数
    """
    @lru_cache(maxsize=64)
    def wrapper(*args, **kwargs):
        return func(*args, **kwargs)
    return wrapper


def get_cached_routes() -> Dict[str, Any]:
    """获取缓存的路由
    
    Returns:
        缓存的路由字典
    """
    return registration_cache.get("routes") or {}


def set_cached_routes(routes: Dict[str, Any], ttl: int = 3600) -> None:
    """设置缓存的路由
    
    Args:
        routes: 路由字典
        ttl: 缓存时间（秒）
    """
    registration_cache.set("routes", routes, ttl)


def clear_cached_routes() -> None:
    """清空缓存的路由"""
    registration_cache.delete("routes")