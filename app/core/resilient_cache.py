"""
弹性缓存管理器
Redis不可用时自动降级至内存缓存，支持Redis恢复后自动切回
"""

import asyncio
import hashlib
import json
from app.core.logger import logger
import pickle
import threading
import time
from collections import OrderedDict
from typing import Any, Dict, List, Optional, Tuple

try:
    import redis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False
    redis = None

from app.core.logger import logger
# logger migrated to app.core.logger
class _VolatileLRUCache:
    """易失性内存缓存，降级时使用"""

    def __init__(self, capacity: int = 2000, default_ttl: int = 300):
        self.capacity = capacity
        self.default_ttl = default_ttl
        self.cache: OrderedDict = OrderedDict()
        self.timestamps: Dict[str, float] = {}
        self._lock = threading.RLock()

    def _clean_expired(self):
        now = time.time()
        expired = [k for k, exp in self.timestamps.items() if exp < now]
        for k in expired:
            self.cache.pop(k, None)
            self.timestamps.pop(k, None)

    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            self._clean_expired()
            if key not in self.cache:
                return None
            value = self.cache.pop(key)
            self.cache[key] = value
            return value

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        with self._lock:
            self._clean_expired()
            if len(self.cache) >= self.capacity:
                oldest = next(iter(self.cache))
                del self.cache[oldest]
                self.timestamps.pop(oldest, None)
            self.cache[key] = value
            self.timestamps[key] = time.time() + (ttl or self.default_ttl)
            return True

    def delete(self, key: str) -> bool:
        with self._lock:
            if key in self.cache:
                del self.cache[key]
                self.timestamps.pop(key, None)
                return True
            return False

    def clear(self):
        with self._lock:
            self.cache.clear()
            self.timestamps.clear()

    def size(self) -> int:
        with self._lock:
            return len(self.cache)


class ResilientCacheManager:
    """弹性缓存管理器

    - Redis 可用时正常使用 Redis
    - Redis 不可用时自动降级至内存缓存，标注数据为"易失性"
    - 定期检测 Redis 恢复，恢复后自动切回
    """

    def __init__(
        self,
        redis_url: str = "redis://localhost:6379/1",
        redis_socket_timeout: int = 5,
        memory_capacity: int = 2000,
        memory_ttl: int = 300,
        recovery_check_interval: int = 30,
        key_prefix: str = "resilient_cache",
    ):
        self._redis_url = redis_url
        self._redis_socket_timeout = redis_socket_timeout
        self._key_prefix = key_prefix

        self._redis_client = None
        self._redis_available = False
        self._degraded = True

        self._memory_cache = _VolatileLRUCache(
            capacity=memory_capacity, default_ttl=memory_ttl
        )

        self._recovery_check_interval = recovery_check_interval
        self._recovery_thread: Optional[threading.Thread] = None
        self._running = False
        self._degraded_since: Optional[float] = None
        self._lock = threading.RLock()

        self._stats = {
            "hits": 0,
            "misses": 0,
            "writes": 0,
            "degraded_writes": 0,
            "recovery_count": 0,
        }

        self._try_connect_redis()
        self._start_recovery_checker()

    def _try_connect_redis(self) -> bool:
        if not REDIS_AVAILABLE:
            self._redis_available = False
            self._degraded = True
            return False
        try:
            self._redis_client = redis.from_url(
                self._redis_url,
                decode_responses=True,
                socket_timeout=self._redis_socket_timeout,
                socket_connect_timeout=self._redis_socket_timeout,
            )
            self._redis_client.ping()
            self._redis_available = True
            with self._lock:
                if self._degraded:
                    logger.info("Redis连接成功，从降级模式恢复正常")
                    self._stats["recovery_count"] += 1
                self._degraded = False
                self._degraded_since = None
            return True
        except Exception as e:
            logger.warning(f"Redis连接失败: {e}，使用内存缓存降级")
            self._redis_available = False
            with self._lock:
                if not self._degraded:
                    self._degraded_since = time.time()
                self._degraded = True
            return False

    def _start_recovery_checker(self):
        self._running = True
        self._recovery_thread = threading.Thread(
            target=self._check_redis_recovery, daemon=True
        )
        self._recovery_thread.start()

    def _check_redis_recovery(self):
        while self._running:
            try:
                if self._degraded:
                    if self._try_connect_redis():
                        logger.info("Redis已恢复，自动切回Redis缓存")
            except Exception as e:
                logger.debug(f"Redis恢复检测异常: {e}")
            time.sleep(self._recovery_check_interval)

    def _prefixed_key(self, key: str) -> str:
        return f"{self._key_prefix}:{key}"

    def _serialize(self, value: Any) -> bytes:
        try:
            return pickle.dumps(value)
        except (pickle.PicklingError, TypeError, AttributeError):
            return json.dumps(value, ensure_ascii=False, default=str).encode("utf-8")

    def _deserialize(self, raw: bytes) -> Any:
        try:
            return pickle.loads(raw)
        except Exception:
            try:
                return json.loads(raw.decode("utf-8"))
            except Exception:
                return raw

    def get(self, key: str) -> Optional[Any]:
        prefixed = self._prefixed_key(key)
        if not self._degraded and self._redis_available:
            try:
                raw = self._redis_client.get(prefixed)
                if raw is not None:
                    self._stats["hits"] += 1
                    return self._deserialize(raw.encode("latin-1") if isinstance(raw, str) else raw)
            except Exception as e:
                logger.warning(f"Redis读取失败，降级到内存缓存: {e}")
                with self._lock:
                    self._degraded = True
                    self._degraded_since = time.time()

        value = self._memory_cache.get(prefixed)
        if value is not None:
            self._stats["hits"] += 1
            return value

        self._stats["misses"] += 1
        return None

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        prefixed = self._prefixed_key(key)
        self._stats["writes"] += 1

        if not self._degraded and self._redis_available:
            try:
                serialized = self._serialize(value)
                effective_ttl = ttl or 3600
                self._redis_client.setex(prefixed, effective_ttl, serialized)
                return True
            except Exception as e:
                logger.warning(f"Redis写入失败，降级到内存缓存: {e}")
                with self._lock:
                    self._degraded = True
                    self._degraded_since = time.time()

        self._memory_cache.set(prefixed, value, ttl)
        self._stats["degraded_writes"] += 1
        return True

    def delete(self, key: str) -> bool:
        prefixed = self._prefixed_key(key)
        success = True
        if not self._degraded and self._redis_available:
            try:
                self._redis_client.delete(prefixed)
            except Exception:
                success = False
        self._memory_cache.delete(prefixed)
        return success

    def clear(self) -> bool:
        if not self._degraded and self._redis_available:
            try:
                pattern = f"{self._key_prefix}:*"
                keys = self._redis_client.keys(pattern)
                if keys:
                    self._redis_client.delete(*keys)
            except Exception:
                pass
        self._memory_cache.clear()
        return True

    def get_degradation_status(self) -> Dict[str, Any]:
        with self._lock:
            status = {
                "degraded": self._degraded,
                "redis_available": self._redis_available,
                "active_backend": "memory" if self._degraded else "redis",
                "volatile_data": self._degraded,
            }
            if self._degraded and self._degraded_since:
                status["degraded_duration_seconds"] = round(
                    time.time() - self._degraded_since, 1
                )
            status["memory_cache_size"] = self._memory_cache.size()
            status["stats"] = dict(self._stats)
            return status

    def stop(self):
        self._running = False
        if self._recovery_thread:
            self._recovery_thread.join(timeout=5)


_resilient_cache: Optional[ResilientCacheManager] = None
_cache_lock = threading.Lock()


def get_resilient_cache() -> ResilientCacheManager:
    global _resilient_cache
    if _resilient_cache is None:
        with _cache_lock:
            if _resilient_cache is None:
                try:
                    from app.core.settings import settings
                    redis_url = settings.CACHE_REDIS_URL
                    key_prefix = settings.CACHE_KEY_PREFIX
                except Exception:
                    redis_url = "redis://localhost:6379/1"
                    key_prefix = "resilient_cache"
                _resilient_cache = ResilientCacheManager(
                    redis_url=redis_url, key_prefix=key_prefix
                )
    return _resilient_cache
