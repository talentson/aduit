"""R228: 综合 smoke 测试 — 验证关键业务端点可访问。

用法:
    python -m scripts.smoke_test
    或: pytest scripts/test_smoke.py
"""
from __future__ import annotations

import asyncio
import sys
import time

import httpx


async def smoke_test(base_url: str = "http://127.0.0.1:8000") -> int:
    """R228: 端到端冒烟。"""
    print(f"🎯 冒烟测试: {base_url}")
    client = httpx.AsyncClient(base_url=base_url, timeout=10.0)
    failures: list[str] = []

    # ─── 1. 探针端点 ───
    for path in ["/api/_health_ping", "/healthz", "/readyz"]:
        try:
            r = await client.get(path)
            ok = 200 <= r.status_code < 500
            print(f"  {'✅' if ok else '❌'} {path} → {r.status_code}")
            if not ok:
                failures.append(path)
        except Exception as e:
            print(f"  ❌ {path} → {e}")
            failures.append(path)

    # ─── 2. 公开 API ───
    public_paths = [
        ("/api/v1/health", 200),
        ("/api/docs", 200),
        ("/api/openapi.json", 200),
    ]
    for path, expected in public_paths:
        try:
            r = await client.get(path)
            ok = r.status_code == expected
            print(f"  {'✅' if ok else '❌'} {path} → {r.status_code} (expected {expected})")
            if not ok:
                failures.append(f"{path}={r.status_code}")
        except Exception as e:
            print(f"  ❌ {path} → {e}")
            failures.append(path)

    # ─── 3. 鉴权端点(应 401 而非 500) ───
    auth_paths = ["/api/v1/audit/projects", "/api/v1/knowledge/", "/api/v1/admin/platform-stats"]
    for path in auth_paths:
        try:
            r = await client.get(path)
            ok = r.status_code in (401, 403)  # 鉴权失败是预期
            print(f"  {'✅' if ok else '❌'} {path} → {r.status_code} (expected 401/403)")
            if not ok:
                failures.append(f"{path}={r.status_code}")
        except Exception as e:
            print(f"  ❌ {path} → {e}")
            failures.append(path)

    # ─── 4. 性能基线 ───
    start = time.perf_counter()
    for _ in range(10):
        r = await client.get("/api/_health_ping")
        assert r.status_code == 200
    elapsed = (time.perf_counter() - start) * 1000
    avg_ms = elapsed / 10
    print(f"  ⏱️  /health_ping 10 次平均: {avg_ms:.2f}ms")
    if avg_ms > 100:
        failures.append(f"perf: {avg_ms:.2f}ms > 100ms")

    await client.aclose()

    if failures:
        print(f"\n❌ 失败: {len(failures)} 项")
        for f in failures:
            print(f"   - {f}")
        return 1
    print("\n✅ 全部通过")
    return 0


def main() -> int:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
    return asyncio.run(smoke_test(base))


if __name__ == "__main__":
    sys.exit(main())
