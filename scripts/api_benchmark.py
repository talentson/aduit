"""API压力测试 - 使用 concurrent.futures 并发测试关键端点"""
import json
import os
import statistics
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.request import Request, urlopen

BASE_URL = "http://localhost:4080"
ENDPOINTS = [
    ("GET", "/health"),
    ("GET", "/api/dashboard/metrics"),
    ("GET", "/api/audit/projects"),
    ("GET", "/api/knowledge/entries"),
    ("GET", "/api/documents"),
]
CONCURRENT_USERS = 10
REQUESTS_PER_ENDPOINT = 50


def measure_endpoint(method, path):
    url = f"{BASE_URL}{path}"
    times = []
    errors = []

    for _ in range(REQUESTS_PER_ENDPOINT // CONCURRENT_USERS):
        with ThreadPoolExecutor(max_workers=CONCURRENT_USERS) as pool:
            futures = [pool.submit(lambda: _send(method, url)) for _ in range(CONCURRENT_USERS)]
            for f in as_completed(futures):
                result = f.result()
                if isinstance(result, float):
                    times.append(result)
                else:
                    errors.append(result)

    times.sort()
    return {
        "endpoint": f"{method} {path}",
        "requests": len(times),
        "errors": len(errors),
        "p50": times[len(times) // 2] if times else 0,
        "p90": times[int(len(times) * 0.9)] if times else 0,
        "p99": times[int(len(times) * 0.99)] if times else 0,
        "avg": statistics.mean(times) if times else 0,
        "min": min(times) if times else 0,
        "max": max(times) if times else 0,
    }


def _send(method, url):
    try:
        req = Request(url, method=method)
        start = time.time()
        with urlopen(req, timeout=10) as resp:
            resp.read()
        return (time.time() - start) * 1000
    except Exception as e:
        return str(e)


def main():
    print("API Performance Benchmark")
    print(f"Base URL: {BASE_URL}")
    print(f"Concurrent: {CONCURRENT_USERS}, Requests: {REQUESTS_PER_ENDPOINT}")
    print("=" * 60)

    results = []
    for method, path in ENDPOINTS:
        print(f"\nTesting {method} {path}...")
        result = measure_endpoint(method, path)
        results.append(result)
        print(f"  P50: {result['p50']:.1f}ms, P90: {result['p90']:.1f}ms, P99: {result['p99']:.1f}ms")
        print(f"  Avg: {result['avg']:.1f}ms, Errors: {result['errors']}")

    os.makedirs('reports/baseline', exist_ok=True)
    with open('reports/baseline/api_benchmark.json', 'w') as f:
        json.dump({"timestamp": time.strftime("%Y-%m-%d %H:%M:%S"), "results": results}, f, indent=2)

    print("\nResults saved to reports/baseline/api_benchmark.json")


if __name__ == '__main__':
    main()
