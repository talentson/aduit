# DEPRECATED: 已归档,使用方案:已被 pytest tests/ 替代
# 生成于: 2026-06-05T14:40:06.751011

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Quick verification of Phase 1 optimizations"""

import sys
from pathlib import Path

# Windows encoding fix
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

def test_imports():
    """Test if all modules can be imported"""
    print("=" * 60)
    print("Testing Phase 1 Optimizations")
    print("=" * 60)
    print()

    tests = []

    # Test async repository
    try:
        from app.database.async_repository import BaseRepository, QueryBuilder
        tests.append(("Async Repository", True))
    except Exception as e:
        tests.append(("Async Repository", False, str(e)))

    # Test cache
    try:
        from app.core.cache import cache_manager, cached, MultiLevelCache
        tests.append(("Cache System", True))
    except Exception as e:
        tests.append(("Cache System", False, str(e)))

    # Test RBAC
    try:
        from app.core.rbac import Permission, Role, rbac_manager
        tests.append(("RBAC System", True))
    except Exception as e:
        tests.append(("RBAC System", False, str(e)))

    # Test crypto
    try:
        from app.core.crypto import CryptoManager
        tests.append(("Crypto System", True))
    except Exception as e:
        tests.append(("Crypto System", False, str(e)))

    # Test security audit
    try:
        from app.core.security_audit import security_audit_logger
        tests.append(("Security Audit", True))
    except Exception as e:
        tests.append(("Security Audit", False, str(e)))

    # Print results
    print("Import Tests:")
    print("-" * 60)
    all_passed = True
    for test in tests:
        name = test[0]
        passed = test[1]
        status = "[OK]" if passed else "[FAIL]"
        print(f"{status} - {name}")
        if len(test) > 2:
            print(f"        Error: {test[2]}")
        all_passed = all_passed and passed

    print()
    print("=" * 60)

    if all_passed:
        print("All imports successful! Phase 1 is ready.")
        return 0
    else:
        print("Some imports failed. Check errors above.")
        return 1

if __name__ == "__main__":
    sys.exit(test_imports())
