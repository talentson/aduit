"""
Unit Tests for Cache Service
"""

import pytest
import asyncio
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime, timedelta

from app.services.cache_service import LRUCache, CacheManager


class TestLRUCache:
    """Test LRU cache functionality"""
    
    @pytest.fixture
    def cache(self):
        """Create LRU cache instance"""
        return LRUCache(maxsize=3)
    
    @pytest.mark.asyncio
    async def test_set_and_get(self, cache):
        """Test basic set and get operations"""
        await cache.set("key1", "value1")
        result = await cache.get("key1")
        assert result == "value1"
    
    @pytest.mark.asyncio
    async def test_get_nonexistent(self, cache):
        """Test getting nonexistent key"""
        result = await cache.get("nonexistent")
        assert result is None
    
    @pytest.mark.asyncio
    async def test_lru_eviction(self, cache):
        """Test LRU eviction when cache is full"""
        # Fill cache
        await cache.set("key1", "value1")
        await cache.set("key2", "value2")
        await cache.set("key3", "value3")
        
        # Add one more (should evict key1)
        await cache.set("key4", "value4")
        
        # key1 should be evicted
        result = await cache.get("key1")
        assert result is None
        
        # key2, key3, key4 should exist
        assert await cache.get("key2") == "value2"
        assert await cache.get("key3") == "value3"
        assert await cache.get("key4") == "value4"
    
    @pytest.mark.asyncio
    async def test_lru_access_order(self, cache):
        """Test LRU access order update"""
        await cache.set("key1", "value1")
        await cache.set("key2", "value2")
        await cache.set("key3", "value3")
        
        # Access key1 (moves to end)
        await cache.get("key1")
        
        # Add new key (should evict key2, not key1)
        await cache.set("key4", "value4")
        
        # key1 should still exist
        assert await cache.get("key1") == "value1"
        
        # key2 should be evicted
        assert await cache.get("key2") is None
    
    @pytest.mark.asyncio
    async def test_delete(self, cache):
        """Test delete operation"""
        await cache.set("key1", "value1")
        await cache.delete("key1")
        result = await cache.get("key1")
        assert result is None
    
    @pytest.mark.asyncio
    async def test_delete_pattern(self, cache):
        """Test pattern-based deletion"""
        await cache.set("user:1", "value1")
        await cache.set("user:2", "value2")
        await cache.set("doc:1", "value3")
        
        await cache.delete_pattern("user:*")
        
        assert await cache.get("user:1") is None
        assert await cache.get("user:2") is None
        assert await cache.get("doc:1") == "value3"
    
    @pytest.mark.asyncio
    async def test_clear(self, cache):
        """Test cache clear"""
        await cache.set("key1", "value1")
        await cache.set("key2", "value2")
        
        await cache.clear()
        
        assert len(cache) == 0
        assert await cache.get("key1") is None
    
    @pytest.mark.asyncio
    async def test_ttl_expiration(self, cache):
        """Test TTL expiration"""
        # Set with very short TTL
        await cache.set("key1", "value1", ttl=1)
        
        # Should exist immediately
        assert await cache.get("key1") == "value1"
        
        # Wait for expiration
        await asyncio.sleep(1.5)
        
        # Cleanup expired
        await cache.cleanup_expired()
        
        # Should be expired
        assert await cache.get("key1") is None


class TestCacheManager:
    """Test cache manager functionality"""
    
    @pytest.fixture
    async def manager(self):
        """Create cache manager instance"""
        manager = CacheManager()
        # Mock Redis connection
        manager.redis_client = AsyncMock()
        manager.is_connected = True
        return manager
    
    def test_generate_key(self, manager):
        """Test cache key generation"""
        key = manager._generate_key(
            service="document",
            resource_type="parsed",
            resource_id="doc-123",
            version="1",
        )
        assert key == "document:parsed:doc-123:1"
    
    @pytest.mark.asyncio
    async def test_get_l1_hit(self, manager):
        """Test L1 cache hit"""
        # Set in L1
        await manager.l1_cache.set(
            "document:parsed:doc-123:1",
            {"text": "content"},
        )
        
        # Get should hit L1
        result = await manager.get(
            service="document",
            resource_type="parsed",
            resource_id="doc-123",
        )
        
        assert result == {"text": "content"}
        assert manager.stats["l1_hits"] == 1
    
    @pytest.mark.asyncio
    async def test_get_l2_hit(self, manager):
        """Test L2 cache hit"""
        import json
        
        # Mock Redis response
        manager.redis_client.get = AsyncMock(
            return_value=json.dumps({"text": "content"})
        )
        
        # Get should hit L2
        result = await manager.get(
            service="document",
            resource_type="parsed",
            resource_id="doc-123",
        )
        
        assert result == {"text": "content"}
        assert manager.stats["l2_hits"] == 1
    
    @pytest.mark.asyncio
    async def test_get_cache_miss(self, manager):
        """Test cache miss"""
        # Mock Redis miss
        manager.redis_client.get = AsyncMock(return_value=None)
        
        # Get should miss
        result = await manager.get(
            service="document",
            resource_type="parsed",
            resource_id="doc-123",
        )
        
        assert result is None
        assert manager.stats["misses"] == 1
    
    @pytest.mark.asyncio
    async def test_set(self, manager):
        """Test cache set"""
        # Mock Redis set
        manager.redis_client.setex = AsyncMock()
        
        await manager.set(
            service="document",
            resource_type="parsed",
            resource_id="doc-123",
            value={"text": "content"},
            ttl=3600,
        )
        
        # Verify Redis was called
        manager.redis_client.setex.assert_called_once()
        
        # Verify L1 was set
        l1_result = await manager.l1_cache.get("document:parsed:doc-123:1")
        assert l1_result == {"text": "content"}
        
        assert manager.stats["sets"] == 1
    
    @pytest.mark.asyncio
    async def test_set_sensitive_data(self, manager):
        """Test setting sensitive data (skip L1)"""
        manager.redis_client.setex = AsyncMock()
        
        await manager.set(
            service="auth",
            resource_type="session",
            resource_id="user-123",
            value={"token": "secret"},
            is_sensitive=True,
        )
        
        # L1 should be skipped
        l1_result = await manager.l1_cache.get("auth:session:user-123:1")
        assert l1_result is None
    
    @pytest.mark.asyncio
    async def test_delete(self, manager):
        """Test cache delete"""
        # Set in both caches
        await manager.l1_cache.set("document:parsed:doc-123:1", "value")
        manager.redis_client.delete = AsyncMock()
        
        await manager.delete(
            service="document",
            resource_type="parsed",
            resource_id="doc-123",
        )
        
        # Verify L1 deleted
        l1_result = await manager.l1_cache.get("document:parsed:doc-123:1")
        assert l1_result is None
        
        # Verify Redis called
        manager.redis_client.delete.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_delete_pattern(self, manager):
        """Test pattern-based deletion"""
        # Set multiple entries
        await manager.l1_cache.set("document:parsed:doc-1:1", "value1")
        await manager.l1_cache.set("document:parsed:doc-2:1", "value2")
        
        manager.redis_client.keys = AsyncMock(
            return_value=["document:parsed:doc-1:1", "document:parsed:doc-2:1"]
        )
        manager.redis_client.delete = AsyncMock()
        
        await manager.delete_pattern(
            service="document",
            resource_type="parsed",
        )
        
        # Verify L1 cleared
        assert await manager.l1_cache.get("document:parsed:doc-1:1") is None
        assert await manager.l1_cache.get("document:parsed:doc-2:1") is None
    
    @pytest.mark.asyncio
    async def test_get_stats(self, manager):
        """Test statistics retrieval"""
        # Simulate some operations
        manager.stats["l1_hits"] = 10
        manager.stats["l2_hits"] = 5
        manager.stats["misses"] = 2
        
        stats = await manager.get_stats()
        
        assert stats["l1_cache"]["hits"] == 10
        assert stats["l2_cache"]["hits"] == 5
        assert stats["overall"]["misses"] == 2
        assert stats["overall"]["total_requests"] == 17
    
    @pytest.mark.asyncio
    async def test_warmup(self, manager):
        """Test cache warmup"""
        manager.redis_client.setex = AsyncMock()
        
        warmup_data = {
            "knowledge:rule:rule-1:1": ({"text": "rule1"}, 3600),
            "knowledge:rule:rule-2:1": ({"text": "rule2"}, 3600),
        }
        
        await manager.warmup(warmup_data)
        
        # Verify data was set
        result1 = await manager.l1_cache.get("knowledge:rule:rule-1:1")
        result2 = await manager.l1_cache.get("knowledge:rule:rule-2:1")
        
        assert result1 == {"text": "rule1"}
        assert result2 == {"text": "rule2"}


# Integration tests
class TestCacheIntegration:
    """Integration tests for cache service"""
    
    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_full_cache_flow(self):
        """Test complete cache flow"""
        manager = CacheManager()
        
        # Mock Redis
        manager.redis_client = AsyncMock()
        manager.is_connected = True
        manager.redis_client.get = AsyncMock(return_value=None)
        manager.redis_client.setex = AsyncMock()
        manager.redis_client.delete = AsyncMock()
        
        # Set value
        await manager.set(
            service="test",
            resource_type="data",
            resource_id="123",
            value={"key": "value"},
        )
        
        # Get value (should hit L1)
        result = await manager.get(
            service="test",
            resource_type="data",
            resource_id="123",
        )
        
        assert result == {"key": "value"}
        assert manager.stats["l1_hits"] == 1
        
        # Delete value
        await manager.delete(
            service="test",
            resource_type="data",
            resource_id="123",
        )
        
        # Get again (should miss)
        result = await manager.get(
            service="test",
            resource_type="data",
            resource_id="123",
        )
        
        assert result is None
        assert manager.stats["misses"] == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
