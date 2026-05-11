"""
多级缓存系统
提供L1内存缓存、L2 Redis缓存、L3本地磁盘缓存的三级缓存架构
"""

import json
import pickle
import hashlib
import time
import os
from typing import Any, Optional, Dict, List, Union, Tuple
from datetime import datetime, timedelta
from collections import OrderedDict
from app.core.logger import logger
try:
    import redis

    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False
    redis = None

from app.core.logger import logger


class LRUCache:
    """LRU内存缓存实现"""

    def __init__(self, capacity: int = 1000, default_ttl: int = 300):
        """
        初始化LRU缓存

        Args:
            capacity: 缓存容量（条目数）
            default_ttl: 默认过期时间（秒）
        """
        self.capacity = capacity
        self.default_ttl = default_ttl
        self.cache = OrderedDict()
        self.timestamps = {}

    def _clean_expired(self):
        """清理过期条目"""
        current_time = time.time()
        expired_keys = []

        for key, expire_time in self.timestamps.items():
            if expire_time < current_time:
                expired_keys.append(key)

        for key in expired_keys:
            if key in self.cache:
                del self.cache[key]
                del self.timestamps[key]

    def get(self, key: str) -> Optional[Any]:
        """
        获取缓存值

        Args:
            key: 缓存键

        Returns:
            缓存值或None
        """
        self._clean_expired()

        if key not in self.cache:
            return None

        # 移动到最近使用位置
        value = self.cache.pop(key)
        self.cache[key] = value

        return value

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        """
        设置缓存值

        Args:
            key: 缓存键
            value: 缓存值
            ttl: 过期时间（秒），None使用默认值

        Returns:
            是否设置成功
        """
        self._clean_expired()

        # 如果超过容量，移除最久未使用的条目
        if len(self.cache) >= self.capacity:
            oldest_key = next(iter(self.cache))
            del self.cache[oldest_key]
            if oldest_key in self.timestamps:
                del self.timestamps[oldest_key]

        # 设置缓存
        self.cache[key] = value
        expire_time = time.time() + (ttl or self.default_ttl)
        self.timestamps[key] = expire_time

        return True

    def delete(self, key: str) -> bool:
        """
        删除缓存条目

        Args:
            key: 缓存键

        Returns:
            是否删除成功
        """
        if key in self.cache:
            del self.cache[key]
            if key in self.timestamps:
                del self.timestamps[key]
            return True
        return False

    def clear(self):
        """清空缓存"""
        self.cache.clear()
        self.timestamps.clear()

    def stats(self) -> Dict[str, Any]:
        """获取缓存统计信息"""
        self._clean_expired()
        return {
            "capacity": self.capacity,
            "size": len(self.cache),
            "usage_percentage": (len(self.cache) / self.capacity) * 100,
            "default_ttl": self.default_ttl,
        }


class RedisCache:
    """Redis缓存客户端"""

    def __init__(
        self,
        host: str = "localhost",
        port: int = 6379,
        db: int = 0,
        password: Optional[str] = None,
        default_ttl: int = 3600,
        connection_pool_size: int = 10,
    ):
        """
        初始化Redis缓存

        Args:
            host: Redis主机
            port: Redis端口
            db: Redis数据库编号
            password: Redis密码
            default_ttl: 默认过期时间（秒）
            connection_pool_size: 连接池大小
        """
        if not REDIS_AVAILABLE:
            raise ImportError("redis模块未安装，请运行: pip install redis")

        self.host = host
        self.port = port
        self.db = db
        self.password = password
        self.default_ttl = default_ttl
        self.connection_pool_size = connection_pool_size

        self._client = None
        self._connected = False

    def connect(self) -> bool:
        """连接Redis服务器"""
        try:
            connection_pool = redis.ConnectionPool(
                host=self.host,
                port=self.port,
                db=self.db,
                password=self.password,
                max_connections=self.connection_pool_size,
                decode_responses=True,
            )
            self._client = redis.Redis(connection_pool=connection_pool)

            # 测试连接
            self._client.ping()
            self._connected = True
            logger.info(f"Redis连接成功: {self.host}:{self.port}/{self.db}")
            return True

        except Exception as e:
            logger.error(f"Redis连接失败: {str(e)}")
            self._connected = False
            return False

    def is_connected(self) -> bool:
        """检查是否已连接"""
        if not self._connected or not self._client:
            return False

        try:
            self._client.ping()
            return True
        except Exception:
            self._connected = False
            return False

    def get(self, key: str) -> Optional[Any]:
        """
        获取缓存值

        Args:
            key: 缓存键

        Returns:
            缓存值或None
        """
        if not self.is_connected():
            return None

        try:
            value = self._client.get(key)
            if value:
                try:
                    return pickle.loads(value)
                except Exception:
                    try:
                        return json.loads(value)
                    except Exception:
                        return value
            return None
        except Exception as e:
            logger.warning(f"Redis获取失败 {key}: {str(e)}")
            return None

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        """
        设置缓存值

        Args:
            key: 缓存键
            value: 缓存值
            ttl: 过期时间（秒），None使用默认值

        Returns:
            是否设置成功
        """
        if not self.is_connected():
            return False

        try:
            # 序列化值
            try:
                serialized_value = pickle.dumps(value)
            except (pickle.PicklingError, TypeError, AttributeError):
                serialized_value = json.dumps(value).encode("utf-8")

            ttl = ttl or self.default_ttl
            if ttl > 0:
                result = self._client.setex(key, ttl, serialized_value)
            else:
                result = self._client.set(key, serialized_value)

            return bool(result)
        except Exception as e:
            logger.warning(f"Redis设置失败 {key}: {str(e)}")
            return False

    def delete(self, key: str) -> bool:
        """
        删除缓存条目

        Args:
            key: 缓存键

        Returns:
            是否删除成功
        """
        if not self.is_connected():
            return False

        try:
            result = self._client.delete(key)
            return bool(result)
        except Exception as e:
            logger.warning(f"Redis删除失败 {key}: {str(e)}")
            return False

    def clear(self, pattern: str = "*") -> int:
        """
        清除匹配模式的缓存

        Args:
            pattern: 键模式

        Returns:
            删除的键数量
        """
        if not self.is_connected():
            return 0

        try:
            keys = self._client.keys(pattern)
            if keys:
                return self._client.delete(*keys)
            return 0
        except Exception as e:
            logger.warning(f"Redis清除失败: {str(e)}")
            return 0

    def stats(self) -> Dict[str, Any]:
        """获取Redis统计信息"""
        if not self.is_connected():
            return {"connected": False}

        try:
            info = self._client.info()
            return {
                "connected": True,
                "used_memory": info.get("used_memory_human", "N/A"),
                "connected_clients": info.get("connected_clients", 0),
                "total_connections_received": info.get("total_connections_received", 0),
                "keyspace_hits": info.get("keyspace_hits", 0),
                "keyspace_misses": info.get("keyspace_misses", 0),
                "hit_rate": info.get("keyspace_hits", 0)
                / max(1, info.get("keyspace_hits", 0) + info.get("keyspace_misses", 0)),
            }
        except Exception as e:
            logger.warning(f"获取Redis统计信息失败: {str(e)}")
            return {"connected": False, "error": str(e)}


class DiskCache:
    """本地磁盘缓存"""

    def __init__(
        self,
        cache_dir: str = "cache",
        default_ttl: int = 86400,  # 24小时
        max_size_mb: int = 100,
    ):
        """
        初始化磁盘缓存

        Args:
            cache_dir: 缓存目录
            default_ttl: 默认过期时间（秒）
            max_size_mb: 最大缓存大小（MB）
        """
        self.cache_dir = cache_dir
        self.default_ttl = default_ttl
        self.max_size_bytes = max_size_mb * 1024 * 1024

        # 确保缓存目录存在
        os.makedirs(self.cache_dir, exist_ok=True)

        # 定期清理过期文件
        self._clean_expired()

    def _get_cache_path(self, key: str) -> str:
        """获取缓存文件路径"""
        # 使用MD5哈希作为文件名，避免非法字符
        key_hash = hashlib.md5(key.encode()).hexdigest()
        return os.path.join(self.cache_dir, f"{key_hash}.cache")

    def _clean_expired(self):
        """清理过期缓存文件"""
        current_time = time.time()

        for filename in os.listdir(self.cache_dir):
            if filename.endswith(".cache"):
                filepath = os.path.join(self.cache_dir, filename)
                try:
                    # 检查文件是否过期
                    mtime = os.path.getmtime(filepath)
                    if current_time - mtime > self.default_ttl:
                        os.remove(filepath)
                except (OSError, FileNotFoundError):
                    pass

    def _enforce_size_limit(self):
        """强制执行大小限制"""
        # 获取所有缓存文件
        cache_files = []
        total_size = 0

        for filename in os.listdir(self.cache_dir):
            if filename.endswith(".cache"):
                filepath = os.path.join(self.cache_dir, filename)
                try:
                    size = os.path.getsize(filepath)
                    mtime = os.path.getmtime(filepath)
                    cache_files.append((filepath, mtime, size))
                    total_size += size
                except (OSError, FileNotFoundError):
                    continue

        # 如果超过限制，按访问时间排序并删除最旧的文件
        if total_size > self.max_size_bytes:
            cache_files.sort(key=lambda x: x[1])  # 按修改时间排序

            deleted_size = 0
            for filepath, mtime, size in cache_files:
                try:
                    os.remove(filepath)
                    deleted_size += size

                    if total_size - deleted_size <= self.max_size_bytes:
                        break
                except (OSError, FileNotFoundError):
                    continue

    def get(self, key: str) -> Optional[Any]:
        """
        获取缓存值

        Args:
            key: 缓存键

        Returns:
            缓存值或None
        """
        cache_path = self._get_cache_path(key)

        if not os.path.exists(cache_path):
            return None

        # 检查是否过期
        current_time = time.time()
        mtime = os.path.getmtime(cache_path)

        if current_time - mtime > self.default_ttl:
            os.remove(cache_path)
            return None

        try:
            with open(cache_path, "rb") as f:
                data = pickle.load(f)
            return data
        except Exception as e:
            logger.warning(f"磁盘缓存读取失败 {key}: {str(e)}")
            try:
                os.remove(cache_path)
            except OSError:
                pass
            return None

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        """
        设置缓存值

        Args:
            key: 缓存键
            value: 缓存值
            ttl: 过期时间（秒），None使用默认值

        Returns:
            是否设置成功
        """
        cache_path = self._get_cache_path(key)

        try:
            with open(cache_path, "wb") as f:
                pickle.dump(value, f)

            # 强制执行大小限制
            self._enforce_size_limit()

            return True
        except Exception as e:
            logger.warning(f"磁盘缓存写入失败 {key}: {str(e)}")
            return False

    def delete(self, key: str) -> bool:
        """
        删除缓存条目

        Args:
            key: 缓存键

        Returns:
            是否删除成功
        """
        cache_path = self._get_cache_path(key)

        try:
            if os.path.exists(cache_path):
                os.remove(cache_path)
                return True
            return False
        except Exception as e:
            logger.warning(f"磁盘缓存删除失败 {key}: {str(e)}")
            return False

    def clear(self):
        """清空缓存"""
        try:
            for filename in os.listdir(self.cache_dir):
                if filename.endswith(".cache"):
                    filepath = os.path.join(self.cache_dir, filename)
                    try:
                        os.remove(filepath)
                    except OSError:
                        pass
            return True
        except Exception as e:
            logger.warning(f"磁盘缓存清空失败: {str(e)}")
            return False

    def stats(self) -> Dict[str, Any]:
        """获取磁盘缓存统计信息"""
        try:
            total_size = 0
            file_count = 0

            for filename in os.listdir(self.cache_dir):
                if filename.endswith(".cache"):
                    filepath = os.path.join(self.cache_dir, filename)
                    try:
                        total_size += os.path.getsize(filepath)
                        file_count += 1
                    except (OSError, FileNotFoundError):
                        continue

            return {
                "cache_dir": self.cache_dir,
                "file_count": file_count,
                "total_size_mb": total_size / (1024 * 1024),
                "max_size_mb": self.max_size_bytes / (1024 * 1024),
                "usage_percentage": (total_size / self.max_size_bytes) * 100
                if self.max_size_bytes > 0
                else 0,
            }
        except Exception as e:
            logger.warning(f"获取磁盘缓存统计失败: {str(e)}")
            return {"error": str(e)}


class CacheManager:
    """多级缓存管理器"""

    def __init__(
        self,
        l1_capacity: int = 1000,
        l1_ttl: int = 300,
        redis_host: str = "localhost",
        redis_port: int = 6379,
        redis_ttl: int = 3600,
        disk_cache_dir: str = "data/cache",
        disk_ttl: int = 86400,
        disk_max_size_mb: int = 100,
    ):
        """
        初始化多级缓存管理器

        Args:
            l1_capacity: L1缓存容量
            l1_ttl: L1缓存过期时间（秒）
            redis_host: Redis主机
            redis_port: Redis端口
            redis_ttl: Redis缓存过期时间（秒）
            disk_cache_dir: 磁盘缓存目录
            disk_ttl: 磁盘缓存过期时间（秒）
            disk_max_size_mb: 磁盘缓存最大大小（MB）
        """
        # L1: 内存缓存
        self.l1_cache = LRUCache(capacity=l1_capacity, default_ttl=l1_ttl)

        # L2: Redis缓存
        self.l2_cache = RedisCache(
            host=redis_host, port=redis_port, default_ttl=redis_ttl
        )

        # L3: 磁盘缓存
        self.l3_cache = DiskCache(
            cache_dir=disk_cache_dir, default_ttl=disk_ttl, max_size_mb=disk_max_size_mb
        )

        # 缓存统计
        self.stats = {
            "hits": {"l1": 0, "l2": 0, "l3": 0},
            "misses": 0,
            "writes": {"l1": 0, "l2": 0, "l3": 0},
        }

        # 连接Redis
        self.l2_connected = self.l2_cache.connect()
        if not self.l2_connected:
            logger.warning("Redis缓存不可用，将使用内存和磁盘缓存")

    def generate_key(self, *args, **kwargs) -> str:
        """
        生成缓存键

        Args:
            *args: 位置参数
            **kwargs: 关键字参数

        Returns:
            缓存键字符串
        """
        # 将参数序列化为字符串
        key_parts = []

        # 添加位置参数
        for arg in args:
            key_parts.append(str(arg))

        # 添加关键字参数（按键排序以确保一致性）
        for key in sorted(kwargs.keys()):
            key_parts.append(f"{key}={kwargs[key]}")

        # 连接并生成哈希
        key_string = "|".join(key_parts)
        return hashlib.md5(key_string.encode()).hexdigest()

    def get(self, key: str, default: Any = None) -> Any:
        """
        从多级缓存获取值

        Args:
            key: 缓存键
            default: 默认值

        Returns:
            缓存值或默认值
        """
        # L1缓存查找
        value = self.l1_cache.get(key)
        if value is not None:
            self.stats["hits"]["l1"] += 1
            return value

        # L2缓存查找（如果可用）
        if self.l2_connected:
            value = self.l2_cache.get(key)
            if value is not None:
                # 写入L1缓存
                self.l1_cache.set(key, value)
                self.stats["hits"]["l2"] += 1
                self.stats["writes"]["l1"] += 1
                return value

        # L3缓存查找
        value = self.l3_cache.get(key)
        if value is not None:
            # 写入L1和L2缓存
            self.l1_cache.set(key, value)
            if self.l2_connected:
                self.l2_cache.set(key, value)
            self.stats["hits"]["l3"] += 1
            self.stats["writes"]["l1"] += 1
            if self.l2_connected:
                self.stats["writes"]["l2"] += 1
            return value

        # 缓存未命中
        self.stats["misses"] += 1
        return default

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        """
        设置多级缓存值

        Args:
            key: 缓存键
            value: 缓存值
            ttl: 过期时间（秒），None使用各级缓存的默认值

        Returns:
            是否设置成功
        """
        # 写入L1缓存
        l1_success = self.l1_cache.set(key, value, ttl)
        if l1_success:
            self.stats["writes"]["l1"] += 1

        # 写入L2缓存（如果可用）
        l2_success = True
        if self.l2_connected:
            l2_success = self.l2_cache.set(key, value, ttl)
            if l2_success:
                self.stats["writes"]["l2"] += 1

        # 写入L3缓存
        l3_success = self.l3_cache.set(key, value, ttl)
        if l3_success:
            self.stats["writes"]["l3"] += 1

        return l1_success and l2_success and l3_success

    def delete(self, key: str) -> bool:
        """
        从多级缓存删除值

        Args:
            key: 缓存键

        Returns:
            是否删除成功
        """
        l1_success = self.l1_cache.delete(key)
        l2_success = self.l2_cache.delete(key) if self.l2_connected else True
        l3_success = self.l3_cache.delete(key)

        return l1_success and l2_success and l3_success

    def clear(self, level: Optional[str] = None) -> bool:
        """
        清空缓存

        Args:
            level: 缓存级别（l1/l2/l3/all），None表示所有

        Returns:
            是否清空成功
        """
        if level is None or level == "all":
            l1_success = self.l1_cache.clear()
            l2_success = self.l2_cache.clear() if self.l2_connected else True
            l3_success = self.l3_cache.clear()
            return l1_success and l2_success and l3_success
        elif level == "l1":
            return self.l1_cache.clear()
        elif level == "l2" and self.l2_connected:
            return self.l2_cache.clear()
        elif level == "l3":
            return self.l3_cache.clear()
        else:
            return False

    def get_stats(self) -> Dict[str, Any]:
        """获取缓存统计信息"""
        total_hits = sum(self.stats["hits"].values())
        total_requests = total_hits + self.stats["misses"]
        hit_rate = total_hits / total_requests if total_requests > 0 else 0

        return {
            "l1_cache": self.l1_cache.stats(),
            "l2_cache": self.l2_cache.stats()
            if self.l2_connected
            else {"connected": False},
            "l3_cache": self.l3_cache.stats(),
            "performance": {
                "total_hits": total_hits,
                "total_misses": self.stats["misses"],
                "total_requests": total_requests,
                "hit_rate": hit_rate,
                "hit_distribution": self.stats["hits"],
            },
            "writes": self.stats["writes"],
        }

    def warm_up(self, warm_up_data: Dict[str, Any]):
        """
        缓存预热

        Args:
            warm_up_data: 预热数据字典 {key: value}
        """
        logger.info(f"开始缓存预热，数据量: {len(warm_up_data)}")

        for key, value in warm_up_data.items():
            self.set(key, value)

        logger.info("缓存预热完成")


# 缓存装饰器
def cached(
    ttl: Optional[int] = None,
    key_prefix: str = "",
    cache_manager: Optional[CacheManager] = None,
):
    """
    缓存装饰器

    Args:
        ttl: 缓存过期时间（秒）
        key_prefix: 缓存键前缀
        cache_manager: 缓存管理器实例，None使用默认实例
    """

    def decorator(func):
        def wrapper(*args, **kwargs):
            # 获取或创建缓存管理器
            cm = cache_manager or _default_cache_manager

            # 生成缓存键
            cache_key = cm.generate_key(key_prefix, func.__name__, *args, **kwargs)

            # 尝试从缓存获取
            cached_value = cm.get(cache_key)
            if cached_value is not None:
                return cached_value

            # 执行函数
            result = func(*args, **kwargs)

            # 缓存结果
            cm.set(cache_key, result, ttl)

            return result

        return wrapper

    return decorator


# 异步缓存装饰器
def async_cached(
    ttl: Optional[int] = None,
    key_prefix: str = "",
    cache_manager: Optional[CacheManager] = None,
):
    """
    异步缓存装饰器

    Args:
        ttl: 缓存过期时间（秒）
        key_prefix: 缓存键前缀
        cache_manager: 缓存管理器实例，None使用默认实例
    """

    def decorator(func):
        async def wrapper(*args, **kwargs):
            # 获取或创建缓存管理器
            cm = cache_manager or _default_cache_manager

            # 生成缓存键
            cache_key = cm.generate_key(key_prefix, func.__name__, *args, **kwargs)

            # 尝试从缓存获取
            cached_value = cm.get(cache_key)
            if cached_value is not None:
                return cached_value

            # 执行函数
            result = await func(*args, **kwargs)

            # 缓存结果
            cm.set(cache_key, result, ttl)

            return result

        return wrapper

    return decorator


# 默认缓存管理器实例
_default_cache_manager: Optional[CacheManager] = None


def init_cache_manager(config: Optional[Dict[str, Any]] = None) -> CacheManager:
    """
    初始化默认缓存管理器

    Args:
        config: 配置字典

    Returns:
        缓存管理器实例
    """
    global _default_cache_manager

    if config is None:
        config = {}

    _default_cache_manager = CacheManager(
        l1_capacity=config.get("l1_capacity", 1000),
        l1_ttl=config.get("l1_ttl", 300),
        redis_host=config.get("redis_host", "localhost"),
        redis_port=config.get("redis_port", 6379),
        redis_ttl=config.get("redis_ttl", 3600),
        disk_cache_dir=config.get("disk_cache_dir", "data/cache"),
        disk_ttl=config.get("disk_ttl", 86400),
        disk_max_size_mb=config.get("disk_max_size_mb", 100),
    )

    return _default_cache_manager


def get_cache_manager() -> CacheManager:
    """
    获取缓存管理器实例

    Returns:
        缓存管理器实例
    """
    global _default_cache_manager

    if _default_cache_manager is None:
        _default_cache_manager = init_cache_manager()

    return _default_cache_manager


cache_manager = get_cache_manager()

InMemoryCache = LRUCache
MultiLevelCache = CacheManager
