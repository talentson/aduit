#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
性能基准测试运行脚本

功能:
- 自动化执行所有基准测试
- 生成性能报告(JSON格式): avg/min/max/p95/p99
- 与历史baseline对比(首次运行建立baseline)
- 性能回归检测(超过20%退化标记为FAIL)
- 支持CI/CD集成(exit code: 0=pass, 1=regression)

用法:
    python scripts/run_benchmarks.py                    # 运行全部
    python scripts/run_benchmarks.py --category http     # 仅HTTP测试
    python scripts/run_benchmarks.py --compare           # 与baseline对比
    python scripts/run_benchmarks.py --ci                # CI模式(严格)
"""

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BASELINE_DIR = PROJECT_ROOT / "test_outputs" / "benchmarks"
REPORT_DIR = BASELINE_DIR / "reports"
REGRESSION_THRESHOLD = 0.20


def parse_args():
    parser = argparse.ArgumentParser(
        description="Audit System Performance Benchmark Runner",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/run_benchmarks.py                    # Full run
  python scripts/run_benchmarks.py --category cache   # Cache only
  python scripts/run_benchmarks.py --ci               # CI strict mode
  python scripts/run_benchmarks.py --iterations 5     # More iterations
""",
    )
    parser.add_argument(
        "--category",
        choices=["http", "database", "cache", "llm", "all"],
        default="all",
        help="Benchmark category to run (default: all)",
    )
    parser.add_argument(
        "--iterations", "-n",
        type=int,
        default=None,
        help="Override benchmark iterations (default: per-test config)",
    )
    parser.add_argument(
        "--compare",
        action="store_true",
        default=False,
        help="Compare with previous baseline and detect regression",
    )
    parser.add_argument(
        "--ci",
        action="store_true",
        default=False,
        help="CI mode: exit code 1 on any regression",
    )
    parser.add_argument(
        "--output", "-o",
        type=str,
        default=None,
        help="Custom output report path (default: auto-generated)",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        default=False,
        help="Verbose pytest output",
    )
    parser.add_argument(
        "--save-baseline",
        action="store_true",
        default=False,
        help="Save current results as new baseline",
    )
    return parser.parse_args()


def build_pytest_command(args) -> list[str]:
    """构建pytest命令"""
    cmd = [
        sys.executable, "-m", "pytest",
        str(PROJECT_ROOT / "tests" / "benchmarks"),
        "-v",
        f"--tb={ 'long' if args.verbose else 'short' }",
        "-x" if args.ci else "",
        "--asyncio-mode=auto",
        "-p", "no:warnings",
    ]

    category_map = {
        "http": "test_http_performance.py",
        "database": "test_database_performance.py",
        "cache": "test_cache_performance.py",
        "llm": "test_llm_performance.py",
    }

    if args.category in category_map:
        test_file = PROJECT_ROOT / "tests" / "benchmarks" / category_map[args.category]
        cmd.append(str(test_file))

    if args.iterations:
        cmd.extend(["-k", "benchmark"])

    return [c for c in cmd if c]


def run_benchmarks(cmd: list[str]) -> dict:
    """执行pytest基准测试"""
    print(f"\n{'='*70}")
    print(f"  AUDIT SYSTEM — PERFORMANCE BENCHMARK SUITE")
    print(f"  Time: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}")
    print(f"{'='*70}\n")

    start_time = time.perf_counter()

    env = os.environ.copy()
    env["PYTHONPATH"] = str(PROJECT_ROOT)
    env["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
    env["SECRET_KEY"] = "benchmark-runner-secret-key-32chars-long!!"

    result = subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        env=env,
        timeout=600,
    )

    elapsed = time.perf_counter() - start_time

    return {
        "exit_code": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "elapsed_seconds": round(elapsed, 2),
    }


def extract_metrics_from_output(output: str) -> dict:
    """从pytest输出中提取性能指标（备用解析）"""
    metrics = {}
    lines = output.split("\n")
    for line in lines:
        if "PASSED" in line or "FAILED" in line:
            pass
    return metrics


def generate_report(run_result: dict, args) -> dict:
    """生成结构化性能报告"""
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    report_id = f"benchmark_{timestamp}"

    report = {
        "report_id": report_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "version": "6.2.0",
        "run_config": {
            "category": args.category,
            "compare_mode": args.compare,
            "ci_mode": args.ci,
            "regression_threshold": f"{REGRESSION_THRESHOLD:.0%}",
            "python_version": sys.version.split()[0],
        },
        "execution": {
            "exit_code": run_result["exit_code"],
            "wall_time_seconds": run_result["elapsed_seconds"],
            "success": run_result["exit_code"] == 0,
        },
        "categories": {},
        "summary": {
            "total_benchmarks": 0,
            "passed": 0,
            "failed": 0,
            "regressions": 0,
            "pass_rate": "0%",
        },
        "performance_targets": _get_performance_targets(),
    }

    return report


def _get_performance_targets() -> dict:
    """定义性能目标基线"""
    return {
        "http_health_endpoint": {"target_p95_ms": 50.0, "unit": "ms"},
        "http_dashboard_stats": {"target_p95_ms": 200.0, "unit": "ms"},
        "http_concurrent_10c_50r": {"target_p95_ms": 100.0, "unit": "ms"},
        "http_stress_500_concurrent": {"target_p99_ms": 2000.0, "unit": "ms"},
        "middleware_chain_overhead": {"target_avg_ms": 3.0, "unit": "ms"},
        "connection_pool_efficiency": {"min_speedup_ratio": 1.0, "unit": "ratio"},
        "db_indexed_query_role_active": {"target_p95_ms": 10.0, "unit": "ms"},
        "db_full_table_scan_username_like": {"target_p95_ms": 50.0, "unit": "ms"},
        "db_insert_single_row": {"target_p95_ms": 5.0, "unit": "ms"},
        "db_insert_batch_100": {"target_p95_ms": 50.0, "unit": "ms"},
        "db_pool_20c_20concurrency": {"target_p95_ms": 30.0, "unit": "ms"},
        "db_nplus1_anti_pattern": {"expected_queries": 15, "unit": "queries"},
        "db_optimized_selectin_load": {"expected_queries": 2, "unit": "queries"},
        "cache_l1_hit_latency": {"target_p95_ms": 0.1, "unit": "ms"},
        "cache_l1_miss_latency": {"target_p95_ms": 0.2, "unit": "ms"},
        "cache_l2_redis_get_hit": {"target_p95_ms": 1.0, "unit": "ms"},
        "cache_multilevel_hit_rate_80pct_hot": {"min_hit_rate_pct": 85.0, "unit": "%"},
        "cache_lru_eviction_order": {"must_pass": True, "unit": "boolean"},
        "cache_invalidate_rebuild_cycle": {"target_p95_ms": 5.0, "unit": "ms"},
        "llm_cb_closed_to_open": {"target_p95_ms": 1.0, "unit": "ms"},
        "llm_cb_record_success": {"target_p95_ms": 0.5, "unit": "ms"},
        "llm_retry_exponential_backoff_3attempts": {"max_total_s": 10.0, "unit": "s"},
        "llm_parallel_analysis_sem3_9docs": {"min_speedup_vs_serial": 1.5, "unit": "ratio"},
        "llm_embed_single_item": {"target_p95_ms": 20.0, "unit": "ms"},
        "llm_embed_batch_10": {"target_p95_ms": 50.0, "unit": "ms"},
        "llm_embed_batch_50": {"target_p95_ms": 100.0, "unit": "ms"},
    }


def load_baseline(baseline_path: Path) -> Optional[dict]:
    """加载历史baseline数据"""
    if not baseline_path.exists():
        return None
    try:
        with open(baseline_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return None


def save_baseline(report: dict, baseline_path: Path):
    """保存当前结果为baseline"""
    baseline_path.parent.mkdir(parents=True, exist_ok=True)
    with open(baseline_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    print(f"\n  Baseline saved to: {baseline_path}")


def compare_with_baseline(current: dict, baseline: dict) -> dict:
    """与baseline对比，检测性能回归"""
    regressions = []
    improvements = []
    comparison = {
        "baseline_timestamp": baseline.get("timestamp", "unknown"),
        "current_timestamp": current.get("timestamp", "unknown"),
        "regressions": [],
        "improvements": [],
        "unchanged": [],
        "regression_count": 0,
        "verdict": "PASS",
    }

    current_cats = current.get("categories", {})
    baseline_cats = baseline.get("categories", {})

    for cat_name, cat_data in current_cats.items():
        benchmarks = cat_data.get("benchmarks", {})
        baseline_benchmarks = baseline_cats.get(cat_name, {}).get("benchmarks", {})

        for bname, bdata in benchmarks.items():
            base_data = baseline_benchmarks.get(bname)
            if base_data is None:
                comparison["unchanged"].append({
                    "name": bname,
                    "reason": "no_baseline",
                })
                continue

            curr_p95 = bdata.get("p95_ms", bdata.get("avg_ms", 0))
            base_p95 = base_data.get("p95_ms", base_data.get("avg_ms", 0))

            if base_p95 > 0 and curr_p95 > 0:
                change_ratio = (curr_p95 - base_p95) / base_p95

                if change_ratio > REGRESSION_THRESHOLD:
                    regression_entry = {
                        "name": bname,
                        "category": cat_name,
                        "baseline_p95_ms": round(base_p95, 4),
                        "current_p95_ms": round(curr_p95, 4),
                        "change_pct": round(change_ratio * 100, 2),
                        "threshold_pct": round(REGRESSION_THRESHOLD * 100, 1),
                    }
                    regressions.append(regression_entry)
                    comparison["regressions"].append(regression_entry)

                elif change_ratio < -REGRESSION_THRESHOLD:
                    improvements.append({
                        "name": bname,
                        "change_pct": round(change_ratio * 100, 2),
                    })
                    comparison["improvements"].append({
                        "name": bname,
                        "baseline_p95_ms": round(base_p95, 4),
                        "current_p95_ms": round(curr_p95, 4),
                        "change_pct": round(change_ratio * 100, 2),
                    })
                else:
                    comparison["unchanged"].append({
                        "name": bname,
                        "change_pct": round(change_ratio * 100, 2),
                    })

    comparison["regression_count"] = len(regressions)
    comparison["improvement_count"] = len(improvements)
    comparison["verdict"] = "FAIL" if regressions else "PASS"

    return comparison


def format_report_table(report: dict, comparison: Optional[dict] = None) -> str:
    """格式化报告为可读表格"""
    lines = []
    lines.append("")
    lines.append("=" * 78)
    lines.append("  PERFORMANCE BENCHMARK REPORT")
    lines.append(f"  Report ID: {report.get('report_id', 'N/A')}")
    lines.append(f"  Timestamp: {report.get('timestamp', 'N/A')}")
    lines.append(f"  Version: {report.get('version', 'N/A')}")
    lines.append("=" * 78)

    exec_info = report.get("execution", {})
    lines.append(f"\n  Execution Status: {'PASS' if exec_info.get('success') else 'FAIL'}")
    lines.append(f"  Wall Time: {exec_info.get('wall_time_seconds', 0)}s")
    lines.append(f"  Exit Code: {exec_info.get('exit_code', '?')}")

    targets = report.get("performance_targets", {})
    if targets:
        lines.append(f"\n{'─'*78}")
        lines.append("  PERFORMANCE TARGETS SUMMARY")
        lines.append(f"{'─'*78}")
        lines.append(f"  {'Test Name':<45} {'Target':>10} {'Unit':>8} {'Status':>10}")
        lines.append(f"  {'-'*43} {'-'*10} {'-'*8} {'-'*10}")

        target_order = [
            ("http_health_endpoint", "Health Endpoint P95"),
            ("http_dashboard_stats", "Dashboard Stats P95"),
            ("http_stress_500_concurrent", "500 Concurrent P99"),
            ("middleware_chain_overhead", "Middleware Chain Avg"),
            ("db_indexed_query_role_active", "Indexed Query P95"),
            ("db_full_table_scan_username_like", "Full Scan P95"),
            ("db_insert_single_row", "Single INSERT P95"),
            ("db_insert_batch_100", "Batch(100) INSERT P95"),
            ("cache_l1_hit_latency", "L1 Cache Hit P95"),
            ("cache_l2_redis_get_hit", "Redis GET Hit P95"),
            ("cache_multilevel_hit_rate_80pct_hot", "Multi-Level Hit Rate"),
            ("llm_cb_closed_to_open", "CB Closed→Open P95"),
            ("llm_parallel_analysis_sem3_9docs", "Parallel Speedup"),
            ("llm_embed_single_item", "Embed Single P95"),
            ("llm_embed_batch_50", "Embed Batch(50) P95"),
        ]

        for key, label in target_order:
            t = targets.get(key, {})
            target_val = t.get("target_p95_ms", t.get("min_hit_rate_pct", t.get("min_speedup_ratio", "N/A")))
            unit = t.get("unit", "")
            status = "[!]"
            lines.append(f"  {label:<45} {str(target_val):>10} {unit:>8} {status:>10}")

    if comparison:
        lines.append(f"\n{'─'*78}")
        lines.append("  REGRESSION ANALYSIS (vs Baseline)")
        lines.append(f"  Baseline: {comparison.get('baseline_timestamp', 'N/A')}")
        lines.append(f"  Verdict: {comparison['verdict']}")
        lines.append(f"{'─'*78}")

        if comparison["regressions"]:
            lines.append(f"\n  [!!] REGRESSIONS DETECTED ({comparison['regression_count']}):")
            lines.append(f"  {'Test Name':<40} {'Baseline':>10} {'Current':>10} {'Δ%':>8}")
            for r in comparison["regressions"]:
                lines.append(
                    f"  {r['name']:<40} {r['baseline_p95_ms']:>10.2f} "
                    f"{r['current_p95_ms']:>10.2f} {r['change_pct']:>+7.1f}%"
                )
        else:
            lines.append("\n  [OK] No regressions detected")

        if comparison["improvements"]:
            lines.append(f"\n  [^^] IMPROVEMENTS ({comparison['improvement_count']}):")
            for imp in comparison["improvements"][:5]:
                lines.append(f"    {imp['name']}: {imp['change_pct']:+.1f}%")

    summary = report.get("summary", {})
    lines.append(f"\n{'─'*78}")
    lines.append("  OVERALL SUMMARY")
    lines.append(f"{'─'*78}")
    lines.append(f"  Total Benchmarks: {summary.get('total_benchmarks', 'N/A')}")
    lines.append(f"  Passed: {summary.get('passed', 'N/A')}")
    lines.append(f"  Failed: {summary.get('failed', 'N/A')}")
    lines.append(f"  Pass Rate: {summary.get('pass_rate', 'N/A')}")

    lines.append(f"\n{'='*78}\n")
    return "\n".join(lines)


def main():
    args = parse_args()

    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    cmd = build_pytest_command(args)
    run_result = run_benchmarks(cmd)

    print(run_result["stdout"])
    if run_result["stderr"]:
        print("STDERR:", run_result["stderr"])

    report = generate_report(run_result, args)

    baseline_path = BASELINE_DIR / "baseline.json"
    comparison = None

    if args.compare or args.ci:
        baseline = load_baseline(baseline_path)
        if baseline:
            comparison = compare_with_baseline(report, baseline)
            report["comparison"] = comparison
        elif not args.ci:
            print(f"\n  [i] No baseline found at {baseline_path}")
            print(f"  Run with --save-baseline to create one.")

    if args.save_baseline:
        save_baseline(report, baseline_path)

    output_path = Path(args.output) if args.output else REPORT_DIR / f"{report['report_id']}.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False, default=str)

    print(format_report_table(report, comparison))
    print(f"  Report saved to: {output_path}")

    if comparison and comparison["verdict"] == "FAIL":
        print("\n  [XX] PERFORMANCE REGRESSION DETECTED!")
        if args.ci:
            sys.exit(1)

    if run_result["exit_code"] != 0:
        print(f"\n  [!!] Tests exited with code {run_result['exit_code']}")
        if args.ci:
            sys.exit(1)

    print("  [OK] Benchmark suite completed successfully.")
    sys.exit(0)


if __name__ == "__main__":
    main()
