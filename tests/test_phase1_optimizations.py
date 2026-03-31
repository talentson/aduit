"""
第一阶段优化功能测试
测试异步数据库、Redis缓存、RBAC权限、数据加密和安全审计功能
"""

import asyncio
import pytest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, Mock, patch

from app.core.cache import InMemoryCache, MultiLevelCache, cache_manager
from app.core.crypto import (
    AesEncryption,
    CryptoManager,
    FernetEncryption,
    PasswordHasher,
    RsaEncryption,
)
from app.core.rbac import Permission, Role, require_permission, rbac_manager
from app.core.security_audit import AuditAction, AuditLevel, security_audit_logger


# ============================================
# 1. 异步数据库测试
# ============================================

class TestAsyncDatabase:
    """异步数据库操作测试"""

    @pytest.mark.asyncio
    async def test_repository_create(self):
        """测试仓储创建记录"""
        from app.database.async_repository import BaseRepository
        from app.database.models import AuditProject

        repo = BaseRepository(AuditProject, dict, dict)

        # Mock数据库会话
        db = AsyncMock()
        db.add = Mock()
        db.commit = AsyncMock()
        db.refresh = AsyncMock()

        # 创建记录
        obj_in = {
            "name": "测试项目",
            "description": "测试描述",
            "authority": "测试机关",
            "target": "测试对象",
            "created_by": 1,
        }

        result = await repo.create(db, obj_in=obj_in)

        assert db.add.called
        assert db.commit.called

    @pytest.mark.asyncio
    async def test_query_builder(self):
        """测试查询构建器"""
        from app.database.async_repository import QueryBuilder
        from app.database.models import AuditProject

        builder = QueryBuilder(AuditProject)

        # 构建查询
        query = builder.filter(
            status="in_progress"
        ).filter_in(
            "id", [1, 2, 3]
        ).sort(
            "created_at", desc=True
        ).build()

        assert query is not None


# ============================================
# 2. Redis缓存测试
# ============================================

class TestCache:
    """缓存系统测试"""

    @pytest.mark.asyncio
    async def test_memory_cache(self):
        """测试内存缓存"""
        cache = InMemoryCache(max_size=100, default_ttl=3600)

        # 测试设置和获取
        await cache.set("key1", "value1")
        value = await cache.get("key1")
        assert value == "value1"

        # 测试不存在的key
        value = await cache.get("nonexistent")
        assert value is None

        # 测试删除
        await cache.delete("key1")
        value = await cache.get("key1")
        assert value is None

    @pytest.mark.asyncio
    async def test_memory_cache_ttl(self):
        """测试缓存过期"""
        cache = InMemoryCache(max_size=100, default_ttl=1)

        await cache.set("key1", "value1", ttl=1)
        value = await cache.get("key1")
        assert value == "value1"

        # 等待过期
        await asyncio.sleep(1.1)
        value = await cache.get("key1")
        assert value is None

    @pytest.mark.asyncio
    async def test_memory_cache_stats(self):
        """测试缓存统计"""
        cache = InMemoryCache(max_size=100)

        await cache.set("key1", "value1")
        await cache.get("key1")
        await cache.get("key2")  # miss

        stats = cache.get_stats()
        assert stats["hits"] == 1
        assert stats["misses"] == 1
        assert stats["size"] == 1

    @pytest.mark.asyncio
    async def test_multi_level_cache(self):
        """测试多级缓存"""
        cache = MultiLevelCache(use_redis=False)

        # 设置缓存
        await cache.set("key1", "value1", ttl=3600)

        # 获取缓存
        value = await cache.get("key1")
        assert value == "value1"

        # 批量操作
        await cache.set_many({"key2": "value2", "key3": "value3"})
        results = await cache.get_many(["key2", "key3"])
        assert len(results) == 2

    @pytest.mark.asyncio
    async def test_cache_clear_pattern(self):
        """测试按模式清除缓存"""
        cache = MultiLevelCache(use_redis=False)

        await cache.set("audit:rules:1", "rule1")
        await cache.set("audit:rules:2", "rule2")
        await cache.set("user:1", "user1")

        await cache.clear(pattern="audit:rules:")

        value1 = await cache.get("audit:rules:1")
        value2 = await cache.get("user:1")

        assert value1 is None
        assert value2 is not None


# ============================================
# 3. RBAC权限测试
# ============================================

class TestRBAC:
    """RBAC权限系统测试"""

    def test_role_permissions(self):
        """测试角色权限映射"""
        # 管理员应该有所有权限
        admin_perms = rbac_manager.get_role_permissions(Role.ADMIN)
        assert Permission.AUDIT_DELETE in admin_perms
        assert Permission.SYSTEM_ADMIN in admin_perms

        # 查看者应该只有读权限
        viewer_perms = rbac_manager.get_role_permissions(Role.VIEWER)
        assert Permission.AUDIT_READ in viewer_perms
        assert Permission.AUDIT_DELETE not in viewer_perms

    def test_has_permission(self):
        """测试权限检查"""
        # 管理员有删除权限
        assert rbac_manager.has_permission(Role.ADMIN, Permission.AUDIT_DELETE)

        # 查看者没有删除权限
        assert not rbac_manager.has_permission(Role.VIEWER, Permission.AUDIT_DELETE)

    def test_has_any_permission(self):
        """测试任意权限检查"""
        # 审计师有读或写权限
        assert rbac_manager.has_any_permission(
            Role.AUDITOR,
            [Permission.AUDIT_READ, Permission.AUDIT_DELETE]
        )

        # 查看者没有写或删除权限
        assert not rbac_manager.has_any_permission(
            Role.VIEWER,
            [Permission.AUDIT_WRITE, Permission.AUDIT_DELETE]
        )

    def test_has_all_permissions(self):
        """测试所有权限检查"""
        # 管理员有所有权限
        assert rbac_manager.has_all_permissions(
            Role.ADMIN,
            [Permission.AUDIT_READ, Permission.AUDIT_WRITE, Permission.AUDIT_DELETE]
        )

        # 审计师没有所有权限
        assert not rbac_manager.has_all_permissions(
            Role.AUDITOR,
            [Permission.AUDIT_READ, Permission.SYSTEM_ADMIN]
        )


# ============================================
# 4. 数据加密测试
# ============================================

class TestEncryption:
    """数据加密测试"""

    def test_aes_encryption(self):
        """测试AES加密"""
        aes = AesEncryption()

        # 加密
        plaintext = "这是一条敏感信息"
        encrypted = aes.encrypt(plaintext)
        assert "ciphertext" in encrypted
        assert "nonce" in encrypted
        assert "tag" in encrypted

        # 解密
        decrypted = aes.decrypt(encrypted)
        assert decrypted.decode("utf-8") == plaintext

    def test_rsa_encryption(self):
        """测试RSA加密"""
        rsa = RsaEncryption()

        # 加密
        plaintext = "短消息"
        encrypted = rsa.encrypt(plaintext)
        assert encrypted != plaintext

        # 解密
        decrypted = rsa.decrypt(encrypted)
        assert decrypted.decode("utf-8") == plaintext

    def test_rsa_signature(self):
        """测试RSA签名"""
        rsa = RsaEncryption()

        # 签名
        data = "重要数据"
        signature = rsa.sign(data)
        assert signature

        # 验证签名
        is_valid = rsa.verify(data, signature)
        assert is_valid

        # 错误数据验证失败
        is_valid = rsa.verify("错误数据", signature)
        assert not is_valid

    def test_fernet_encryption(self):
        """测试Fernet加密"""
        fernet = FernetEncryption()

        # 加密
        plaintext = "Fernet加密测试"
        encrypted = fernet.encrypt(plaintext)
        assert encrypted != plaintext

        # 解密
        decrypted = fernet.decrypt(encrypted)
        assert decrypted.decode("utf-8") == plaintext

    def test_password_hasher(self):
        """测试密码哈希"""
        hasher = PasswordHasher()

        password = "user_password_123"

        # 哈希密码
        hashed = hasher.hash(password)
        assert hashed != password
        assert len(hashed) == 60  # bcrypt hash length

        # 验证正确密码
        assert hasher.verify(password, hashed)

        # 验证错误密码
        assert not hasher.verify("wrong_password", hashed)

    def test_crypto_manager(self):
        """测试加密管理器"""
        manager = CryptoManager()

        # 加密敏感数据
        sensitive_data = "api_key_123456"
        encrypted = manager.encrypt_sensitive_data(sensitive_data)
        assert encrypted != sensitive_data

        # 解密数据
        decrypted = manager.decrypt_sensitive_data(encrypted)
        assert decrypted == sensitive_data

        # 密码哈希
        password = "secure_password"
        hashed = manager.hash_password(password)
        assert hashed != password

        # 验证密码
        assert manager.verify_password(password, hashed)
        assert not manager.verify_password("wrong", hashed)


# ============================================
# 5. 安全审计日志测试
# ============================================

class TestSecurityAudit:
    """安全审计日志测试"""

    def test_log_creation(self):
        """测试日志创建"""
        log_id = security_audit_logger.log(
            action=AuditAction.LOGIN,
            level=AuditLevel.INFO,
            user_id=1,
            ip_address="192.168.1.100",
            user_agent="Mozilla/5.0",
            success=True,
        )

        assert log_id is not None
        assert len(log_id) > 0

    def test_log_with_failure(self):
        """测试失败日志"""
        log_id = security_audit_logger.log(
            action=AuditAction.PASSWORD_CHANGE,
            level=AuditLevel.ERROR,
            user_id=1,
            success=False,
            error_message="Invalid old password",
        )

        assert log_id is not None

    def test_log_count(self):
        """测试日志数量"""
        initial_count = len(security_audit_logger._logs)

        # 添加3条日志
        for i in range(3):
            security_audit_logger.log(
                action=AuditAction.USER_UPDATE,
                level=AuditLevel.INFO,
                user_id=i + 1,
                success=True,
            )

        assert len(security_audit_logger._logs) == initial_count + 3


# ============================================
# 6. 集成测试
# ============================================

class TestIntegration:
    """集成测试"""

    @pytest.mark.asyncio
    async def test_full_workflow(self):
        """测试完整工作流程"""
        # 1. 加密敏感数据
        manager = CryptoManager()
        api_key = "sk-test-key-12345"
        encrypted_key = manager.encrypt_sensitive_data(api_key)

        # 2. 存储到缓存
        await cache_manager.set("user:1:api_key", encrypted_key, ttl=3600)

        # 3. 从缓存读取
        cached_value = await cache_manager.get("user:1:api_key")
        assert cached_value == encrypted_key

        # 4. 解密数据
        decrypted_key = manager.decrypt_sensitive_data(cached_value)
        assert decrypted_key == api_key

        # 5. 记录审计日志
        log_id = security_audit_logger.log(
            action=AuditAction.SENSITIVE_DATA_ACCESS,
            level=AuditLevel.WARNING,
            user_id=1,
            resource="api_key",
            details={"encrypted": True},
            success=True,
        )

        assert log_id is not None


# ============================================
# 性能测试
# ============================================

class TestPerformance:
    """性能测试"""

    @pytest.mark.asyncio
    async def test_cache_performance(self):
        """测试缓存性能"""
        cache = InMemoryCache(max_size=10000)

        import time

        # 写入性能
        start = time.time()
        for i in range(1000):
            await cache.set(f"key{i}", f"value{i}")
        write_time = time.time() - start
        print(f"Cache write (1000 items): {write_time:.4f}s")

        # 读取性能
        start = time.time()
        for i in range(1000):
            await cache.get(f"key{i}")
        read_time = time.time() - start
        print(f"Cache read (1000 items): {read_time:.4f}s")

        # 批量读取性能
        start = time.time()
        keys = [f"key{i}" for i in range(100)]
        await cache.get_many(keys)
        batch_read_time = time.time() - start
        print(f"Cache batch read (100 items): {batch_read_time:.4f}s")

    @pytest.mark.asyncio
    async def test_encryption_performance(self):
        """测试加密性能"""
        import time

        manager = CryptoManager()
        data = "sensitive_data_12345" * 100  # ~1.8KB

        # 加密性能
        start = time.time()
        for i in range(100):
            manager.encrypt_sensitive_data(data)
        encrypt_time = time.time() - start
        print(f"Encryption (100 items): {encrypt_time:.4f}s")

        # 解密性能
        encrypted = manager.encrypt_sensitive_data(data)
        start = time.time()
        for i in range(100):
            manager.decrypt_sensitive_data(encrypted)
        decrypt_time = time.time() - start
        print(f"Decryption (100 items): {decrypt_time:.4f}s")


# 运行测试
if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
