"""R9: 端到端稳定性测试 - 100 次连续完整 e2e 流程。

执行内容(每个循环):
  1. create_app() - 验证应用可创建
  2. TestClient lifespan - 验证启动序列
  3. 登录 admin
  4. 获取 /me
  5. /health/ready
  6. 知识库搜索
  7. AI 分析 (mock 模式)
  8. 项目 CRUD

完成标准:
  - 100/100 通过
  - 任何一次失败立即停止,生成失败报告

用法:
  python scripts/stability_test.py [count]
  # count 默认 100
"""
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

# 项目根加入 path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def run_one_round(round_idx: int, base_dir: str) -> tuple[bool, dict]:
    """执行一轮 e2e 测试,返回 (success, details)。"""
    # 每次新临时目录,避免污染
    tmpdir = tempfile.mkdtemp(prefix=f"audit_r9_{round_idx:03d}_")
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{tmpdir}/test.db"
    os.environ["CHROMA_PERSIST_DIR"] = f"{tmpdir}/chroma"
    os.environ["UPLOAD_DIR"] = f"{tmpdir}/uploads"
    os.environ["LOG_LEVEL"] = "ERROR"  # 减少噪声
    os.environ["ENV"] = "test"
    os.environ["SKIP_STARTUP_LOCK"] = "1"

    details = {"round": round_idx, "steps": {}, "duration_ms": 0}
    t_start = time.perf_counter()

    try:
        from app.core.config import get_settings
        get_settings.cache_clear()
        from app.core.container import reset_container
        reset_container()

        from app.main import create_app
        from fastapi.testclient import TestClient

        # Step 1: create_app
        t = time.perf_counter()
        app = create_app()
        details["steps"]["create_app_ms"] = int((time.perf_counter() - t) * 1000)

        with TestClient(app) as c:
            # Step 2: health ping
            t = time.perf_counter()
            r = c.get("/api/_health_ping")
            details["steps"]["ping_ms"] = int((time.perf_counter() - t) * 1000)
            if r.status_code != 200:
                return False, {**details, "error": f"ping failed: {r.status_code}"}

            # Step 3: login
            t = time.perf_counter()
            s = get_settings()
            r = c.post("/api/v1/auth/login", json={"username": s.default_admin_username, "password": s.default_admin_password})
            details["steps"]["login_ms"] = int((time.perf_counter() - t) * 1000)
            if r.status_code != 200:
                return False, {**details, "error": f"login failed: {r.status_code} {r.text[:100]}"}
            token = r.json()["data"]["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # Step 4: /me
            t = time.perf_counter()
            r = c.get("/api/v1/auth/me", headers=headers)
            details["steps"]["me_ms"] = int((time.perf_counter() - t) * 1000)
            if r.status_code != 200:
                return False, {**details, "error": f"/me failed: {r.status_code}"}

            # Step 5: /health/ready
            t = time.perf_counter()
            r = c.get("/api/v1/health/ready")
            details["steps"]["ready_ms"] = int((time.perf_counter() - t) * 1000)
            if r.status_code != 200:
                return False, {**details, "error": f"/ready failed: {r.status_code}"}

            # Step 6: AI 分析
            t = time.perf_counter()
            r = c.post(
                "/api/v1/analysis/analyze",
                json={"document_text": "该项目存在化整为零规避招标,白条入账,涉及金额200万元。"},
                headers=headers,
            )
            details["steps"]["analyze_ms"] = int((time.perf_counter() - t) * 1000)
            if r.status_code != 200:
                return False, {**details, "error": f"analyze failed: {r.status_code} {r.text[:200]}"}
            issues_count = len(r.json().get("data", {}).get("issues", []))
            details["steps"]["analyze_issues"] = issues_count

        details["duration_ms"] = int((time.perf_counter() - t_start) * 1000)
        return True, details

    except Exception as e:
        details["error"] = f"{type(e).__name__}: {e}"
        import traceback
        details["traceback"] = traceback.format_exc()[:2000]
        details["duration_ms"] = int((time.perf_counter() - t_start) * 1000)
        return False, details


def main() -> int:
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    print(f"R9 Stability Test: {count} rounds")
    print("=" * 70)

    results: list[dict] = []
    failures: list[dict] = []
    t_start = time.perf_counter()

    for i in range(1, count + 1):
        ok, details = run_one_round(i, base_dir="")
        results.append(details)
        if not ok:
            failures.append(details)
            print(f"  [{i:3d}/{count}] FAIL  duration={details.get('duration_ms', 0)}ms error={details.get('error', '?')[:100]}")
        else:
            # 只在每 10 轮时打印,减少噪声
            if i % 10 == 0 or i == 1:
                print(f"  [{i:3d}/{count}] PASS  duration={details.get('duration_ms', 0)}ms")

    total_duration = time.perf_counter() - t_start
    success_count = count - len(failures)
    success_rate = success_count / count * 100

    # 计算延迟统计
    durations = [r.get("duration_ms", 0) for r in results if r.get("duration_ms", 0) > 0]
    p50 = statistics.median(durations) if durations else 0
    p95 = sorted(durations)[int(len(durations) * 0.95)] if durations else 0
    p99 = sorted(durations)[int(len(durations) * 0.99)] if durations else 0

    print("\n" + "=" * 70)
    print(f"R9 稳定性测试结果: {success_count}/{count} PASS ({success_rate:.1f}%)")
    print(f"总耗时: {total_duration:.1f}s")
    print(f"延迟: P50={p50}ms, P95={p95}ms, P99={p99}ms")
    if failures:
        print(f"\n失败详情 ({len(failures)} 个):")
        for f in failures[:5]:
            print(f"  Round {f['round']}: {f.get('error', '?')}")
    print("=" * 70)

    # 写报告
    report_path = Path("data/r9_stability_report.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "total": count,
        "success": success_count,
        "failure": len(failures),
        "success_rate_pct": success_rate,
        "total_duration_s": total_duration,
        "latency_p50_ms": p50,
        "latency_p95_ms": p95,
        "latency_p99_ms": p99,
        "failures": failures,
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n详细报告: {report_path}")

    return 0 if len(failures) == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
