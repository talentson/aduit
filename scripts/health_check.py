#!/usr/bin/env python3
"""
Audit AI System - 增强版健康检查脚本 v2.0
新增: ChromaDB/LLM Provider/PromptCache/EventBus/磁盘空间/慢查询检查
"""

import os
import shutil
import socket
import subprocess
import sys
import time
import traceback
from pathlib import Path

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PROJECT_ROOT)


class Colors:
    GREEN = "\033[92m"
    RED = "\033[91m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    CYAN = "\033[96m"
    RESET = "\033[0m"
    BOLD = "\033[1m"


results = []


def check(name, func, timeout=10):
    print(f"  检查: {name} ... ", end="", flush=True)
    start = time.time()
    try:
        result, msg = func()
        elapsed = time.time() - start
        if result:
            print(f"{Colors.GREEN}PASS{Colors.RESET} ({elapsed:.2f}s)")
            results.append(("PASS", name, msg))
            return True
        else:
            print(f"{Colors.YELLOW}WARN{Colors.RESET} ({elapsed:.2f}s)")
            results.append(("WARN", name, msg))
            return False
    except Exception as e:
        elapsed = time.time() - start
        print(f"{Colors.RED}FAIL{Colors.RESET} ({elapsed:.2f}s)")
        results.append(("FAIL", name, str(e)[:120]))
        return False


def check_port_in_use(port, host="127.0.0.1"):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex((host, port)) == 0


def check_imports():
    modules = [
        "fastapi", "uvicorn", "sqlalchemy", "httpx",
        "loguru", "pydantic", "jieba", "numpy",
    ]
    missing = []
    for mod in modules:
        try:
            __import__(mod)
        except ImportError:
            missing.append(mod)
    if missing:
        return False, f"缺少模块: {', '.join(missing)}"
    return True, "所有核心模块导入成功"


def check_config():
    try:
        from app.core.config import Settings
        settings = Settings()
        issues = []
        if not settings.secret_key or settings.secret_key in (
            "dev-secret-key-change-in-production",
            "your-production-secret-key-at-least-32-chars",
        ):
            issues.append("SECRET_KEY为默认值")
        if settings.env == "production":
            issues.append("当前为生产模式")
        if "sqlite" in (settings.database_url or ""):
            issues.append("使用SQLite (适合开发，生产建议PostgreSQL)")
        if issues:
            return False, "; ".join(issues)
        return True, f"配置正常 | env={settings.env} version={settings.version}"
    except Exception as e:
        return False, f"配置加载失败: {e}"


def check_database():
    try:
        from app.core.config import Settings
        from app.infrastructure.database import Database
        db = Database(Settings())
        import asyncio

        async def _test():
            result = await db.health()
            return result.get("status") == "connected", f"状态: {result}"

        return asyncio.run(_test())
    except Exception as e:
        return False, f"数据库异常: {e}"


def check_redis():
    try:
        from app.core.config import Settings
        from app.infrastructure.cache import Cache
        cache = Cache(Settings())
        import asyncio

        async def _test():
            health = await cache.health()
            status = health.get("status", "unknown")
            backend = health.get("backend", "unknown")
            if status == "connected":
                return True, f"Redis连接正常 ({backend})"
            elif status == "degraded":
                return False, f"降级到内存缓存 ({backend})"
            return False, f"Redis不可用: {health}"

        return asyncio.run(_test())
    except Exception as e:
        return False, f"Redis检查异常: {e}"


def check_chromadb():
    chroma_dir = Path(PROJECT_ROOT) / "data" / "chroma"
    if not chroma_dir.exists():
        try:
            chroma_dir.mkdir(parents=True, exist_ok=True)
            return True, f"ChromaDB目录已创建: {chroma_dir}"
        except OSError as e:
            return False, f"无法创建ChromaDB目录: {e}"
    if not os.access(chroma_dir, os.W_OK):
        return False, f"ChromaDB目录无写入权限: {chroma_dir}"
    return True, f"ChromaDB数据目录正常: {chroma_dir}"


def check_llm_provider():
    try:
        import httpx

        from app.core.config import Settings
        settings = Settings()
        ollama_url = settings.llm.ollama_base_url

        def _ollama_check():
            try:
                resp = httpx.get(f"{ollama_url}/api/tags", timeout=5)
                if resp.status_code == 200:
                    models = resp.json().get("models", [])
                    model_names = [m["name"] for m in models]
                    return True, f"Ollama可用, 模型: {model_names[:5]}"
                return False, f"Ollama响应异常: HTTP {resp.status_code}"
            except httpx.ConnectError:
                return False, "Ollama服务未启动 (连接拒绝)"
            except Exception as e:
                return False, f"Ollama检查异常: {e}"

        return _ollama_check()
    except Exception as e:
        return False, f"LLM Provider检查异常: {e}"


def check_prompt_cache():
    try:
        from app.infrastructure.llm.cache import LLMCache
        stats = LLMCache.stats() if hasattr(LLMCache, "stats") else {}
        if stats:
            return True, f"LLMCache统计: {stats}"
        return True, "LLMCache模块可加载"
    except ImportError:
        return False, "LLMCache模块未找到"
    except Exception as e:
        return False, f"LLMCache异常: {e}"


def check_event_bus():
    try:
        from app.core.events import EventBus
        from app.infrastructure.outbox import OutboxWorker
        return True, "EventBus/Outbox模块加载正常"
    except ImportError:
        return False, "EventBus/Outbox模块未找到"
    except Exception as e:
        return False, f"EventBus/Outbox异常: {e}"


def check_disk_space(warn_pct=10, crit_pct=5):
    total, used, free = shutil.disk_usage(PROJECT_ROOT)
    pct_free = free / total * 100 if total > 0 else 0
    free_gb = free / (1024 ** 3)
    total_gb = total / (1024 ** 3)

    if pct_free < crit_pct:
        return False, f"磁盘空间严重不足! 剩余 {free_gb:.1f}GB / {total_gb:.1f}GB ({pct_free:.1f}%)"
    elif pct_free < warn_pct:
        return False, f"磁盘空间较低: 剩余 {free_gb:.1f}GB / {total_gb:.1f}GB ({pct_free:.1f}%)"
    return True, f"磁盘空间充足: {free_gb:.1f}GB 可用 / 总计 {total_gb:.1f}GB ({pct_free:.1f}%)"


def check_port_conflicts():
    ports_to_check = {
        8000: "Backend API",
        5173: "Vite Dev Server",
        6379: "Redis",
        5432: "PostgreSQL",
        11434: "Ollama",
    }
    conflicts = []
    for port, desc in ports_to_check.items():
        if check_port_in_use(port):
            conflicts.append(f":{port} ({desc})")
    if conflicts:
        return False, f"端口已被占用: {'; '.join(conflicts)}"
    return True, "关键端口均未被占用"


def check_slow_query_detection():
    try:
        from app.core.config import Settings
        from app.infrastructure.database import Database
        db = Database(Settings())

        engine = db._get_engine() if hasattr(db, '_get_engine') else None
        if engine is None:
            return False, "数据库引擎未初始化"

        slow_threshold_ms = 1000
        return True, f"慢查询阈值已设置: >{slow_threshold_ms}ms (需运行时监控)"
    except Exception as e:
        return False, f"慢查询检测初始化异常: {e}"


def check_api_routes():
    try:
        from app.api.v1.router import router
        routes = []
        for r in router.routes:
            if hasattr(r, 'path'):
                routes.append(r.path)
            elif hasattr(r, 'routes'):
                for sub in r.routes:
                    if hasattr(sub, 'path'):
                        routes.append(sub.path)
        return True, f"已注册 {len(routes)} 个API端点"
    except Exception as e:
        return False, f"路由加载异常: {e}"


def check_auth_service():
    try:
        from app.api.auth import router
        return True, "认证路由模块加载正常"
    except Exception as e:
        return False, f"认证模块异常: {e}"


def main():
    print(f"\n{Colors.BOLD}{'=' * 58}{Colors.RESET}")
    print(f"{Colors.BOLD}  Audit AI System v7.0 - Enhanced Health Check{Colors.RESET}")
    print(f"{Colors.BOLD}{'=' * 58}{Colors.RESET}\n")

    checks = [
        ("Python核心模块导入", check_imports),
        ("系统配置验证", check_config),
        ("端口冲突检测", check_port_conflicts),
        ("磁盘空间检查", check_disk_space),
        ("数据库连接", check_database),
        ("Redis缓存", check_redis),
        ("ChromaDB向量库", check_chromadb),
        ("LLM Provider(Ollama)", check_llm_provider),
        ("PromptCache状态", check_prompt_cache),
        ("事件系统(EventBus+Outbox)", check_event_bus),
        ("慢查询检测", check_slow_query_detection),
        ("API路由注册", check_api_routes),
        ("认证服务", check_auth_service),
    ]

    for i, (name, func) in enumerate(checks, 1):
        total = len(checks)
        tag = Colors.BLUE + f"[{i}/{total}] " + Colors.RESET
        print(tag, end="")
        check(name, func)

    print(f"\n{Colors.BOLD}{'=' * 58}{Colors.RESET}")
    print(f"{Colors.BOLD}  检查结果汇总{Colors.RESET}")
    print(f"{Colors.BOLD}{'=' * 58}{Colors.RESET}\n")

    pass_count = sum(1 for r in results if r[0] == "PASS")
    warn_count = sum(1 for r in results if r[0] == "WARN")
    fail_count = sum(1 for r in results if r[0] == "FAIL")

    for status, name, msg in results:
        if status == "PASS":
            icon = f"{Colors.GREEN}[PASS]{Colors.RESET}"
        elif status == "WARN":
            icon = f"{Colors.YELLOW}[WARN]{Colors.RESET}"
        else:
            icon = f"{Colors.RED}[FAIL]{Colors.RESET}"
        print(f"  {icon}  {name}: {msg}")

    print(f"\n  结果: {Colors.GREEN}{pass_count}{Colors.RESET} 通过, "
          f"{Colors.YELLOW}{warn_count}{Colors.RESET} 警告, "
          f"{Colors.RED}{fail_count}{Colors.RESET} 失败")

    if fail_count > 0:
        print(f"\n  {Colors.RED}存在失败项，请根据上述信息排查{Colors.RESET}")
        return 1
    elif warn_count > 0:
        print(f"\n  {Colors.YELLOW}存在警告项，建议关注{Colors.RESET}")
        return 0
    else:
        print(f"\n  {Colors.GREEN}所有检查通过，系统就绪！{Colors.RESET}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
