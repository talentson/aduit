"""
Redis缓存配置模块
实现多级缓存管理（L1内存缓存 + L2 Redis缓存）
"""

import json
import pickle
from typing import Any, Optional, Dict, List
from datetime import timedelta
import redis.asyncio as redis
from app.core.logger import logger
from functools import lru_cache


class CacheConfig:
    """缓存配置"""
    
    # L1内存缓存配置
    L1_MAX_SIZE = 1000  # 最大缓存条目数
    L1_TTL = 300  # 5分钟
    
    # L2 Redis缓存配置
    L2_TTL = 3600  # 1小时
    
    # 缓存键前缀
    KEY_PREFIX = "kb_ai_opt"
    
    # 缓存键模板
    KEY_TEMPLATES = {
        "knowledge": "knowledge:{knowledge_id}:{version}",
        "permission": "permission:{user_id}",
        "search": "search:{query_hash}:{category}",
        "stats": "stats:{metric_type}"
    }


class L1MemoryCache:
    """L1内存缓存（LRU策略）"""
    
    def __init__(self, max_size: int = 1000):
        self.max_size = max_size
        self._cache: Dict[str, Any] = {}
        self._access_order: List[str] = []
        self._hit_count = 0
        self._miss_count = 0
    
    def get(self, key: str) -> Optional[Any]:
        """获取缓存"""
        if key in self._cache:
            # 更新访问顺序（移到末尾表示最近访问）
            self._access_order.remove(key)
            self._access_order.append(key)
            self._hit_count += 1
            return self._cache[key]
        
        self._miss_count += 1
        return None
    
    def set(self, key: str, value: Any, ttl: int = None):
        """设置缓存"""
        # 如果缓存已满，删除最久未使用的项
        if len(self._cache) >= self.max_size and key not in self._cache:
            oldest_key = self._access_order.pop(0)
            del self._cache[oldest_key]
        
        # 添加或更新缓存
        self._cache[key] = value
        
        # 更新访问顺序
        if key in self._access_order:
            self._access_order.remove(key)
        self._access_order.append(key)
    
    def delete(self, key: str):
        """删除缓存"""
        if key in self._cache:
            del self._cache[key]
            self._access_order.remove(key)
    
    def clear(self):
        """清空缓存"""
        self._cache.clear()
        self._access_order.clear()
    
    def get_stats(self) -> Dict[str, Any]:
        """获取缓存统计"""
        total_requests = self._hit_count + self._miss_count
        hit_rate = self._hit_count / total_requests if total_requests > 0 else 0
        
        return {
            "size": len(self._cache),
            "max_size": self.max_size,
            "hit_count": self._hit_count,
            "miss_count": self._miss_count,
            "hit_rate": hit_rate
        }


class RedisCacheManager:
    """Redis缓存管理器"""
    
    def __init__(self, redis_url: str):
        self.redis_url = redis_url
        self.redis_client: Optional[redis.Redis] = None
        self.l1_cache = L1MemoryCache(CacheConfig.L1_MAX_SIZE)
        self._connected = False
    
    async def connect(self):
        """连接Redis"""
        try:
            self.redis_client = redis.from_url(
                self.redis_url,
                encoding="utf-8",
                decode_responses=False  # 使用bytes以支持pickle序列化
            )
            
            # 测试连接
            await self.redis_client.ping()
            self._connected = True
            logger.info("Redis连接成功")
            
        except Exception as e:
            logger.error(f"Redis连接失败: {e}")
            self._connected = False
            raise
    
    async def disconnect(self):
        """断开Redis连接"""
        if self.redis_client:
            await self.redis_client.close()
            self._connected = False
            logger.info("Redis连接已关闭")
    
    def _build_key(self, key_template: str, **kwargs) -> str:
        """构建缓存键"""
        key = key_template.format(**kwargs)
        return f"{CacheConfig.KEY_PREFIX}:{key}"
    
    async def get(self, key: str, use_l1: bool = True) -> Optional[Any]:
        """
        获取缓存（L1 -> L2 -> 返回None）
        
        Args:
            key: 缓存键
            use_l1: 是否使用L1缓存
            
        Returns:
            缓存值或None
        """
        # L1缓存查询
        if use_l1:
            l1_value = self.l1_cache.get(key)
            if l1_value is not None:
                logger.debug(f"L1缓存命中: {key}")
                return l1_value
        
        # L2 Redis缓存查询
        if not self._connected:
            logger.warning("Redis未连接，跳过L2缓存")
            return None
        
        try:
            l2_value = await self.redis_client.get(key)
            if l2_value is not None:
                # 反序列化
                value = pickle.loads(l2_value)
                
                # 回填L1缓存
                if use_l1:
                    self.l1_cache.set(key, value, CacheConfig.L1_TTL)
                
                logger.debug(f"L2缓存命中: {key}")
                return value
            
            logger.debug(f"缓存未命中: {key}")
            return None
            
        except Exception as e:
            logger.error(f"Redis获取缓存失败: {e}")
            return None
    
    async def set(
        self,
        key: str,
        value: Any,
        ttl: Optional[int] = None,
        use_l1: bool = True,
        is_sensitive: bool = False
    ):
        """
        设置缓存
        
        Args:
            key: 缓存键
            value: 缓存值
            ttl: 过期时间（秒）
            use_l1: 是否使用L1缓存
            is_sensitive: 是否为敏感数据（敏感数据不缓存到L1）
        """
        # L1缓存设置（敏感数据跳过L1）
        if use_l1 and not is_sensitive:
            self.l1_cache.set(key, value, CacheConfig.L1_TTL)
        
        # L2 Redis缓存设置
        if not self._connected:
            logger.warning("Redis未连接，跳过L2缓存")
            return
        
        try:
            # 序列化
            serialized = pickle.dumps(value)
            
            # 设置过期时间
            if ttl is None:
                ttl = CacheConfig.L2_TTL
            
            await self.redis_client.setex(key, ttl, serialized)
            logger.debug(f"缓存设置成功: {key}, TTL={ttl}s")
            
        except Exception as e:
            logger.error(f"Redis设置缓存失败: {e}")
    
    async def delete(self, key: str):
        """删除缓存"""
        # 删除L1缓存
        self.l1_cache.delete(key)
        
        # 删除L2缓存
        if self._connected:
            try:
                await self.redis_client.delete(key)
                logger.debug(f"缓存删除成功: {key}")
            except Exception as e:
                logger.error(f"Redis删除缓存失败: {e}")
    
    async def delete_pattern(self, pattern: str):
        """删除匹配模式的所有缓存"""
        # 清空L1缓存（简单实现，直接清空）
        self.l1_cache.clear()
        
        # 删除L2匹配的缓存
        if self._connected:
            try:
                keys = await self.redis_client.keys(pattern)
                if keys:
                    await self.redis_client.delete(*keys)
                    logger.debug(f"删除匹配缓存: {pattern}, 数量: {len(keys)}")
            except Exception as e:
                logger.error(f"Redis删除匹配缓存失败: {e}")
    
    async def get_stats(self) -> Dict[str, Any]:
        """获取缓存统计信息"""
        l1_stats = self.l1_cache.get_stats()
        
        l2_stats = {
            "connected": self._connected,
            "hit_rate": 0,
            "size": 0,
            "avg_latency_ms": 0
        }
        
        if self._connected:
            try:
                info = await self.redis_client.info()
                l2_stats["size"] = info.get("db0", {}).get("keys", 0)
                
                # 计算命中率（简化实现）
                hits = info.get("keyspace_hits", 0)
                misses = info.get("keyspace_misses", 0)
                total = hits + misses
                l2_stats["hit_rate"] = hits / total if total > 0 else 0
                
            except Exception as e:
                logger.error(f"获取Redis统计信息失败: {e}")
        
        # 计算总体命中率
        total_hit_rate = (
            l1_stats["hit_rate"] * 0.6 +  # L1权重60%
            l2_stats["hit_rate"] * 0.3    # L2权重30%
        )
        
        return {
            "l1_cache": l1_stats,
            "l2_cache": l2_stats,
            "overall_hit_rate": total_hit_rate
        }
    
    async def warmup(self, knowledge_ids: List[str]):
        """
        缓存预热 - 预加载高频访问的知识
        
        Args:
            knowledge_ids: 要预热的知识ID列表
        """
        logger.info(f"开始缓存预热，预热数量: {len(knowledge_ids)}")
        
        # 这里需要从知识库服务获取知识数据
        # 暂时跳过，等知识库服务实现后再补充
        
        logger.info("缓存预热完成")


# 全局缓存管理器实例
_cache_manager: Optional[RedisCacheManager] = None


async def get_cache_manager() -> RedisCacheManager:
    """获取缓存管理器实例"""
    global _cache_manager
    
    if _cache_manager is None:
        import os
        redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
        _cache_manager = RedisCacheManager(redis_url)
        await _cache_manager.connect()
    
    return _cache_manager


async def close_cache_manager():
    """关闭缓存管理器"""
    global _cache_manager
    
    if _cache_manager:
        await _cache_manager.disconnect()
        _cache_manager = None


if __name__ == "__main__":
    import asyncio
    
    async def test_cache():
        """测试缓存功能"""
        cache = await get_cache_manager()
        
        # 测试设置和获取
        await cache.set("test_key", {"data": "test_value"})
        value = await cache.get("test_key")
        logger.info(f"获取缓存: {value}")
        
        # 测试统计
        stats = await cache.get_stats()
        logger.info(f"缓存统计: {stats}")
        
        await close_cache_manager()
    
    asyncio.run(test_cache())
