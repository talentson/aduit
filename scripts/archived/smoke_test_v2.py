"""综合端到端冒烟测试 - Round 11+ 验证 Phase A/B 关键路径。

覆盖:
  1. 启动 + 健康检查
  2. 登录 (admin / wrong password)
  3. /auth/me
  4. 项目 CRUD (create / list / get)
  5. 知识库搜索
  6. AI 分析
  7. 性能指标

用法:
    python scripts/smoke_test_v2.py [--port 8765]

退出码 0 = 全部通过。
"""
from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PORT = 8766
STARTUP_TIMEOUT = 30


def wait_for_port(host: str, port: int, timeout: float) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=1):
                return True
        except OSError:
            time.sleep(0.5)
    return False


class SmokeTest:
    def __init__(self, port: int):
        self.port = port
        self.base = f"http://127.0.0.1:{port}"
        self.session = None
        self.token: str | None = None
        self.passed = 0
        self.failed = 0

    def setup(self) -> bool:
        try:
            import requests  # noqa: F401
        except ImportError:
            print("❌ 需要 requests: pip install requests")
            return False
        import requests
        self.session = requests.Session()
        return True

    def step(self, name: str, ok: bool, detail: str = "") -> None:
        if ok:
            self.passed += 1
            print(f"  ✅ {name}" + (f" — {detail}" if detail else ""))
        else:
            self.failed += 1
            print(f"  ❌ {name}" + (f" — {detail}" if detail else ""))

    def test_health(self) -> None:
        print("\n[1/7] 健康检查")
        r = self.session.get(f"{self.base}/api/_health_ping", timeout=5)
        self.step("ping 200", r.status_code == 200, f"status={r.status_code}")
        r = self.session.get(f"{self.base}/api/v1/health/live", timeout=5)
        self.step("live 200", r.status_code == 200, f"status={r.status_code}")
        r = self.session.get(f"{self.base}/api/v1/health/ready", timeout=5)
        # ready 可以是 200 或 503,只要有内容
        self.step("ready 响应", r.status_code in (200, 503), f"status={r.status_code}")

    def test_auth(self) -> None:
        print("\n[2/7] 认证")
        r = self.session.post(
            f"{self.base}/api/v1/auth/login",
            json={"username": "admin", "password": "Audit@2026!"},
            timeout=10,
        )
        ok = r.status_code == 200
        if ok:
            self.token = r.json().get("data", {}).get("access_token")
        self.step("admin 登录", ok, f"status={r.status_code}")
        r = self.session.post(
            f"{self.base}/api/v1/auth/login",
            json={"username": "admin", "password": "wrong"},
            timeout=5,
        )
        self.step("错误密码 401", r.status_code == 401, f"status={r.status_code}")
        r = self.session.get(
            f"{self.base}/api/v1/auth/me",
            headers={"Authorization": f"Bearer {self.token}"},
            timeout=5,
        )
        self.step("鉴权 /me", r.status_code == 200, f"status={r.status_code}")

    def test_project(self) -> None:
        print("\n[3/7] 项目 CRUD")
        if not self.token:
            self.step("项目", False, "无 token")
            return
        h = {"Authorization": f"Bearer {self.token}"}
        # list
        r = self.session.get(f"{self.base}/api/v1/projects/", headers=h, timeout=5)
        self.step("list 项目", r.status_code == 200, f"status={r.status_code}")
        # create
        r = self.session.post(
            f"{self.base}/api/v1/projects/",
            json={"name": "测试项目-smoke", "description": "smoke test"},
            headers=h,
            timeout=5,
        )
        ok = r.status_code in (200, 201)
        project_id = None
        if ok:
            project_id = r.json().get("data", {}).get("id")
        self.step("create 项目", ok, f"id={project_id[:8] if project_id else 'N/A'}...")
        # get
        if project_id:
            r = self.session.get(f"{self.base}/api/v1/projects/{project_id}", headers=h, timeout=5)
            self.step("get 项目", r.status_code == 200, f"status={r.status_code}")

    def test_knowledge(self) -> None:
        print("\n[4/7] 知识库搜索")
        if not self.token:
            self.step("知识库", False, "无 token")
            return
        h = {"Authorization": f"Bearer {self.token}"}
        # 实际端点: /knowledge/items (列表) / /knowledge/match (匹配)
        r = self.session.get(
            f"{self.base}/api/v1/knowledge/items",
            params={"limit": 5},
            headers=h,
            timeout=10,
        )
        # 即使没有数据,200 也算通过
        self.step("list 知识库", r.status_code == 200, f"status={r.status_code}")
        r = self.session.get(
            f"{self.base}/api/v1/knowledge/categories",
            headers=h,
            timeout=10,
        )
        self.step("知识库分类", r.status_code == 200, f"status={r.status_code}")
        r = self.session.get(
            f"{self.base}/api/v1/knowledge/regulations",
            headers=h,
            timeout=10,
        )
        self.step("法规列表", r.status_code == 200, f"status={r.status_code}")

    def test_ai(self) -> None:
        print("\n[5/7] AI 分析")
        if not self.token:
            self.step("AI", False, "无 token")
            return
        h = {"Authorization": f"Bearer {self.token}"}
        # chat
        r = self.session.post(
            f"{self.base}/api/v1/analysis/chat",
            json={"message": "你好,这是一条审计问题测试"},
            headers=h,
            timeout=15,
        )
        ok = r.status_code in (200, 502)  # 502 表示 LLM 真不可用,但 API 正常
        self.step("AI chat", ok, f"status={r.status_code}")
        # analyze
        r = self.session.post(
            f"{self.base}/api/v1/analysis/analyze",
            json={"document_text": "本项目存在超概算问题,涉及金额 500 万元,挪用专项资金。"},
            headers=h,
            timeout=15,
        )
        ok = r.status_code in (200, 502)
        self.step("AI analyze", ok, f"status={r.status_code}")

    def test_metrics(self) -> None:
        print("\n[6/7] 系统指标")
        r = self.session.get(f"{self.base}/api/v1/system/metrics", timeout=5)
        self.step("metrics 200", r.status_code in (200, 404), f"status={r.status_code}")

    def test_perf(self) -> None:
        print("\n[7/7] 性能 (健康检查 10 次)")
        times = []
        for _ in range(10):
            t0 = time.perf_counter()
            r = self.session.get(f"{self.base}/api/_health_ping", timeout=5)
            times.append((time.perf_counter() - t0) * 1000)
            if r.status_code != 200:
                break
        avg = sum(times) / len(times) if times else 0
        p95 = sorted(times)[int(len(times) * 0.95)] if times else 0
        self.step(
            f"10 次 ping 平均 {avg:.1f}ms, P95 {p95:.1f}ms",
            len(times) == 10,
            f"avg={avg:.1f}ms p95={p95:.1f}ms",
        )

    def run(self) -> int:
        self.test_health()
        self.test_auth()
        self.test_project()
        self.test_knowledge()
        self.test_ai()
        self.test_metrics()
        self.test_perf()
        print()
        print("=" * 60)
        total = self.passed + self.failed
        print(f"  结果: {self.passed}/{total} 通过, {self.failed} 失败")
        if self.failed == 0:
            print("  🎉 Phase A/B 冒烟测试全部通过!")
        else:
            print(f"  ⚠️  {self.failed} 项失败")
        print("=" * 60)
        return 0 if self.failed == 0 else 1


def run_smoke_test(port: int) -> int:
    os.chdir(PROJECT_ROOT)
    (PROJECT_ROOT / "logs").mkdir(parents=True, exist_ok=True)
    log_path = PROJECT_ROOT / "logs" / "smoke_v2_backend.log"

    print("=" * 60)
    print(f"  Phase A/B 端到端冒烟测试 - 端口 {port}")
    print("=" * 60)

    proc = subprocess.Popen(
        [
            sys.executable, "-m", "uvicorn", "app.main:app",
            "--host", "127.0.0.1", "--port", str(port),
            "--workers", "1", "--log-level", "warning",
        ],
        cwd=str(PROJECT_ROOT),
        stdout=open(log_path, "w", encoding="utf-8"),
        stderr=subprocess.STDOUT,
    )

    try:
        print(f"\n[启动] 等待后端 (最多 {STARTUP_TIMEOUT}s)...")
        if not wait_for_port("127.0.0.1", port, STARTUP_TIMEOUT):
            print(f"❌ 启动超时,日志: {log_path}")
            return 1
        time.sleep(2)

        t = SmokeTest(port)
        if not t.setup():
            return 1
        return t.run()
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()
    return run_smoke_test(args.port)


if __name__ == "__main__":
    sys.exit(main())
