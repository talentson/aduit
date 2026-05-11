"""
Redis Cache Service
Implements multi-level caching with L1 (memory) and L2 (Redis) support
"""

import asyncio
import json
import hashlib
from collections import OrderedDict
from typing import Any, Optional, Dict, List
from datetime import datetime, timedelta

import redis.asyncio as redis
from app.core.logger import logger

from app.core.config import config


class LRUCache:
    """Thread-safe LRU cache implementation"""

    def __init__(self, maxsize: int = 10000):
        self.maxsize = maxsize
        self.cache: OrderedDict = OrderedDict()
        self.lock = asyncio.Lock()

    async def get(self, key: str) -> Optional[Any]:
        """Get value from cache"""
        async with self.lock:
            if key in self.cache:
                # Move to end (most recently used)
                self.cache.move_to_end(key)
                return self.cache[key][0]  # Return value, not (value, expire_time)
            return None

    async def set(self, key: str, value: Any, ttl: int = 300):
        """Set value in cache with TTL"""
        async with self.lock:
            # Remove if exists
            if key in self.cache:
                del self.cache[key]

            # Add to end
            expire_time = datetime.now() + timedelta(seconds=ttl)
            self.cache[key] = (value, expire_time)

            # Evict oldest if over capacity
            while len(self.cache) > self.maxsize:
                self.cache.popitem(last=False)

    async def delete(self, key: str):
        """Delete key from cache"""
        async with self.lock:
            if key in self.cache:
                del self.cache[key]

    async def delete_pattern(self, pattern: str):
        """Delete keys matching pattern"""
        async with self.lock:
            keys_to_delete = []
            for key in self.cache:
                if self._match_pattern(key, pattern):
                    keys_to_delete.append(key)

            for key in keys_to_delete:
                del self.cache[key]

    async def clear(self):
        """Clear all cache"""
        async with self.lock:
            self.cache.clear()

    async def cleanup_expired(self):
        """Remove expired entries"""
        async with self.lock:
            now = datetime.now()
            keys_to_delete = []
            for key, (value, expire_time) in self.cache.items():
                if expire_time < now:
                    keys_to_delete.append(key)

            for key in keys_to_delete:
                del self.cache[key]

    def _match_pattern(self, key: str, pattern: str) -> bool:
        """Simple pattern matching (supports * wildcard)"""
        import fnmatch

        return fnmatch.fnmatch(key, pattern)

    def __len__(self):
        return len(self.cache)


class CacheManager:
    """Multi-level cache manager with L1 (memory) and L2 (Redis) support"""

    def __init__(self):
        self.l1_cache = LRUCache(maxsize=config.CACHE_L1_MAX_SIZE)
        self.redis_client: Optional[redis.Redis] = None
        self.is_connected = False

        # Statistics
        self.stats = {
            "l1_hits": 0,
            "l2_hits": 0,
            "misses": 0,
            "sets": 0,
            "deletes": 0,
        }

    async def connect(self):
        """Connect to Redis"""
        try:
            self.redis_client = redis.from_url(
                config.CACHE_REDIS_URL,
                encoding="utf-8",
                decode_responses=True,
            )
            await self.redis_client.ping()
            self.is_connected = True
            logger.success("Redis cache connected successfully")
        except Exception as e:
            logger.warning(f"Redis connection failed: {e}, using L1 cache only")
            self.is_connected = False

    async def disconnect(self):
        """Disconnect from Redis"""
        if self.redis_client:
            await self.redis_client.close()
            self.is_connected = False
            logger.info("Redis cache disconnected")

    def _generate_key(
        self, service: str, resource_type: str, resource_id: str, version: str = "1"
    ) -> str:
        """Generate cache key following naming convention"""
        return f"{service}:{resource_type}:{resource_id}:{version}"

    def _hash_key(self, key: str) -> str:
        """Generate hash for sensitive keys"""
        return hashlib.sha256(key.encode()).hexdigest()

    async def get(
        self,
        service: str,
        resource_type: str,
        resource_id: str,
        version: str = "1",
        is_sensitive: bool = False,
    ) -> Optional[Any]:
        """Get value from cache (L1 -> L2)"""
        key = self._generate_key(service, resource_type, resource_id, version)

        # L1 cache lookup (skip for sensitive data)
        if not is_sensitive:
            value = await self.l1_cache.get(key)
            if value is not None:
                self.stats["l1_hits"] += 1
                logger.debug(f"L1 cache hit: {key}")
                return value

        # L2 cache lookup
        if self.is_connected:
            try:
                value = await self.redis_client.get(key)
                if value is not None:
                    self.stats["l2_hits"] += 1
                    logger.debug(f"L2 cache hit: {key}")

                    # Deserialize
                    data = json.loads(value)

                    # Backfill L1 (skip for sensitive data)
                    if not is_sensitive:
                        await self.l1_cache.set(key, data, ttl=300)

                    return data
            except Exception as e:
                logger.warning(f"Redis get error: {e}")

        # Cache miss
        self.stats["misses"] += 1
        logger.debug(f"Cache miss: {key}")
        return None

    async def set(
        self,
        service: str,
        resource_type: str,
        resource_id: str,
        value: Any,
        ttl: int = 3600,
        version: str = "1",
        is_sensitive: bool = False,
    ):
        """Set value in cache (L1 + L2)"""
        key = self._generate_key(service, resource_type, resource_id, version)
        self.stats["sets"] += 1

        # Serialize
        data = json.dumps(value, ensure_ascii=False)

        # Set in L2 (Redis)
        if self.is_connected:
            try:
                await self.redis_client.setex(key, ttl, data)
                logger.debug(f"L2 cache set: {key}, TTL: {ttl}s")
            except Exception as e:
                logger.warning(f"Redis set error: {e}")

        # Set in L1 (skip for sensitive data)
        if not is_sensitive:
            await self.l1_cache.set(key, value, ttl=min(ttl, 300))
            logger.debug(f"L1 cache set: {key}")

    async def delete(
        self,
        service: str,
        resource_type: str,
        resource_id: str,
        version: str = "1",
    ):
        """Delete value from cache"""
        key = self._generate_key(service, resource_type, resource_id, version)
        self.stats["deletes"] += 1

        # Delete from L1
        await self.l1_cache.delete(key)

        # Delete from L2
        if self.is_connected:
            try:
                await self.redis_client.delete(key)
                logger.debug(f"Cache deleted: {key}")
            except Exception as e:
                logger.warning(f"Redis delete error: {e}")

    async def delete_pattern(
        self,
        service: str,
        resource_type: str = "*",
        resource_id: str = "*",
    ):
        """Delete keys matching pattern"""
        pattern = self._generate_key(service, resource_type, resource_id, "*")
        self.stats["deletes"] += 1

        # Delete from L1
        await self.l1_cache.delete_pattern(pattern)

        # Delete from L2
        if self.is_connected:
            try:
                keys = await self.redis_client.keys(pattern)
                if keys:
                    await self.redis_client.delete(*keys)
                    logger.debug(
                        f"Cache pattern deleted: {pattern}, count: {len(keys)}"
                    )
            except Exception as e:
                logger.warning(f"Redis delete pattern error: {e}")

    async def invalidate_related(
        self,
        service: str,
        resource_type: str,
        resource_id: str,
    ):
        """Invalidate all related cache entries"""
        # Invalidate specific entry
        await self.delete(service, resource_type, resource_id)

        # Invalidate list caches
        await self.delete_pattern(service, resource_type, "*")

        logger.debug(
            f"Related cache invalidated: {service}:{resource_type}:{resource_id}"
        )

    async def warmup(self, warmup_data: Dict[str, Any]):
        """Warmup cache with preloaded data"""
        logger.info("Starting cache warmup...")

        count = 0
        for key, (value, ttl) in warmup_data.items():
            parts = key.split(":")
            if len(parts) >= 3:
                service, resource_type, resource_id = parts[0], parts[1], parts[2]
                version = parts[3] if len(parts) > 3 else "1"

                await self.set(
                    service=service,
                    resource_type=resource_type,
                    resource_id=resource_id,
                    value=value,
                    ttl=ttl,
                    version=version,
                )
                count += 1

        logger.success(f"Cache warmup completed: {count} entries loaded")

    async def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics"""
        total_requests = (
            self.stats["l1_hits"] + self.stats["l2_hits"] + self.stats["misses"]
        )

        return {
            "l1_cache": {
                "size": len(self.l1_cache),
                "max_size": self.l1_cache.maxsize,
                "hits": self.stats["l1_hits"],
                "hit_rate": self.stats["l1_hits"] / total_requests
                if total_requests > 0
                else 0,
            },
            "l2_cache": {
                "hits": self.stats["l2_hits"],
                "hit_rate": self.stats["l2_hits"] / total_requests
                if total_requests > 0
                else 0,
                "is_connected": self.is_connected,
            },
            "overall": {
                "total_requests": total_requests,
                "misses": self.stats["misses"],
                "sets": self.stats["sets"],
                "deletes": self.stats["deletes"],
                "overall_hit_rate": (self.stats["l1_hits"] + self.stats["l2_hits"])
                / total_requests
                if total_requests > 0
                else 0,
            },
        }

    async def cleanup(self):
        """Periodic cleanup task"""
        # Cleanup expired L1 entries
        await self.l1_cache.cleanup_expired()
        logger.debug("Cache cleanup completed")


# Global cache manager instance
cache_manager = CacheManager()


async def get_cache() -> CacheManager:
    """Get cache manager instance"""
    if not cache_manager.is_connected:
        await cache_manager.connect()
    return cache_manager
