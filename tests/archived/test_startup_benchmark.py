"""
Startup Performance Benchmark Test
Compares original vs optimized startup times
"""

import os
import sys
import time
import json
import tracemalloc
from pathlib import Path
from typing import Dict, Any

PROJECT_ROOT = Path(__file__).parent
os.chdir(PROJECT_ROOT)
sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("HF_HUB_DISABLE_SSL_VERIFICATION", "true")
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")


def measure_optimized_startup() -> Dict[str, Any]:
    """Measure optimized startup time"""
    start_time = time.time()
    tracemalloc.start()

    try:
        from app.core.optimized_bootstrap import initialize_system_optimized

        result = initialize_system_optimized()

        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        return {
            "startup_time": result.get("total_time", time.time() - start_time),
            "peak_memory_mb": peak / (1024 * 1024),
            "current_memory_mb": current / (1024 * 1024),
            "status": "success",
            "details": result,
        }
    except Exception as e:
        tracemalloc.stop()
        return {
            "startup_time": time.time() - start_time,
            "status": "failed",
            "error": str(e),
        }


def measure_lazy_loading() -> Dict[str, Any]:
    """Measure lazy loading performance"""
    results = {}

    try:
        from app.services.optimized_rule_engine import optimized_rule_engine

        start = time.time()
        status = optimized_rule_engine.get_status()
        results["rule_engine_proxy_created"] = time.time() - start
        results["rule_engine_loaded"] = status.get("loaded", False)

        if not status.get("loaded", False):
            start = time.time()
            rules = optimized_rule_engine.get_all_rules()
            results["rule_engine_first_use_time"] = time.time() - start
            results["rule_engine_rules_count"] = len(rules)
    except Exception as e:
        results["rule_engine_error"] = str(e)

    try:
        from app.ai.optimized_service import lazy_ai_service

        start = time.time()
        status = lazy_ai_service.get_status()
        results["ai_service_proxy_created"] = time.time() - start
        results["ai_service_initialized"] = status.get("initialized", False)
    except Exception as e:
        results["ai_service_error"] = str(e)

    return results


def run_benchmark() -> Dict[str, Any]:
    """Run full benchmark"""
    print("=" * 70)
    print("STARTUP PERFORMANCE BENCHMARK")
    print("=" * 70)

    results = {
        "timestamp": time.time(),
        "optimized": {},
        "lazy_loading": {},
    }

    print("\n1. Measuring optimized startup...")
    optimized = measure_optimized_startup()
    results["optimized"] = optimized
    print(f"   Optimized startup time: {optimized.get('startup_time', 0):.3f}s")
    print(f"   Peak memory: {optimized.get('peak_memory_mb', 0):.2f} MB")

    print("\n2. Measuring lazy loading...")
    lazy = measure_lazy_loading()
    results["lazy_loading"] = lazy
    print(f"   Rule engine proxy creation: {lazy.get('rule_engine_proxy_created', 0):.3f}s")
    print(f"   AI service proxy creation: {lazy.get('ai_service_proxy_created', 0):.3f}s")

    if optimized.get("status") == "success":
        print("\n" + "=" * 70)
        print("BENCHMARK RESULTS")
        print("=" * 70)
        print(f"Optimized startup time:   {optimized.get('startup_time', 0):.3f}s")
        print(f"Peak memory:              {optimized.get('peak_memory_mb', 0):.2f} MB")

    print("\n" + "=" * 70)
    return results


if __name__ == "__main__":
    results = run_benchmark()

    output_path = PROJECT_ROOT / "startup_benchmark.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, default=str)
    print(f"\nResults saved to: {output_path}")
