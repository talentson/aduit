#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
版本号验证脚本
检查项目中所有版本号是否一致
"""
import os
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.core.version import VERSION


def check_file_versions():
    """检查所有文件中的版本号"""
    issues = []
    checked_files = []

    # 需要检查的文件和模式
    checks = [
        # (文件路径, 版本模式, 描述)
        ("pyproject.toml", r'version\s*=\s*"([^"]+)"', "pyproject.toml 版本"),
        ("app/main.py", r'version\s*=\s*["\']([^"\']+)["\']', "app/main.py FastAPI版本"),
        ("run_safe.py", r'version\s*=\s*["\']([^"\']+)["\']', "run_safe.py 版本"),
        ("run_minimal.py", r'version\s*=\s*["\']([^"\']+)["\']', "run_minimal.py 版本"),
        ("run_server.py", r'version\s*=\s*["\']([^"\']+)["\']', "run_server.py 版本"),
        ("launcher.py", r'审计工作平台\s+v([^"\']+)', "launcher.py 标题版本"),
        ("DEPLOYMENT_GUIDE.md", r'审计系统\s+v(\d+\.\d+\.\d+)', "部署指南版本"),
    ]

    print(f"期望版本: {VERSION}")
    print("=" * 60)

    for file_path, pattern, desc in checks:
        full_path = PROJECT_ROOT / file_path
        if not full_path.exists():
            issues.append(f"文件不存在: {file_path}")
            continue

        try:
            with open(full_path, 'r', encoding='utf-8') as f:
                content = f.read()

            matches = re.findall(pattern, content)
            if matches:
                file_version = matches[0]
                checked_files.append((desc, file_version))

                if file_version != VERSION:
                    issues.append(f"版本不匹配 - {desc}: {file_version} (期望: {VERSION})")
                else:
                    print(f"[OK] {desc}: {file_version}")
            else:
                issues.append(f"未找到版本号 - {desc}")
        except Exception as e:
            issues.append(f"读取失败 - {desc}: {e}")

    print("=" * 60)

    if issues:
        print("\n发现的问题:")
        for issue in issues:
            print(f"  [X] {issue}")
        return False
    else:
        print(f"\n[OK] 所有版本号一致: {VERSION}")
        return True


if __name__ == "__main__":
    success = check_file_versions()
    sys.exit(0 if success else 1)
