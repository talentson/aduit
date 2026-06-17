#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Audit AI System - 一键本地启动脚本 (轻量版)
"""

import os
import sys
import subprocess

PROJECT_ROOT = r"E:\audit"

def check_python():
    print("  [1] 检查Python版本 ... ", end="", flush=True)
    v = sys.version_info
    if v.major >= 3 and v.minor >= 12:
        print("OK (Python %d.%d.%d)" % (v.major, v.minor, v.micro))
        return True
    print("FAIL (需要3.12+, 当前%d.%d)" % (v.major, v.minor))
    return False

def ensure_directories():
    print("  [2] 创建目录 ... ", end="", flush=True)
    for d in ["data", "uploads", "outputs", "logs", "data/faiss_index"]:
        os.makedirs(os.path.join(PROJECT_ROOT, d), exist_ok=True)
    print("OK")
    return True

def check_deps():
    print("  [3] 检查依赖 ... ", end="", flush=True)
    missing = []
    for mod in ["fastapi", "sqlalchemy", "faiss", "jieba", "loguru", "httpx", "pydantic", "numpy"]:
        try:
            __import__(mod)
        except ImportError:
            missing.append(mod)
    if missing:
        print("FAIL (缺少: %s)" % ", ".join(missing))
        return False
    print("OK")
    return True

def check_env():
    print("  [4] 检查配置 ... ", end="", flush=True)
    if os.path.exists(os.path.join(PROJECT_ROOT, ".env")):
        print("OK (.env)")
        return True
    if os.path.exists(os.path.join(PROJECT_ROOT, ".env.light")):
        print("OK (.env.light)")
        return True
    print("FAIL (缺少 .env 或 .env.light)")
    return False

def check_syntax():
    print("  [5] 语法检查 ... ", end="", flush=True)
    core_files = [
        "app/core/error_handling.py",
        "app/core/settings.py",
        "app/services/vector_index.py",
        "app/services/hybrid_search.py",
        "app/services/llm/providers/openai.py",
        "app/services/llm/providers/base.py",
        "app/services/llm/manager.py",
        "app/services/ai_cache.py",
        "app/services/knowledge/crud.py",
        "app/database/models_pkg/core.py",
    ]
    errors = []
    for f in core_files:
        full = os.path.join(PROJECT_ROOT, f)
        r = subprocess.run([sys.executable, "-m", "py_compile", full],
                          capture_output=True, text=True)
        if r.returncode != 0:
            err = r.stderr.strip().split("\n")[-1] if r.stderr else "unknown"
            errors.append(os.path.basename(f) + ": " + err[:60])
    if errors:
        print("FAIL (%d个错误)" % len(errors))
        for e in errors:
            print("    - " + e)
        return False
    print("OK (%d个文件)" % len(core_files))
    return True

def quick_test():
    print("  [6] 功能测试 ... ", end="", flush=True)
    try:
        env = os.environ.copy()
        env["ENV"] = "development"
        env["PYTHONPATH"] = PROJECT_ROOT
        result = subprocess.run(
            [sys.executable, "-c",
             "from app.core.settings import Settings; print('OK')"],
            capture_output=True, text=True, timeout=15,
            cwd=PROJECT_ROOT, env=env
        )
        if result.returncode == 0:
            print("OK")
            return True
        print("FAIL: " + result.stderr[:100].strip())
        return False
    except Exception as e:
        print("FAIL: " + str(e)[:80])
        return False

def main():
    print("=" * 60)
    print("  Audit AI System - 本地环境检查")
    print("=" * 60)

    checks = [
        ("Python版本", check_python),
        ("目录结构", ensure_directories),
        ("核心依赖", check_deps),
        ("环境配置", check_env),
        ("语法检查", check_syntax),
        ("功能测试", quick_test),
    ]

    passed = 0
    for name, func in checks:
        if func():
            passed += 1

    print()
    print("-" * 60)
    ratio = int(passed * 100 / len(checks))
    bar = "#" * int(ratio / 100 * 30) + "-" * (30 - int(ratio * 30 // 100))
    print("  进度: [%s] %d%%" % (bar, ratio))
    print("  通过: %d/%d" % (passed, len(checks)))

    if passed >= 5:
        print()
        print("  [OK] 系统检查通过，可以启动服务!")
        print("  命令: cd E:\\audit && python -m uvicorn app.main:app --host 0.0.0.0 --port 4080 --reload")
    else:
        print()
        print("  [WARN] 存在问题，请修复后再启动")
    print("-" * 60)
    return 0 if passed >= 5 else 1

if __name__ == "__main__":
    sys.exit(main())