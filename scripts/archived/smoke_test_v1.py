"""Phase A 端到端冒烟测试 - Round 10。

启动后端 → 健康检查 → 登录 → 鉴权 → 知识库查询。

用法:
    python scripts/smoke_test_v1.py [--port 8765] [--keep-alive]

退出码 0 = 通过,非 0 = 失败(打印失败原因)。
"""
from __future__ import annotations

import argparse
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PORT = 8765
STARTUP_TIMEOUT = 30  # 启动最多等 30s


def wait_for_port(host: str, port: int, timeout: float) -> bool:
    """等待端口可连。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=1):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def find_free_port() -> int:
    """找一个空闲端口。"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("", 0))
        return s.getsockname()[1]


def run_smoke_test(port: int, keep_alive: bool = False) -> int:
    """运行冒烟测试,返回退出码。"""
    # 切换到项目根目录
    os.chdir(PROJECT_ROOT)
    # 准备日志目录
    (PROJECT_ROOT / "logs").mkdir(parents=True, exist_ok=True)
    log_path = PROJECT_ROOT / "logs" / "smoke_backend.log"

    print("=" * 60)
    print(f"  Phase A 冒烟测试 - 端口 {port}")
    print("=" * 60)
    print()

    # 启动后端进程
    print(f"[1/5] 启动后端 uvicorn (端口 {port})...")
    backend_proc = subprocess.Popen(
        [
            sys.executable, "-m", "uvicorn", "app.main:app",
            "--host", "127.0.0.1",
            "--port", str(port),
            "--workers", "1",
            "--log-level", "warning",
        ],
        cwd=str(PROJECT_ROOT),
        stdout=open(log_path, "w", encoding="utf-8"),
        stderr=subprocess.STDOUT,
    )

    try:
        # 1. 等端口可连
        print(f"[2/5] 等待后端就绪 (最多 {STARTUP_TIMEOUT}s)...")
        if not wait_for_port("127.0.0.1", port, STARTUP_TIMEOUT):
            print(f"  ❌ 启动超时,日志: {log_path}")
            return 1
        print(f"  ✅ 后端已就绪")

        # 给后端 2s 时间完成 lifespan 启动
        time.sleep(2)

        # 2. 探针
        print(f"[3/5] 探针检查 /api/_health_ping ...")
        try:
            import requests
        except ImportError:
            print("  ❌ 需要 requests 库: pip install requests")
            return 1
        try:
            r = requests.get(f"http://127.0.0.1:{port}/api/_health_ping", timeout=5)
            if r.status_code != 200:
                print(f"  ❌ 健康探针失败: status={r.status_code}, body={r.text[:200]}")
                return 1
            print(f"  ✅ 健康探针 OK: {r.json()}")
        except Exception as e:
            print(f"  ❌ 健康探针异常: {e}")
            return 1

        # 3. 登录
        print(f"[4/5] 登录 admin/Audit@2026! ...")
        try:
            r = requests.post(
                f"http://127.0.0.1:{port}/api/v1/auth/login",
                json={"username": "admin", "password": "Audit@2026!"},
                timeout=10,
            )
            if r.status_code != 200:
                print(f"  ❌ 登录失败: status={r.status_code}, body={r.text[:500]}")
                return 1
            data = r.json().get("data") or {}
            token = data.get("access_token")
            if not token:
                print(f"  ❌ 登录响应无 access_token: {r.text[:500]}")
                return 1
            user = data.get("user", {})
            print(f"  ✅ 登录成功: {user.get('username')} (role={user.get('role')})")
        except Exception as e:
            print(f"  ❌ 登录异常: {e}")
            return 1

        # 4. 鉴权
        print(f"[5/5] 鉴权 /api/v1/auth/me ...")
        try:
            r = requests.get(
                f"http://127.0.0.1:{port}/api/v1/auth/me",
                headers={"Authorization": f"Bearer {token}"},
                timeout=5,
            )
            if r.status_code != 200:
                print(f"  ❌ 鉴权失败: status={r.status_code}, body={r.text[:200]}")
                return 1
            me = r.json().get("data") or {}
            print(f"  ✅ 鉴权成功: id={me.get('id')[:8]}... role={me.get('role')}")
        except Exception as e:
            print(f"  ❌ 鉴权异常: {e}")
            return 1

        # 全部通过
        print()
        print("=" * 60)
        print("  🎉 Phase A 冒烟测试全部通过!")
        print("=" * 60)
        return 0
    finally:
        # 清理后端进程
        if not keep_alive:
            try:
                backend_proc.terminate()
                backend_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                backend_proc.kill()
        else:
            print(f"\n[keep-alive] 后端进程 PID={backend_proc.Id} 继续运行,按 Ctrl+C 停止")
            try:
                backend_proc.wait()
            except KeyboardInterrupt:
                backend_proc.terminate()


def main() -> int:
    parser = argparse.ArgumentParser(description="Phase A 端到端冒烟测试")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"后端端口 (默认 {DEFAULT_PORT})")
    parser.add_argument("--keep-alive", action="store_true", help="测试完成后保留后端进程")
    args = parser.parse_args()
    return run_smoke_test(args.port, args.keep_alive)


if __name__ == "__main__":
    sys.exit(main())
