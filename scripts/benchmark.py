#!/usr/bin/env python
"""Performance benchmark script for the audit system API.

Benchmarks API endpoints with increasing load, measuring:
- Requests/second
- Average latency
- P95 latency
- Error rate

Generates an HTML report comparing results against baseline.

Usage:
    python scripts/benchmark.py --base-url http://localhost:8000
    python scripts/benchmark.py --users 10 --duration 30
    python scripts/benchmark.py --baseline baseline.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional

# ─────────────────────────────────────────────────────────────────────
# Data structures
# ─────────────────────────────────────────────────────────────────────

@dataclass
class BenchmarkResult:
    endpoint: str
    concurrent_users: int
    duration_seconds: float
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    latencies: list[float] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def requests_per_second(self) -> float:
        if self.duration_seconds <= 0:
            return 0.0
        return self.total_requests / self.duration_seconds

    @property
    def avg_latency_ms(self) -> float:
        if not self.latencies:
            return 0.0
        return statistics.mean(self.latencies) * 1000

    @property
    def p95_latency_ms(self) -> float:
        if not self.latencies:
            return 0.0
        sorted_latencies = sorted(self.latencies)
        idx = int(len(sorted_latencies) * 0.95)
        return sorted_latencies[min(idx, len(sorted_latencies) - 1)] * 1000

    @property
    def error_rate(self) -> float:
        if self.total_requests == 0:
            return 0.0
        return (self.failed_requests / self.total_requests) * 100

    def to_dict(self) -> dict:
        return {
            "endpoint": self.endpoint,
            "concurrent_users": self.concurrent_users,
            "duration_seconds": round(self.duration_seconds, 2),
            "total_requests": self.total_requests,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "requests_per_second": round(self.requests_per_second, 2),
            "avg_latency_ms": round(self.avg_latency_ms, 2),
            "p95_latency_ms": round(self.p95_latency_ms, 2),
            "error_rate": round(self.error_rate, 2),
        }


# ─────────────────────────────────────────────────────────────────────
# Benchmark endpoints
# ─────────────────────────────────────────────────────────────────────

ENDPOINTS = [
    {"method": "GET", "path": "/api/v1/health", "name": "Health Check"},
    {"method": "GET", "path": "/api/v1/audit/", "name": "List Projects"},
    {"method": "GET", "path": "/api/v1/knowledge/regulations?keyword=test", "name": "Search Regulations"},
    {"method": "GET", "path": "/api/v1/knowledge/categories", "name": "Knowledge Categories"},
    {"method": "GET", "path": "/api/v1/dashboard/stats", "name": "Dashboard Stats"},
]


# ─────────────────────────────────────────────────────────────────────
# Benchmark engine
# ─────────────────────────────────────────────────────────────────────

async def benchmark_endpoint(
    base_url: str,
    endpoint: dict,
    concurrent_users: int,
    duration: float,
    auth_token: Optional[str] = None,
) -> BenchmarkResult:
    """Benchmark a single endpoint with given concurrency and duration."""
    import aiohttp

    result = BenchmarkResult(
        endpoint=endpoint["name"],
        concurrent_users=concurrent_users,
        duration_seconds=duration,
    )

    headers = {"Content-Type": "application/json"}
    if auth_token:
        headers["Authorization"] = f"Bearer {auth_token}"

    url = f"{base_url}{endpoint['path']}"
    method = endpoint["method"].upper()
    end_time = time.monotonic() + duration

    async def worker():
        async with aiohttp.ClientSession() as session:
            while time.monotonic() < end_time:
                try:
                    start = time.monotonic()
                    if method == "GET":
                        async with session.get(url, headers=headers) as resp:
                            await resp.read()
                            result.total_requests += 1
                            if resp.status < 400:
                                result.successful_requests += 1
                            else:
                                result.failed_requests += 1
                                result.errors.append(f"HTTP {resp.status}")
                    else:
                        async with session.post(url, headers=headers, json={}) as resp:
                            await resp.read()
                            result.total_requests += 1
                            if resp.status < 400:
                                result.successful_requests += 1
                            else:
                                result.failed_requests += 1
                                result.errors.append(f"HTTP {resp.status}")
                    elapsed = time.monotonic() - start
                    result.latencies.append(elapsed)
                except Exception as e:
                    result.total_requests += 1
                    result.failed_requests += 1
                    result.errors.append(str(e))

    workers = [asyncio.create_task(worker()) for _ in range(concurrent_users)]
    await asyncio.gather(*workers)
    return result


async def run_benchmark_suite(
    base_url: str,
    users_list: list[int],
    duration: float,
    auth_token: Optional[str] = None,
) -> list[BenchmarkResult]:
    """Run benchmarks across all endpoints and user counts."""
    all_results = []

    for concurrent_users in users_list:
        print(f"\n{'='*60}")
        print(f"Benchmarking with {concurrent_users} concurrent users...")
        print(f"{'='*60}")

        for endpoint in ENDPOINTS:
            print(f"  Testing: {endpoint['name']}...", end=" ", flush=True)
            result = await benchmark_endpoint(
                base_url, endpoint, concurrent_users, duration, auth_token
            )
            print(f"{result.requests_per_second:.1f} req/s, "
                  f"avg={result.avg_latency_ms:.1f}ms, "
                  f"p95={result.p95_latency_ms:.1f}ms, "
                  f"errors={result.error_rate:.1f}%")
            all_results.append(result)

    return all_results


# ─────────────────────────────────────────────────────────────────────
# HTML Report generator
# ─────────────────────────────────────────────────────────────────────

def generate_html_report(
    results: list[BenchmarkResult],
    baseline: Optional[list[dict]] = None,
    output_path: str = "benchmark_report.html",
) -> str:
    """Generate an HTML report from benchmark results."""
    rows = ""
    for r in results:
        baseline_comparison = ""
        if baseline:
            for b in baseline:
                if b["endpoint"] == r.endpoint:
                    baseline_rps = b.get("requests_per_second", 0)
                    if baseline_rps > 0:
                        change = ((r.requests_per_second - baseline_rps) / baseline_rps) * 100
                        color = "#22c55e" if change >= 0 else "#ef4444"
                        baseline_comparison = f"<span style='color:{color}'>{change:+.1f}%</span>"
                    break

        error_color = "#ef4444" if r.error_rate > 5 else "#f59e0b" if r.error_rate > 1 else "#22c55e"
        rows += f"""
        <tr>
            <td>{r.endpoint}</td>
            <td>{r.concurrent_users}</td>
            <td>{r.requests_per_second:.1f}</td>
            <td>{r.avg_latency_ms:.1f}</td>
            <td>{r.p95_latency_ms:.1f}</td>
            <td style='color:{error_color}'>{r.error_rate:.1f}%</td>
            <td>{baseline_comparison}</td>
        </tr>
        """

    html = f"""<!DOCTYPE html>
<html>
<head>
    <title>Audit System Benchmark Report</title>
    <meta charset="utf-8">
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; margin: 40px; background: #f5f5f5; }}
        h1 {{ color: #1e293b; }}
        table {{ border-collapse: collapse; width: 100%; background: white; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
        th, td {{ padding: 12px 16px; text-align: left; border-bottom: 1px solid #e2e8f0; }}
        th {{ background: #1e293b; color: white; }}
        tr:hover {{ background: #f1f5f9; }}
        .summary {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 16px; margin: 20px 0; }}
        .card {{ background: white; padding: 20px; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
        .card h3 {{ margin: 0 0 8px 0; color: #64748b; font-size: 14px; }}
        .card .value {{ font-size: 28px; font-weight: bold; color: #1e293b; }}
    </style>
</head>
<body>
    <h1>Audit System Performance Benchmark Report</h1>
    <p>Generated: {time.strftime('%Y-%m-%d %H:%M:%S')}</p>

    <div class="summary">
        <div class="card">
            <h3>Total Requests</h3>
            <div class="value">{sum(r.total_requests for r in results):,}</div>
        </div>
        <div class="card">
            <h3>Average Throughput</h3>
            <div class="value">{statistics.mean(r.requests_per_second for r in results):.1f} req/s</div>
        </div>
        <div class="card">
            <h3>Avg Latency</h3>
            <div class="value">{statistics.mean(r.avg_latency_ms for r in results):.1f} ms</div>
        </div>
        <div class="card">
            <h3>Overall Error Rate</h3>
            <div class="value">{sum(r.failed_requests for r in results) / max(sum(r.total_requests for r in results), 1) * 100:.1f}%</div>
        </div>
    </div>

    <h2>Detailed Results</h2>
    <table>
        <thead>
            <tr>
                <th>Endpoint</th>
                <th>Users</th>
                <th>Req/s</th>
                <th>Avg Latency (ms)</th>
                <th>P95 Latency (ms)</th>
                <th>Error Rate</th>
                <th>vs Baseline</th>
            </tr>
        </thead>
        <tbody>
            {rows}
        </tbody>
    </table>
</body>
</html>
"""
    Path(output_path).write_text(html, encoding="utf-8")
    return output_path


# ─────────────────────────────────────────────────────────────────────
# Baseline management
# ─────────────────────────────────────────────────────────────────────

def load_baseline(path: str) -> list[dict]:
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return []


def save_baseline(results: list[BenchmarkResult], path: str) -> None:
    data = [r.to_dict() for r in results]
    Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")


# ─────────────────────────────────────────────────────────────────────
# Main entry point
# ─────────────────────────────────────────────────────────────────────

def parse_args():
    parser = argparse.ArgumentParser(description="Audit system performance benchmark")
    parser.add_argument("--base-url", default="http://localhost:8000", help="Base URL of the API")
    parser.add_argument("--users", type=int, nargs="+", default=[1, 5, 10, 25, 50], help="Concurrent user counts")
    parser.add_argument("--duration", type=float, default=10.0, help="Duration per test (seconds)")
    parser.add_argument("--token", default=None, help="Authentication token")
    parser.add_argument("--baseline", default=None, help="Path to baseline JSON file")
    parser.add_argument("--save-baseline", action="store_true", help="Save current results as baseline")
    parser.add_argument("--output", default="benchmark_report.html", help="Output HTML report path")
    return parser.parse_args()


async def main():
    args = parse_args()

    baseline = load_baseline(args.baseline) if args.baseline else None

    print(f"Starting benchmark against {args.base_url}")
    print(f"User counts: {args.users}")
    print(f"Duration per test: {args.duration}s")

    results = await run_benchmark_suite(
        args.base_url,
        args.users,
        args.duration,
        args.token,
    )

    report_path = generate_html_report(results, baseline, args.output)
    print(f"\nHTML report generated: {report_path}")

    if args.save_baseline:
        save_baseline(results, "baseline.json")
        print("Baseline saved to baseline.json")

    print("\nBenchmark complete.")


if __name__ == "__main__":
    asyncio.run(main())
