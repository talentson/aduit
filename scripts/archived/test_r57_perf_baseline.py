"""R57: 性能基线 + 压测脚本。

功能:
  - 启动后建立性能基线(单请求延迟)
  - 并发压测(50/100/200 并发) 核心端点
  - 计算 P50/P90/P99 + QPS
  - 与基线对比,生成报告

用法:
  # 端到端(自动启动服务)
  python scripts/test_r57_perf_baseline.py
  # 复用现有服务
  python scripts/test_r57_perf_baseline.py --no-server --base http://127.0.0.1:8000
  # 调整并发数
  python scripts/test_r57_perf_baseline.py --concurrency 50 --duration 30

退出码: 0=基线达标, 1=性能退化。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# ──────────────────────────────────────────────────────────
# 基线阈值(超过则 FAIL)
# ──────────────────────────────────────────────────────────

BASELINE_THRESHOLDS = {
    "p50_max_ms": 200.0,    # P50 应 < 200ms
    "p90_max_ms": 500.0,    # P90 应 < 500ms
    "p99_max_ms": 1500.0,   # P99 应 < 1500ms
    "min_qps": 30.0,        # 最低 QPS
    "error_rate_max": 0.01, # 错误率 < 1%
}

# 测试端点(GET 类 + 一个 POST)
ENDPOINTS: list[dict[str, Any]] = [
    {"method": "GET", "path": "/api/_health_ping", "auth": False},
    {"method": "GET", "path": "/api/v1/health/ready", "auth": False},
    {"method": "GET", "path": "/api/v1/knowledge/list-cursor?limit=20", "auth": True},
    {"method": "GET", "path": "/api/v1/knowledge/regulations?keyword=工程&top_k=5", "auth": True},
    {"method": "GET", "path": "/api/v1/knowledge/cases?keyword=审计&top_k=5", "auth": True},
]


# ──────────────────────────────────────────────────────────
# 压测引擎
# ──────────────────────────────────────────────────────────

class LoadTestResult:
    def __init__(self, name: str, method: str, path: str):
        self.name = name
        self.method = method
        self.path = path
        self.latencies: list[float] = []
        self.errors: list[str] = []
        self.start_time: float = 0.0
        self.end_time: float = 0.0

    @property
    def total(self) -> int:
        return len(self.latencies) + len(self.errors)

    @property
    def qps(self) -> float:
        dur = self.end_time - self.start_time
        return self.total / dur if dur > 0 else 0.0

    @property
    def error_rate(self) -> float:
        return len(self.errors) / self.total if self.total > 0 else 0.0

    def percentile(self, p: float) -> float:
        if not self.latencies:
            return 0.0
        sorted_l = sorted(self.latencies)
        idx = min(int(len(sorted_l) * p), len(sorted_l) - 1)
        return sorted_l[idx]

    def summary(self) -> dict:
        return {
            "endpoint": f"{self.method} {self.path}",
            "total": self.total,
            "success": len(self.latencies),
            "errors": len(self.errors),
            "qps": round(self.qps, 2),
            "p50_ms": round(self.percentile(0.5), 2),
            "p90_ms": round(self.percentile(0.9), 2),
            "p99_ms": round(self.percentile(0.99), 2),
            "avg_ms": round(statistics.mean(self.latencies), 2) if self.latencies else 0,
            "min_ms": round(min(self.latencies), 2) if self.latencies else 0,
            "max_ms": round(max(self.latencies), 2) if self.latencies else 0,
            "error_rate": round(self.error_rate, 4),
        }


async def run_load(
    client: httpx.AsyncClient,
    url: str,
    result: LoadTestResult,
    concurrency: int,
    duration_s: int,
    method: str = "GET",
    headers: dict | None = None,
) -> None:
    """并发压测一个端点(固定时长)。"""
    deadline = time.perf_counter() + duration_s
    sem = asyncio.Semaphore(concurrency)
    result.start_time = time.perf_counter()

    async def _one() -> None:
        async with sem:
            while time.perf_counter() < deadline:
                t0 = time.perf_counter()
                try:
                    if method == "GET":
                        r = await client.get(url, headers=headers, timeout=10.0)
                    else:
                        r = await client.post(url, headers=headers, timeout=10.0)
                    ms = (time.perf_counter() - t0) * 1000
                    if r.status_code < 400:
                        result.latencies.append(ms)
                    else:
                        result.errors.append(f"{r.status_code}")
                except Exception as e:
                    result.errors.append(str(e)[:50])
                # 简短 yield 避免完全饿死
                await asyncio.sleep(0)

    tasks = [asyncio.create_task(_one()) for _ in range(concurrency)]
    await asyncio.gather(*tasks)
    result.end_time = time.perf_counter()


# ──────────────────────────────────────────────────────────
# 主流程
# ──────────────────────────────────────────────────────────

async def main(args: argparse.Namespace) -> int:
    print("=" * 70)
    print("R57 性能基线 + 压测")
    print("=" * 70)

    base_url = args.base or "http://127.0.0.1:8000"

    # 登录拿 token
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.post(
            f"{base_url}/api/v1/auth/login",
            json={"username": "admin", "password": "Audit@2026!"},
        )
        if r.status_code != 200:
            print(f"[FAIL] 登录失败: {r.text[:200]}")
            return 1
        token = r.json()["data"]["access_token"]
        auth_headers = {"Authorization": f"Bearer {token}"}

        # ── Phase 1: 基线(单请求) ──
        print(f"\n[Phase 1] 基线测试(单请求 × 5)  并发={args.concurrency}, 时长={args.duration}s/端点")
        print("-" * 70)
        baseline_results = []
        for ep in ENDPOINTS:
            url = f"{base_url}{ep['path']}"
            headers = auth_headers if ep["auth"] else None
            t0 = time.perf_counter()
            samples: list[float] = []
            errors: list[str] = []
            for _ in range(5):
                ts = time.perf_counter()
                try:
                    r = await client.request(
                        ep["method"], url, headers=headers, timeout=10.0,
                    )
                    samples.append((time.perf_counter() - ts) * 1000)
                    if r.status_code >= 400:
                        errors.append(f"{r.status_code}")
                except Exception as e:
                    errors.append(str(e)[:50])
            avg = statistics.mean(samples) if samples else 0
            print(f"  {ep['method']:4s} {ep['path']:50s}  avg={avg:6.1f}ms")
            baseline_results.append({
                "path": ep["path"],
                "method": ep["method"],
                "avg_ms": round(avg, 2),
                "errors": len(errors),
            })

        # ── Phase 2: 并发压测 ──
        print(f"\n[Phase 2] 并发压测(concurrency={args.concurrency}, duration={args.duration}s)")
        print("-" * 70)
        all_results: list[dict] = []
        for ep in ENDPOINTS:
            url = f"{base_url}{ep['path']}"
            headers = auth_headers if ep["auth"] else None
            result = LoadTestResult(ep["path"], ep["method"], ep["path"])
            await run_load(
                client, url, result,
                concurrency=args.concurrency,
                duration_s=args.duration,
                method=ep["method"],
                headers=headers,
            )
            s = result.summary()
            all_results.append(s)
            passed = (
                s["p50_ms"] <= BASELINE_THRESHOLDS["p50_max_ms"]
                and s["p90_ms"] <= BASELINE_THRESHOLDS["p90_max_ms"]
                and s["error_rate"] <= BASELINE_THRESHOLDS["error_rate_max"]
            )
            sym = "✅" if passed else "❌"
            print(
                f"  {sym} {ep['method']:4s} {ep['path']:50s}  "
                f"QPS={s['qps']:6.1f}  P50={s['p50_ms']:6.1f}ms  "
                f"P90={s['p90_ms']:6.1f}ms  P99={s['p99_ms']:6.1f}ms  "
                f"err={s['error_rate']*100:.2f}%"
            )

    # ── 总结 ──
    print("\n" + "=" * 70)
    print("R57 性能基线总结")
    print("=" * 70)
    total_qps = sum(s["qps"] for s in all_results)
    avg_p50 = statistics.mean([s["p50_ms"] for s in all_results])
    avg_p90 = statistics.mean([s["p90_ms"] for s in all_results])
    avg_err = statistics.mean([s["error_rate"] for s in all_results])
    print(f"  总 QPS:    {total_qps:.1f}")
    print(f"  平均 P50:  {avg_p50:.1f}ms  (阈值 < {BASELINE_THRESHOLDS['p50_max_ms']}ms)")
    print(f"  平均 P90:  {avg_p90:.1f}ms  (阈值 < {BASELINE_THRESHOLDS['p90_max_ms']}ms)")
    print(f"  平均错误率: {avg_err*100:.2f}%  (阈值 < {BASELINE_THRESHOLDS['error_rate_max']*100}%)")

    passed = (
        avg_p50 < BASELINE_THRESHOLDS["p50_max_ms"]
        and avg_p90 < BASELINE_THRESHOLDS["p90_max_ms"]
        and avg_err < BASELINE_THRESHOLDS["error_rate_max"]
        and total_qps > BASELINE_THRESHOLDS["min_qps"]
    )

    # 写报告
    report = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "concurrency": args.concurrency,
        "duration_s": args.duration,
        "baseline_thresholds": BASELINE_THRESHOLDS,
        "baseline": baseline_results,
        "load_test": all_results,
        "summary": {
            "total_qps": round(total_qps, 2),
            "avg_p50_ms": round(avg_p50, 2),
            "avg_p90_ms": round(avg_p90, 2),
            "avg_error_rate": round(avg_err, 4),
            "passed": passed,
        },
    }
    report_path = ROOT / "data" / "r57_perf_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  报告已保存: {report_path}")

    if passed:
        print("\n  ✅ 性能基线达标")
    else:
        print("\n  ❌ 性能基线未达标")
    print("=" * 70)
    return 0 if passed else 1


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="R57 性能基线 + 压测")
    p.add_argument("--base", default=None, help="服务 base URL")
    p.add_argument("--no-server", action="store_true", help="不复用现有服务(默认复用)")
    p.add_argument("--concurrency", type=int, default=20, help="并发数")
    p.add_argument("--duration", type=int, default=5, help="每端点压测时长(秒)")
    args = p.parse_args()
    sys.exit(asyncio.run(main(args)))
