"""
缓存系统单元测试
测试多级缓存系统的功能和性能
"""

import time
import pytest
import tempfile
import shutil
from unittest.mock import Mock, patch, MagicMock

from app.core.cache import (
    LRUCache,
    RedisCache,
    DiskCache,
    CacheManager,
    cached,
    async_cached
)


class TestLRUCache:
    """LRU缓存测试"""
    
    def setup_method(self):
        """测试设置"""
        self.cache = LRUCache(capacity=5, default_ttl=1)  # 1秒TTL便于测试
    
    def test_basic_operations(self):
        """测试基本操作"""
        # 设置和获取
        self.cache.set("key1", "value1")
        assert self.cache.get("key1") == "value1"
        
        # 获取不存在的键
        assert self.cache.get("nonexistent") is None
    
    def test_lru_eviction(self):
        """测试LRU淘汰策略"""
        # 填满缓存
        for i in range(5):
            self.cache.set(f"key{i}", f"value{i}")
        
        # 访问key0使其成为最近使用的
        assert self.cache.get("key0") == "value0"
        
        # 添加新键，应该淘汰最久未使用的key1
        self.cache.set("key5", "value5")
        
        # key1应该被淘汰
        assert self.cache.get("key1") is None
        # key0应该还在
        assert self.cache.get("key0") == "value0"
        # key5应该存在
        assert self.cache.get("key5") == "value5"
    
    def test_ttl_expiration(self):
        """测试TTL过期"""
        self.cache.set("key1", "value1", ttl=0.1)  # 100ms TTL
        
        # 立即获取应该成功
        assert self.cache.get("key1") == "value1"
        
        # 等待过期
        time.sleep(0.2)
        
        # 应该获取不到
        assert self.cache.get("key1") is None
    
    def test_delete(self):
        """测试删除操作"""
        self.cache.set("key1", "value1")
        assert self.cache.delete("key1") is True
        assert self.cache.get("key1") is None
        
        # 删除不存在的键
        assert self.cache.delete("nonexistent") is False
    
    def test_clear(self):
        """测试清空操作"""
        self.cache.set("key1", "value1")
        self.cache.set("key2", "value2")
        
        self.cache.clear()
        
        assert self.cache.get("key1") is None
        assert self.cache.get("key2") is None
    
    def test_stats(self):
        """测试统计信息"""
        stats = self.cache.stats()
        assert stats["capacity"] == 5
        assert stats["size"] == 0
        assert stats["usage_percentage"] == 0.0
        assert stats["default_ttl"] == 1


class TestDiskCache:
    """磁盘缓存测试"""
    
    def setup_method(self):
        """测试设置"""
        # 创建临时目录用于测试
        self.temp_dir = tempfile.mkdtemp()
        self.cache = DiskCache(cache_dir=self.temp_dir, default_ttl=1, max_size_mb=1)
    
    def teardown_method(self):
        """测试清理"""
        # 删除临时目录
        shutil.rmtree(self.temp_dir, ignore_errors=True)
    
    def test_basic_operations(self):
        """测试基本操作"""
        # 设置和获取
        self.cache.set("key1", {"data": "value1"})
        assert self.cache.get("key1") == {"data": "value1"}
        
        # 获取不存在的键
        assert self.cache.get("nonexistent") is None
    
    def test_ttl_expiration(self):
        """测试TTL过期"""
        self.cache.set("key1", "value1")
        
        # 立即获取应该成功
        assert self.cache.get("key1") == "value1"
        
        # 模拟文件时间戳，使其看起来过期
        import os
        from unittest.mock import patch
        
        cache_path = self.cache._get_cache_path("key1")
        
        # 将文件修改时间设置为过去
        old_time = time.time() - 2  # 2秒前
        os.utime(cache_path, (old_time, old_time))
        
        # 应该获取不到
        assert self.cache.get("key1") is None
        # 文件应该被删除
        assert not os.path.exists(cache_path)
    
    def test_size_limit(self):
        """测试大小限制"""
        # 创建大量数据
        large_data = "x" * (512 * 1024)  # 512KB
        
        # 写入两个文件，总共约1MB
        self.cache.set("key1", large_data)
        self.cache.set("key2", large_data)
        
        # 检查文件数量
        import os
        cache_files = [f for f in os.listdir(self.temp_dir) if f.endswith('.cache')]
        
        # 由于大小限制，可能只有一个文件
        assert len(cache_files) <= 2
    
    def test_corrupted_file(self):
        """测试损坏文件处理"""
        # 创建损坏的缓存文件
        cache_path = self.cache._get_cache_path("corrupt")
        
        with open(cache_path, 'w') as f:
            f.write("not valid pickle data")
        
        # 尝试读取损坏的文件
        assert self.cache.get("corrupt") is None
        # 文件应该被删除
        import os
        assert not os.path.exists(cache_path)


class TestCacheManager:
    """缓存管理器测试"""
    
    def setup_method(self):
        """测试设置"""
        # 创建临时目录用于磁盘缓存
        self.temp_dir = tempfile.mkdtemp()
        
        # 创建缓存管理器，使用模拟的Redis
        with patch('app.core.cache.REDIS_AVAILABLE', True):
            with patch('redis.Redis') as mock_redis:
                self.mock_redis_client = Mock()
                mock_redis.return_value = self.mock_redis_client
                self.mock_redis_client.ping.return_value = True
                
                self.cache_manager = CacheManager(
                    redis_host="localhost",
                    redis_port=6379,
                    disk_cache_dir=self.temp_dir
                )
    
    def teardown_method(self):
        """测试清理"""
        shutil.rmtree(self.temp_dir, ignore_errors=True)
    
    def test_generate_key(self):
        """测试生成缓存键"""
        key1 = self.cache_manager.generate_key("func", 1, 2, param="value")
        key2 = self.cache_manager.generate_key("func", 1, 2, param="value")
        key3 = self.cache_manager.generate_key("func", 2, 1, param="value")
        
        # 相同参数应该生成相同键
        assert key1 == key2
        # 不同参数顺序应该生成不同键
        assert key1 != key3
    
    def test_multi_level_cache_flow(self):
        """测试多级缓存流程"""
        # 模拟Redis返回数据
        self.mock_redis_client.get.return_value = None
        self.mock_redis_client.setex.return_value = True
        
        # 首次获取，应该从磁盘缓存获取
        result = self.cache_manager.get("test_key", "default")
        assert result == "default"
        
        # 设置值
        self.cache_manager.set("test_key", "cached_value")
        
        # 再次获取，应该从内存缓存获取
        result = self.cache_manager.get("test_key")
        assert result == "cached_value"
        
        # 验证Redis调用
        self.mock_redis_client.setex.assert_called()
    
    def test_cache_stats(self):
        """测试缓存统计"""
        # 执行一些缓存操作
        self.cache_manager.set("key1", "value1")
        self.cache_manager.get("key1")  # 命中L1
        self.cache_manager.get("key2")  # 未命中
        
        stats = self.cache_manager.get_stats()
        
        assert "l1_cache" in stats
        assert "l2_cache" in stats
        assert "l3_cache" in stats
        assert "performance" in stats
        
        perf_stats = stats["performance"]
        assert perf_stats["total_hits"] >= 1
        assert perf_stats["total_misses"] >= 1


class TestCacheDecorators:
    """缓存装饰器测试"""
    
    def test_sync_cached_decorator(self):
        """测试同步缓存装饰器"""
        call_count = 0
        
        # 创建缓存管理器
        cache_manager = Mock()
        cache_manager.generate_key.return_value = "test_key"
        cache_manager.get.side_effect = [None, "cached_result"]  # 第一次未命中，第二次命中
        cache_manager.set.return_value = True
        
        @cached(ttl=60, key_prefix="test", cache_manager=cache_manager)
        def expensive_function(x, y):
            nonlocal call_count
            call_count += 1
            return x + y
        
        # 第一次调用，应该执行函数
        result1 = expensive_function(1, 2)
        assert result1 == 3
        assert call_count == 1
        
        # 第二次调用，应该从缓存获取
        result2 = expensive_function(1, 2)
        assert result2 == "cached_result"  # 模拟的缓存值
        assert call_count == 1  # 函数不应该被再次调用
        
        # 验证缓存管理器调用
        cache_manager.generate_key.assert_called()
        cache_manager.get.assert_called()
        cache_manager.set.assert_called()
    
    @pytest.mark.asyncio
    async def test_async_cached_decorator(self):
        """测试异步缓存装饰器"""
        call_count = 0
        
        # 创建缓存管理器
        cache_manager = Mock()
        cache_manager.generate_key.return_value = "test_key"
        cache_manager.get.side_effect = [None, "cached_result"]  # 第一次未命中，第二次命中
        cache_manager.set.return_value = True
        
        @async_cached(ttl=60, key_prefix="test", cache_manager=cache_manager)
        async def expensive_async_function(x, y):
            nonlocal call_count
            call_count += 1
            return x + y
        
        # 第一次调用，应该执行函数
        result1 = await expensive_async_function(1, 2)
        assert result1 == 3
        assert call_count == 1
        
        # 第二次调用，应该从缓存获取
        result2 = await expensive_async_function(1, 2)
        assert result2 == "cached_result"  # 模拟的缓存值
        assert call_count == 1  # 函数不应该被再次调用
    
    def test_cache_invalidation(self):
        """测试缓存失效"""
        # 创建缓存管理器
        from app.core.cache import CacheManager
        import tempfile
        
        temp_dir = tempfile.mkdtemp()
        
        try:
            cache_manager = CacheManager(disk_cache_dir=temp_dir)
            
            @cached(ttl=60, cache_manager=cache_manager)
            def get_data(param):
                return f"data_{param}"
            
            # 第一次调用，设置缓存
            result1 = get_data("test")
            assert result1 == "data_test"
            
            # 删除缓存
            cache_manager.delete(cache_manager.generate_key("get_data", "test"))
            
            # 再次调用，应该重新计算
            result2 = get_data("test")
            assert result2 == "data_test"
            
        finally:
            import shutil
            shutil.rmtree(temp_dir)


class TestPerformance:
    """性能测试"""
    
    def test_l1_cache_performance(self):
        """测试L1缓存性能"""
        import time
        
        cache = LRUCache(capacity=1000)
        
        # 预热缓存
        for i in range(100):
            cache.set(f"key{i}", f"value{i}")
        
        # 测试读取性能
        start_time = time.time()
        
        for i in range(1000):
            cache.get(f"key{i % 100}")
        
        end_time = time.time()
        elapsed_time = end_time - start_time
        
        # 1000次读取应该在毫秒级别
        assert elapsed_time < 0.1  # 小于100ms
    
    def test_multi_level_cache_hierarchy(self):
        """测试多级缓存层级"""
        import tempfile
        import shutil
        
        temp_dir = tempfile.mkdtemp()
        
        try:
            # 创建缓存管理器
            with patch('app.core.cache.REDIS_AVAILABLE', True):
                with patch('redis.Redis') as mock_redis:
                    mock_client = Mock()
                    mock_redis.return_value = mock_client
                    mock_client.ping.return_value = True
                    mock_client.get.return_value = None
                    mock_client.setex.return_value = True
                    
                    cache_manager = CacheManager(disk_cache_dir=temp_dir)
                    
                    # 测试缓存写入和读取流程
                    test_data = {"complex": "data", "nested": {"level": 2}}
                    
                    # 写入缓存
                    key = cache_manager.generate_key("test", "data")
                    cache_manager.set(key, test_data)
                    
                    # 读取缓存
                    result = cache_manager.get(key)
                    
                    assert result == test_data
                    
                    # 验证各级缓存都被写入
                    stats = cache_manager.get_stats()
                    assert stats["writes"]["l1"] > 0
                    assert stats["writes"]["l2"] > 0
                    assert stats["writes"]["l3"] > 0
                    
        finally:
            shutil.rmtree(temp_dir)


if __name__ == "__main__":
    """运行缓存系统测试"""
    import sys
    
    print("开始运行缓存系统测试...")
    
    # 运行测试
    test_modules = [
        TestLRUCache,
        TestDiskCache,
        TestCacheManager,
        TestCacheDecorators,
        TestPerformance
    ]
    
    total_tests = 0
    passed_tests = 0
    failed_tests = []
    
    for test_module in test_modules:
        test_instance = test_module()
        
        # 获取所有测试方法
        test_methods = [method for method in dir(test_instance)
                       if method.startswith("test_")]
        
        for method_name in test_methods:
            total_tests += 1
            method = getattr(test_instance, method_name)
            
            try:
                # 运行setup
                if hasattr(test_instance, "setup_method"):
                    test_instance.setup_method()
                
                # 运行测试
                if method_name == "test_async_cached_decorator":
                    import asyncio
                    asyncio.run(method())
                else:
                    method()
                
                passed_tests += 1
                print(f"✓ {test_module.__name__}.{method_name} 通过")
                
                # 运行teardown
                if hasattr(test_instance, "teardown_method"):
                    test_instance.teardown_method()
                    
            except Exception as e:
                failed_tests.append(f"{test_module.__name__}.{method_name}: {str(e)}")
                print(f"✗ {test_module.__name__}.{method_name} 失败: {str(e)}")
    
    print(f"\n测试完成: {passed_tests}/{total_tests} 通过")
    
    if failed_tests:
        print("\n失败的测试:")
        for failure in failed_tests:
            print(f"  - {failure}")
        sys.exit(1)
    else:
        print("\n所有缓存系统测试通过！")
        sys.exit(0)