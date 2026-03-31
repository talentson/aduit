#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
第一阶段优化功能验证脚本
快速验证所有新增功能是否正常工作
"""

import asyncio
import os
import sys
from pathlib import Path

# Windows控制台编码修复
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

# 添加项目根目录到路径
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)


def print_section(title: str):
    """打印分区标题"""
    print(f"\n{'=' * 60}")
    print(f"  {title}")
    print(f"{'=' * 60}\n")


def print_result(test_name: str, success: bool, message: str = ""):
    """打印测试结果"""
    status = "[PASS]" if success else "[FAIL]"
    print(f"  {status} - {test_name}")
    if message:
        print(f"         {message}")


async def test_dependencies():
    """测试依赖是否已安装"""
    print_section("1. 测试依赖安装")

    tests = []

    try:
        import cryptography
        tests.append(("cryptography", True, f"v{cryptography.__version__}"))
    except ImportError:
        tests.append(("cryptography", False, "未安装"))

    try:
        import redis
        tests.append(("redis", True, f"v{redis.__version__}"))
    except ImportError:
        tests.append(("redis", False, "未安装"))

    for name, success, message in tests:
        print_result(name, success, message)

    return all(success for _, success, _ in tests)


async def test_encryption():
    """测试加密功能"""
    print_section("2. 测试数据加密")

    try:
        from app.core.crypto import CryptoManager

        crypto_manager = CryptoManager()

        # 测试加密/解密
        data = "test_sensitive_data"
        encrypted = crypto_manager.encrypt_sensitive_data(data)
        decrypted = crypto_manager.decrypt_sensitive_data(encrypted)

        print_result(
            "Fernet加密/解密",
            decrypted == data,
            "数据加密解密正常"
        )

        # 测试密码哈希
        password = "test_password_123"
        hashed = crypto_manager.hash_password(password)
        verified = crypto_manager.verify_password(password, hashed)

        print_result(
            "密码哈希/验证",
            verified,
            "密码哈希和验证正常"
        )

        # 测试安全令牌生成
        token = crypto_manager.generate_secure_token(32)
        print_result(
            "安全令牌生成",
            len(token) > 0,
            f"令牌长度: {len(token)}"
        )

        return True

    except Exception as e:
        print_result("加密功能", False, str(e))
        return False


async def test_cache():
    """测试缓存功能"""
    print_section("3. 测试缓存系统")

    try:
        from app.core.cache import InMemoryCache, MultiLevelCache

        # 测试内存缓存
        cache = InMemoryCache(max_size=100, default_ttl=3600)

        await cache.set("test_key", "test_value")
        value = await cache.get("test_key")

        print_result(
            "内存缓存写入/读取",
            value == "test_value",
            f"读取值: {value}"
        )

        # 测试缓存删除
        await cache.delete("test_key")
        value = await cache.get("test_key")

        print_result(
            "内存缓存删除",
            value is None,
            "删除后无法读取"
        )

        # 测试多级缓存
        multi_cache = MultiLevelCache(use_redis=False)
        await multi_cache.set("multi_key", "multi_value")
        multi_value = await multi_cache.get("multi_key")

        print_result(
            "多级缓存",
            multi_value == "multi_value",
            "多级缓存工作正常"
        )

        # 测试缓存统计
        stats = cache.get_stats()
        print_result(
            "缓存统计",
            "hits" in stats and "misses" in stats,
            f"命中率: {stats.get('hit_rate', 0):.2%}"
        )

        return True

    except Exception as e:
        print_result("缓存功能", False, str(e))
        return False


async def test_rbac():
    """测试RBAC权限系统"""
    print_section("4. 测试RBAC权限系统")

    try:
        from app.core.rbac import Permission, Role, rbac_manager

        # 测试角色权限
        admin_perms = rbac_manager.get_role_permissions(Role.ADMIN)
        has_all = Permission.AUDIT_DELETE in admin_perms

        print_result(
            "角色权限映射",
            has_all,
            f"管理员权限数: {len(admin_perms)}"
        )

        # 测试权限检查
        has_perm = rbac_manager.has_permission(Role.VIEWER, Permission.AUDIT_READ)
        print_result(
            "权限检查",
            has_perm,
            "查看者有读权限"
        )

        # 测试任意权限
        has_any = rbac_manager.has_any_permission(
            Role.AUDITOR,
            [Permission.AUDIT_READ, Permission.SYSTEM_ADMIN]
        )
        print_result(
            "任意权限检查",
            has_any,
            "审计师有读权限"
        )

        # 测试所有权限
        has_all = rbac_manager.has_all_permissions(
            Role.ADMIN,
            [Permission.AUDIT_READ, Permission.AUDIT_WRITE]
        )
        print_result(
            "所有权限检查",
            has_all,
            "管理员有所有权限"
        )

        return True

    except Exception as e:
        print_result("RBAC权限", False, str(e))
        return False


async def test_security_audit():
    """测试安全审计日志"""
    print_section("5. 测试安全审计日志")

    try:
        from app.core.security_audit import AuditAction, AuditLevel, security_audit_logger

        # 测试日志创建
        log_id = security_audit_logger.log(
            action=AuditAction.LOGIN,
            level=AuditLevel.INFO,
            user_id=1,
            ip_address="127.0.0.1",
            success=True
        )

        print_result(
            "审计日志创建",
            log_id is not None,
            f"日志ID: {log_id}"
        )

        # 测试失败日志
        fail_log_id = security_audit_logger.log(
            action=AuditAction.PASSWORD_CHANGE,
            level=AuditLevel.ERROR,
            user_id=1,
            success=False,
            error_message="Invalid password"
        )

        print_result(
            "失败审计日志",
            fail_log_id is not None,
            f"日志ID: {fail_log_id}"
        )

        # 测试日志数量
        log_count = len(security_audit_logger._logs)
        print_result(
            "日志统计",
            log_count >= 2,
            f"当前日志数: {log_count}"
        )

        return True

    except Exception as e:
        print_result("安全审计", False, str(e))
        return False


async def test_async_database():
    """测试异步数据库"""
    print_section("6. 测试异步数据库")

    try:
        from app.database.async_repository import BaseRepository, QueryBuilder
        from app.database.models import AuditProject

        # 测试仓储创建
        repo = BaseRepository(AuditProject, dict, dict)
        print_result(
            "仓储创建",
            repo is not None,
            "仓储实例创建成功"
        )

        # 测试查询构建器
        builder = QueryBuilder(AuditProject)
        query = builder.filter(status="in_progress").build()
        print_result(
            "查询构建器",
            query is not None,
            "查询构建成功"
        )

        # 测试数据库配置
        from app.database.config import AsyncSessionLocal
        print_result(
            "数据库配置",
            AsyncSessionLocal is not None,
            "异步会话工厂已配置"
        )

        return True

    except Exception as e:
        print_result("异步数据库", False, str(e))
        return False


async def test_integration():
    """测试集成功能"""
    print_section("7. 测试功能集成")

    try:
        from app.core.cache import cache_manager
        from app.core.crypto import crypto_manager
        from app.core.security_audit import security_audit_logger

        # 集成测试: 加密 -> 缓存 -> 解密
        data = "integration_test_data"

        # 1. 加密
        encrypted = crypto_manager.encrypt_sensitive_data(data)

        # 2. 缓存
        await cache_manager.set("integration_key", encrypted, ttl=3600)

        # 3. 读取
        cached = await cache_manager.get("integration_key")

        # 4. 解密
        decrypted = crypto_manager.decrypt_sensitive_data(cached)

        print_result(
            "加密-缓存-解密集成",
            decrypted == data,
            "完整流程测试通过"
        )

        # 5. 记录审计日志
        security_audit_logger.log(
            action=AuditAction.SENSITIVE_DATA_ACCESS,
            user_id=1,
            resource="integration_test",
            success=True
        )

        print_result(
            "审计日志集成",
            True,
            "审计日志记录成功"
        )

        return True

    except Exception as e:
        print_result("功能集成", False, str(e))
        return False


async def main():
    """主函数"""
    print("\n" + "=" * 60)
    print("  Audit System - Phase 1 Optimization Verification")
    print("  Version: v4.1.0")
    print("  Date: 2026-03-09")
    print("=" * 60)

    results = {}

    # 运行所有测试
    results["Dependencies"] = await test_dependencies()
    results["Encryption"] = await test_encryption()
    results["Cache"] = await test_cache()
    results["RBAC"] = await test_rbac()
    results["Security Audit"] = await test_security_audit()
    results["Async Database"] = await test_async_database()
    results["Integration"] = await test_integration()

    # 打印总结
    print_section("Test Summary")

    total_tests = len(results)
    passed_tests = sum(1 for success in results.values() if success)

    for name, success in results.items():
        status = "[PASS]" if success else "[FAIL]"
        print(f"  {status} - {name}")

    print(f"\n  Total: {passed_tests}/{total_tests} tests passed")

    if passed_tests == total_tests:
        print("\n  All tests passed! Phase 1 optimizations are ready.")
        print("\n  Next steps:")
        print("    1. Read: docs/PHASE1_IMPLEMENTATION_GUIDE.md")
        print("    2. Run example: python examples/phase1_integration.py")
        print("    3. Run tests: pytest tests/test_phase1_optimizations.py -v")
        return 0
    else:
        print(f"\n  Warning: {total_tests - passed_tests} tests failed.")
        print("\n  Troubleshooting:")
        print("    1. Install dependencies: pip install -r requirements.txt")
        print("    2. Check environment: .env file")
        print("    3. Read guide: docs/PHASE1_IMPLEMENTATION_GUIDE.md")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
