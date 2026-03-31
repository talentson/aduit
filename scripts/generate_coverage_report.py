#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
代码覆盖率报告生成脚本
"""
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def run_coverage():
    """运行测试并生成覆盖率报告"""
    print("=" * 60)
    print("代码覆盖率报告生成")
    print("=" * 60)

    # 安装 pytest-cov（如果未安装）
    try:
        import pytest_cov
        print("[OK] pytest-cov 已安装")
    except ImportError:
        print("[INFO] 正在安装 pytest-cov...")
        subprocess.run([sys.executable, "-m", "pip", "install", "pytest-cov", "-q"], check=True)

    # 运行测试并生成报告
    cmd = [
        sys.executable, "-m", "pytest",
        "tests/",
        "-v",
        "--cov=app",
        "--cov-report=html:reports/coverage_html",
        "--cov-report=xml:reports/coverage.xml",
        "--cov-report=term-missing",
        "--cov-fail-under=60",  # 最低覆盖率要求
    ]

    print("\n[INFO] 正在运行测试...")
    print(f"[CMD] {' '.join(cmd)}\n")

    result = subprocess.run(cmd, cwd=PROJECT_ROOT)

    if result.returncode == 0:
        print("\n" + "=" * 60)
        print("[OK] 测试通过，覆盖率达标")
        print("=" * 60)
        print(f"\n报告位置:")
        print(f"  - HTML报告: {PROJECT_ROOT / 'reports' / 'coverage_html' / 'index.html'}")
        print(f"  - XML报告: {PROJECT_ROOT / 'reports' / 'coverage.xml'}")
    else:
        print("\n" + "=" * 60)
        print("[WARNING] 测试失败或覆盖率未达标")
        print("=" * 60)

    return result.returncode


if __name__ == "__main__":
    sys.exit(run_coverage())
