"""
多级缓存服务模块
提供L1/L2/L3多级缓存架构，支持进程内缓存、分布式缓存和持久化缓存
"""

import hashlib
import json
import time
import pickle
from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, Dict, List, Optional, Callable
from dataclasses import dataclass, field
from pathlib import Path
import threading

from app.core.logger import logger


class CacheLevel(Enum):
    """缓存级别"""
    L1 = "l1"   # 进程内缓存
    L2 = "l2"   # 分布式缓存（Redis）
    L3 = "l3"   # 持久化缓存（磁盘）


@dataclass
class CacheConfig:
    """缓存配置"""
    # L1缓存配置
    l1_enabled: bool = True
    l1_max_size: int = 1000          # 最大条目数
    l1_ttl: int = 3600               # 默认TTL（秒）
    
    # L2缓存配置
    l2_enabled: bool = True
    l2_host: str = "localhost"
    l2_port: int = 6379
    l2_db: int = 0
    l2_password: str = ""
    l2_ttl: int = 86400             # 默认TTL（秒）
    l2_prefix: str = "audit:cache:"
    
    # L3缓存配置
    l3_enabled: bool = True
    l3_dir: str = ""
    l3_ttl: int = 604800            # 默认TTL（秒，7天）
    
    # 全局配置
    default_ttl: int = 3600
    enable_cache_warmup: bool = True


class CacheEntry:
    """缓存条目"""
    
    def __init__(self, key: str, value: Any, ttl: int, level: CacheLevel):
        self.key = key
        self.value = value
        self.ttl = ttl
        self.level = level
        self.created_at = time.time()
        self.access_count = 0
        self.last_access = self.created_at
    
    def is_expired(self) -> bool:
        """检查是否过期"""
        return time.time() - self.created_at > self.ttl
    
    def access(self):
        """访问记录"""
        self.access_count += 1
        self.last_access = time.time()
    
    def to_dict(self) -> Dict:
        """转换为字典"""
        return {
            "key": self.key,
            "value": self.value,
            "ttl": self.ttl,
            "level": self.level.value,
            "created_at": self.created_at,
            "access_count": self.access_count,
            "last_access": self.last_access
        }


class L1Cache:
    """L1进程内缓存（LRU）"""
    
    def __init__(self, config: CacheConfig):
        self.config = config
        self._cache: Dict[str, CacheEntry] = {}
        self._lock = threading.RLock()
        self._hits = 0
        self._misses = 0
    
    def get(self, key: str) -> Optional[Any]:
        """获取缓存"""
        with self._lock:
            entry = self._cache.get(key)
            if entry is None:
                self._misses += 1
                return None
            
            if entry.is_expired():
                del self._cache[key]
                self._misses += 1
                return None
            
            entry.access()
            self._hits += 1
            return entry.value
    
    def set(self, key: str, value: Any, ttl: int = None):
        """设置缓存"""
        if ttl is None:
            ttl = self.config.l1_ttl
        
        with self._lock:
            # 如果超过最大容量，删除最少使用的条目
            if len(self._cache) >= self.config.l1_max_size:
                self._evict_lru()
            
            self._cache[key] = CacheEntry(key, value, ttl, CacheLevel.L1)
    
    def delete(self, key: str):
        """删除缓存"""
        with self._lock:
            if key in self._cache:
                del self._cache[key]
    
    def clear(self):
        """清空缓存"""
        with self._lock:
            self._cache.clear()
            self._hits = 0
            self._misses = 0
    
    def _evict_lru(self):
        """淘汰最少使用的条目"""
        if not self._cache:
            return
        
        # 找出最少使用的条目
        lru_key = min(
            self._cache.keys(),
            key=lambda k: (self._cache[k].access_count, self._cache[k].last_access)
        )
        del self._cache[lru_key]
    
    def get_stats(self) -> Dict:
        """获取统计信息"""
        total = self._hits + self._misses
        hit_rate = self._hits / total if total > 0 else 0
        
        return {
            "level": CacheLevel.L1.value,
            "size": len(self._cache),
            "max_size": self.config.l1_max_size,
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": hit_rate
        }


class L2Cache:
    """L2分布式缓存（Redis）"""
    
    def __init__(self, config: CacheConfig):
        self.config = config
        self._client = None
        self._hits = 0
        self._misses = 0
    
    def _get_client(self):
        """获取Redis客户端"""
        if self._client is None:
            try:
                import redis
                self._client = redis.Redis(
                    host=self.config.l2_host,
                    port=self.config.l2_port,
                    db=self.config.l2_db,
                    password=self.config.l2_password if self.config.l2_password else None,
                    decode_responses=False,  # 使用字节存储
                    socket_connect_timeout=5,
                    socket_timeout=5
                )
                # 测试连接
                self._client.ping()
                logger.info("Redis L2缓存连接成功")
            except Exception as e:
                logger.warning(f"Redis L2缓存连接失败: {e}")
                self._client = None
        return self._client
    
    def get(self, key: str) -> Optional[Any]:
        """获取缓存"""
        client = self._get_client()
        if client is None:
            return None
        
        try:
            full_key = f"{self.config.l2_prefix}{key}"
            value = client.get(full_key)
            
            if value is None:
                self._misses += 1
                return None
            
            self._hits += 1
            return pickle.loads(value)
            
        except Exception as e:
            logger.warning(f"L2缓存读取失败: {e}")
            self._misses += 1
            return None
    
    def set(self, key: str, value: Any, ttl: int = None):
        """设置缓存"""
        if ttl is None:
            ttl = self.config.l2_ttl
        
        client = self._get_client()
        if client is None:
            return
        
        try:
            full_key = f"{self.config.l2_prefix}{key}"
            client.setex(full_key, ttl, pickle.dumps(value))
        except Exception as e:
            logger.warning(f"L2缓存写入失败: {e}")
    
    def delete(self, key: str):
        """删除缓存"""
        client = self._get_client()
        if client is None:
            return
        
        try:
            full_key = f"{self.config.l2_prefix}{key}"
            client.delete(full_key)
        except Exception as e:
            logger.warning(f"L2缓存删除失败: {e}")
    
    def clear(self):
        """清空缓存"""
        client = self._get_client()
        if client is None:
            return
        
        try:
            for key in client.scan_iter(f"{self.config.l2_prefix}*"):
                client.delete(key)
            self._hits = 0
            self._misses = 0
        except Exception as e:
            logger.warning(f"L2缓存清空失败: {e}")
    
    def get_stats(self) -> Dict:
        """获取统计信息"""
        total = self._hits + self._misses
        hit_rate = self._hits / total if total > 0 else 0
        
        return {
            "level": CacheLevel.L2.value,
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": hit_rate,
            "connected": self._client is not None
        }


class L3Cache:
    """L3持久化缓存（磁盘）"""
    
    def __init__(self, config: CacheConfig):
        self.config = config
        self._cache_dir = Path(config.l3_dir) if config.l3_dir else Path("./cache/l3")
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._hits = 0
        self._misses = 0
    
    def _get_file_path(self, key: str) -> Path:
        """获取缓存文件路径"""
        # 使用hash作为文件名，避免路径问题
        key_hash = hashlib.md5(key.encode()).hexdigest()
        return self._cache_dir / f"{key_hash}.cache"
    
    def get(self, key: str) -> Optional[Any]:
        """获取缓存"""
        with self._lock:
            file_path = self._get_file_path(key)
            
            if not file_path.exists():
                self._misses += 1
                return None
            
            try:
                # 检查是否过期
                mtime = file_path.stat().st_mtime
                if time.time() - mtime > self.config.l3_ttl:
                    file_path.unlink()
                    self._misses += 1
                    return None
                
                with open(file_path, "rb") as f:
                    value = pickle.load(f)
                
                self._hits += 1
                return value
                
            except Exception as e:
                logger.warning(f"L3缓存读取失败: {e}")
                self._misses += 1
                return None
    
    def set(self, key: str, value: Any, ttl: int = None):
        """设置缓存"""
        if ttl is None:
            ttl = self.config.l3_ttl
        
        with self._lock:
            file_path = self._get_file_path(key)
            
            try:
                with open(file_path, "wb") as f:
                    pickle.dump(value, f)
            except Exception as e:
                logger.warning(f"L3缓存写入失败: {e}")
    
    def delete(self, key: str):
        """删除缓存"""
        with self._lock:
            file_path = self._get_file_path(key)
            if file_path.exists():
                file_path.unlink()
    
    def clear(self):
        """清空缓存"""
        with self._lock:
            for file_path in self._cache_dir.glob("*.cache"):
                file_path.unlink()
            self._hits = 0
            self._misses = 0
    
    def cleanup_expired(self):
        """清理过期缓存"""
        with self._lock:
            now = time.time()
            for file_path in self._cache_dir.glob("*.cache"):
                try:
                    mtime = file_path.stat().st_mtime
                    if now - mtime > self.config.l3_ttl:
                        file_path.unlink()
                except Exception:
                    pass
    
    def get_stats(self) -> Dict:
        """获取统计信息"""
        total = self._hits + self._misses
        hit_rate = self._hits / total if total > 0 else 0
        
        file_count = len(list(self._cache_dir.glob("*.cache")))
        
        return {
            "level": CacheLevel.L3.value,
            "file_count": file_count,
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": hit_rate
        }


class MultiLevelCache:
    """多级缓存管理器"""
    
    def __init__(self, config: CacheConfig = None):
        self.config = config or CacheConfig()
        
        # 初始化各级缓存
        self.l1 = L1Cache(self.config) if self.config.l1_enabled else None
        self.l2 = L2Cache(self.config) if self.config.l2_enabled else None
        self.l3 = L3Cache(self.config) if self.config.l3_enabled else None
        
        # 缓存策略
        self.strategy = "l1_l2_l3"  # 读取策略：l1_l2_l3, l1_l2, l1_only
        
        # 启动后台清理任务
        if self.l3:
            self._start_cleanup_task()
    
    def _start_cleanup_task(self):
        """启动后台清理任务"""
        import threading
        
        def cleanup():
            while True:
                time.sleep(3600)  # 每小时清理一次
                if self.l3:
                    self.l3.cleanup_expired()
        
        thread = threading.Thread(target=cleanup, daemon=True)
        thread.start()
    
    def get(self, key: str) -> Optional[Any]:
        """获取缓存（多级查询）"""
        # L1查询
        if self.l1:
            value = self.l1.get(key)
            if value is not None:
                return value
        
        # L2查询
        if self.l2:
            value = self.l2.get(key)
            if value is not None:
                # 同步到L1
                if self.l1:
                    self.l1.set(key, value)
                return value
        
        # L3查询
        if self.l3:
            value = self.l3.get(key)
            if value is not None:
                # 同步到L1和L2
                if self.l1:
                    self.l1.set(key, value)
                if self.l2:
                    self.l2.set(key, value)
                return value
        
        return None
    
    def set(self, key: str, value: Any, ttl: int = None):
        """设置缓存（多级写入）"""
        if ttl is None:
            ttl = self.config.default_ttl
        
        # L1写入
        if self.l1:
            self.l1.set(key, value, ttl)
        
        # L2写入
        if self.l2:
            self.l2.set(key, value, ttl)
        
        # L3写入
        if self.l3:
            self.l3.set(key, value, ttl)
    
    def delete(self, key: str):
        """删除缓存（多级删除）"""
        if self.l1:
            self.l1.delete(key)
        if self.l2:
            self.l2.delete(key)
        if self.l3:
            self.l3.delete(key)
    
    def clear(self):
        """清空所有缓存"""
        if self.l1:
            self.l1.clear()
        if self.l2:
            self.l2.clear()
        if self.l3:
            self.l3.clear()
    
    def get_stats(self) -> Dict:
        """获取所有缓存的统计信息"""
        stats = {
            "strategy": self.strategy,
            "levels": {}
        }
        
        if self.l1:
            stats["levels"]["l1"] = self.l1.get_stats()
        if self.l2:
            stats["levels"]["l2"] = self.l2.get_stats()
        if self.l3:
            stats["levels"]["l3"] = self.l3.get_stats()
        
        # 计算总体命中率
        total_hits = sum(
            lvl.get("hits", 0) 
            for lvl in stats["levels"].values()
        )
        total_misses = sum(
            lvl.get("misses", 0) 
            for lvl in stats["levels"].values()
        )
        total = total_hits + total_misses
        stats["overall_hit_rate"] = total_hits / total if total > 0 else 0
        
        return stats
    
    def cached(self, key_prefix: str = "", ttl: int = None):
        """缓存装饰器"""
        def decorator(func: Callable):
            def wrapper(*args, **kwargs):
                # 生成缓存key
                cache_key = f"{key_prefix}:{hashlib.md5(str(args).encode()).hexdigest()}"
                
                # 尝试从缓存获取
                cached_value = self.get(cache_key)
                if cached_value is not None:
                    logger.debug(f"缓存命中: {cache_key}")
                    return cached_value
                
                # 执行函数
                result = func(*args, **kwargs)
                
                # 存入缓存
                self.set(cache_key, result, ttl)
                logger.debug(f"缓存存储: {cache_key}")
                
                return result
            return wrapper
        return decorator


# 全局缓存实例
_cache_instance: Optional[MultiLevelCache] = None


def get_cache(config: CacheConfig = None) -> MultiLevelCache:
    """获取全局缓存实例"""
    global _cache_instance
    if _cache_instance is None:
        _cache_instance = MultiLevelCache(config)
    return _cache_instance


def init_cache(config: CacheConfig):
    """初始化缓存"""
    global _cache_instance
    _cache_instance = MultiLevelCache(config)


# 便捷缓存函数
def cache_get(key: str) -> Optional[Any]:
    """获取缓存"""
    return get_cache().get(key)


def cache_set(key: str, value: Any, ttl: int = None):
    """设置缓存"""
    get_cache().set(key, value, ttl)


def cache_delete(key: str):
    """删除缓存"""
    get_cache().delete(key)


def cache_clear():
    """清空缓存"""
    get_cache().clear()


def cached(key_prefix: str = "", ttl: int = None):
    """缓存装饰器"""
    return get_cache().cached(key_prefix, ttl)
