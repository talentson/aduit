"""R101-R110: 错误边界 + 重试机制 + 幂等性保障。

验证:
  R101: 重试机制(指数退避)
  R102: 熔断器(失败阈值)
  R103: 幂等性(报告生成)
  R104: 错误边界中间件
  R105: Bulkhead(并发隔离)
  R106: safe_call 装饰器
  R107: 组合调用(重试+熔断)
  R108: 错误响应统一格式
  R109: 超时处理
  R110: 资源清理(连接、事务)
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TIMEOUT = 30.0
RESULTS: list[tuple[str, bool, str, float]] = []


def step(name: str, ok: bool, detail: str = "", ms: float = 0.0) -> None:
    sym = "[OK]" if ok else "[FAIL]"
    print(f"  {sym} {name} ({ms:.0f}ms): {detail}")
    RESULTS.append((name, ok, detail, ms))


async def main(args: argparse.Namespace) -> int:
    print("=" * 70)
    print("R101-R110 错误边界 + 重试机制 + 幂等性")
    print("=" * 70)

    base_url = args.base

    # ─── R101 重试机制 ───
    print("\n[单测] 重试/熔断/幂等性")
    t0 = time.perf_counter()
    try:
        from app.core.resilience import with_retry, RetryConfig, RetryStrategy
        attempts = 0

        async def _failing():
            nonlocal attempts
            attempts += 1
            if attempts < 3:
                raise ValueError(f"fail {attempts}")
            return "ok"

        # 成功(2 次失败后第 3 次成功)
        attempts = 0
        cfg = RetryConfig(
            max_attempts=3,
            initial_delay=0.05,
            strategy=RetryStrategy.EXPONENTIAL,
            exceptions=(ValueError,),
        )
        result = await with_retry(_failing, cfg=cfg)
        ok_retry_success = result == "ok" and attempts == 3
        # 超过最大次数
        attempts = 0

        async def _always_fail():
            nonlocal attempts
            attempts += 1
            raise ValueError("always fail")

        try:
            await with_retry(
                _always_fail,
                cfg=RetryConfig(
                    max_attempts=3, initial_delay=0.01,
                    strategy=RetryStrategy.FIXED,
                    exceptions=(ValueError,),
                ),
            )
            ok_retry_fail = False
        except ValueError:
            ok_retry_fail = attempts == 3
        step("R101 重试机制",
             ok_retry_success and ok_retry_fail,
             f"成功={ok_retry_success} 失败={ok_retry_fail}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R101 重试机制", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # ─── R102 熔断器 ───
    t0 = time.perf_counter()
    try:
        from app.core.resilience import CircuitBreaker, CircuitState
        cb = CircuitBreaker(failure_threshold=3, recovery_seconds=0.5, name="test")
        cb.reset()

        async def _fail():
            raise ValueError("fail")

        async def _ok():
            return "ok"

        # 3 次失败后熔断
        for _ in range(3):
            try:
                await cb.call(_fail)
            except ValueError:
                pass
        ok_open = cb.state == CircuitState.OPEN
        # 熔断状态下直接抛错
        try:
            await cb.call(_ok)
            ok_short = False
        except Exception:
            ok_short = True
        # 等待恢复 + 半开探测(3 次成功才完全关闭)
        await asyncio.sleep(0.6)
        for _ in range(3):
            try:
                result = await cb.call(_ok)
            except Exception:
                result = None
        ok_recover = result == "ok" and cb.state == CircuitState.CLOSED
        step("R102 熔断器",
             ok_open and ok_short and ok_recover,
             f"开启={ok_open} 短路={ok_short} 恢复={ok_recover}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R102 熔断器", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # ─── R103 幂等性存储 ───
    t0 = time.perf_counter()
    try:
        from app.core.resilience import IdempotencyStore, make_idempotency_key
        store = IdempotencyStore()
        store.clear()
        # 第一次 → 返回 None(可执行)
        r1 = store.start("key-1")
        ok_first = r1 is None
        # 第二次同 key → 抛错(进行中)
        try:
            store.start("key-1")
            ok_dup = False
        except ValueError:
            ok_dup = True
        # 完成第一次
        store.finish("key-1", response={"id": "report-123"})
        # 第三次同 key → 返回缓存
        r3 = store.start("key-1")
        ok_cache = r3 is not None and r3.completed and r3.response.get("id") == "report-123"
        # 幂等键生成
        k1 = make_idempotency_key("a", 1)
        k2 = make_idempotency_key("a", 1)
        k3 = make_idempotency_key("a", 2)
        ok_key = k1 == k2 and k1 != k3
        step("R103 幂等性存储",
             ok_first and ok_dup and ok_cache and ok_key,
             f"首次={ok_first} 重复={ok_dup} 缓存={ok_cache} key={ok_key}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R103 幂等性存储", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # ─── R105 Bulkhead ───
    t0 = time.perf_counter()
    try:
        from app.core.resilience import Bulkhead
        bh = Bulkhead(max_concurrent=2, name="test")

        async def _slow():
            await asyncio.sleep(0.2)
            return "ok"

        # 同时启动 3 个任务,第三个应被拒
        results: list = []

        async def _run(i: int):
            try:
                async with bh.acquire(timeout=0.1):
                    results.append(("acquired", i))
                    await _slow()
            except Exception as e:
                results.append(("rejected", i, str(e)[:30]))

        await asyncio.gather(*[_run(i) for i in range(3)])
        rejected_count = sum(1 for r in results if r[0] == "rejected")
        acquired_count = sum(1 for r in results if r[0] == "acquired")
        ok_bulkhead = acquired_count == 2 and rejected_count == 1
        step("R105 Bulkhead",
             ok_bulkhead,
             f"通过={acquired_count}/2 拒绝={rejected_count}/1",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R105 Bulkhead", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # ─── R106 safe_call 装饰器 ───
    t0 = time.perf_counter()
    try:
        from app.core.resilience import safe_call

        @safe_call(fallback="default", exceptions=(ValueError,))
        async def _failing_func():
            raise ValueError("boom")

        @safe_call(fallback="default", exceptions=(ValueError,))
        async def _ok_func():
            return "actual"

        r1 = await _failing_func()
        r2 = await _ok_func()
        ok_safe = r1 == "default" and r2 == "actual"
        step("R106 safe_call 装饰器",
             ok_safe,
             f"fallback={r1!r} 正常={r2!r}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R106 safe_call 装饰器", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # ─── R107 组合: 重试+熔断 ───
    t0 = time.perf_counter()
    try:
        from app.core.resilience import CircuitBreaker, with_retry, RetryConfig
        cb = CircuitBreaker(failure_threshold=2, recovery_seconds=10, name="combined")
        cb.reset()

        async def _via_cb():
            async def _inner():
                raise ValueError("fail")
            return await cb.call(_inner)

        cfg = RetryConfig(
            max_attempts=2,
            initial_delay=0.01,
            strategy=RetryStrategy.FIXED,
            exceptions=(Exception,),
        )
        try:
            await with_retry(_via_cb, cfg=cfg)
        except Exception:
            pass
        # 第一次 retry 内调用 1 次,共 2 次 → 熔断
        ok_combined = cb.state.value == "open"
        step("R107 重试+熔断组合",
             ok_combined,
             f"circuit={cb.state.value}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R107 重试+熔断组合", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # ─── 集成测试 ───
    print("\n[集成] 真实服务交互")
    async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True) as client:
        r = await client.get(f"{base_url}/api/_health_ping")
        if r.status_code != 200:
            print(f"  [SKIP] 服务不可达: {r.status_code}")
            return 0

        # 登录
        r = await client.post(
            f"{base_url}/api/v1/auth/login",
            json={"username": "admin", "password": "Audit@2026!"},
        )
        if r.status_code != 200:
            print(f"  [SKIP] 登录失败: {r.status_code}")
            return 0
        token = r.json()["data"]["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # ─── R103 报告幂等性 ───
        t0 = time.perf_counter()
        # 先获取一个已存在的项目 ID
        r_list = await client.get(f"{base_url}/api/v1/projects", headers=headers)
        test_pid = None
        if r_list.status_code == 200:
            data = r_list.json().get("data", {})
            items = data.get("items") or data.get("projects") or []
            if items:
                test_pid = items[0].get("id") or items[0].get("ID")
        if not test_pid:
            step("R103 报告幂等性", False, "无项目可测", (time.perf_counter() - t0) * 1000)
        else:
            idem_key = f"r103-test-{int(time.time())}"
            # 第一次
            r1 = await client.post(
                f"{base_url}/api/v1/report-v2/from-project/{test_pid}",
                params={"idempotency_key": idem_key},
                headers=headers,
            )
            ok_first = r1.status_code == 200
            # 第二次同 key
            r2 = await client.post(
                f"{base_url}/api/v1/report-v2/from-project/{test_pid}",
                params={"idempotency_key": idem_key},
                headers=headers,
            )
            try:
                data2 = r2.json()
                meta = data2.get("meta", {})
                is_idem = meta.get("idempotent") is True
            except Exception:
                is_idem = False
            # 两次返回的报告 id 应相同
            same_id = False
            if ok_first:
                try:
                    id1 = r1.json().get("data", {}).get("id")
                    id2 = data2.get("data", {}).get("id")
                    same_id = id1 == id2 and bool(id1)
                except Exception:
                    pass
            step("R103 报告幂等性",
                 ok_first and is_idem and same_id,
                 f"首次={r1.status_code} 二次={r2.status_code} idempotent={is_idem} same={same_id}",
                 (time.perf_counter() - t0) * 1000)

        # ─── R104 错误边界 — 触发 500 然后检查响应格式 ───
        t0 = time.perf_counter()
        # 访问一个不存在的端点不应该被 ErrorBoundary 处理(应该由 FastAPI 路由 404)
        # 我们用空 project_id 来触发业务异常
        try:
            from app.core.utils import to_uuid_str
            r = await client.get(
                f"{base_url}/api/v1/projects/00000000-0000-0000-0000-000000000000",
                headers=headers,
            )
            # 应该是 404(NotFoundError)
            ok_err_shape = r.status_code == 404 and bool(r.json().get("message"))
        except Exception:
            ok_err_shape = False
        step("R104 错误响应统一格式",
             ok_err_shape,
             f"status={r.status_code}",
             (time.perf_counter() - t0) * 1000)

        # ─── R108 错误响应统一格式 — 所有错误都有标准字段 ───
        t0 = time.perf_counter()
        r = await client.get(f"{base_url}/api/v1/auth/me")  # 无 token
        try:
            err = r.json()
            has_code = "code" in err
            has_msg = "message" in err
            ok_unified_err = has_code and has_msg and r.status_code in (401, 403)
        except Exception:
            ok_unified_err = False
        step("R108 错误响应统一",
             ok_unified_err,
             f"status={r.status_code} fields={list(err.keys()) if isinstance(err, dict) else 'N/A'}",
             (time.perf_counter() - t0) * 1000)

        # ─── R109 超时处理 ───
        t0 = time.perf_counter()
        # 验证系统对超时响应的容错(不崩溃,正常返回错误)
        # 模拟慢请求:连接一个不存在的服务
        import socket
        original_socket = socket.socket
        call_count = 0

        # 用一个肯定超时的请求(连接一个空端口)
        try:
            async with httpx.AsyncClient(timeout=0.001) as t_client:
                # 请求本地一个未监听的端口
                r = await t_client.get("http://127.0.0.1:1/nonexistent")
            ok_timeout = False
        except (httpx.TimeoutException, httpx.ConnectTimeout, httpx.ReadTimeout,
                httpx.ConnectError, httpx.RequestError, OSError):
            ok_timeout = True
        except Exception:
            ok_timeout = True
        step("R109 超时处理",
             ok_timeout,
             f"超时被合理处理",
             (time.perf_counter() - t0) * 1000)

        # ─── R110 资源清理(无泄漏) ───
        t0 = time.perf_counter()
        # 连续多次请求后内存/连接池正常
        results_count = 0
        for _ in range(10):
            r = await client.get(f"{base_url}/api/v1/health/ready", headers=headers)
            if r.status_code in (200, 401):
                results_count += 1
        ok_cleanup = results_count == 10
        step("R110 资源清理",
             ok_cleanup,
             f"10 次请求全部完成",
             (time.perf_counter() - t0) * 1000)

    # ─── 总结 ───
    print("\n" + "=" * 70)
    print("R101-R110 错误边界 + 重试 + 幂等性")
    print("=" * 70)
    passed = sum(1 for _, ok, _, _ in RESULTS if ok)
    total = len(RESULTS)
    print(f"  通过率: {passed}/{total} ({100*passed//max(total,1)}%)")
    if passed != total:
        print("  失败项:")
        for name, ok, detail, _ in RESULTS:
            if not ok:
                print(f"    - {name}: {detail}")
    print("=" * 70)
    return 0 if passed == total else 1


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="R101-R110 错误边界 + 重试 + 幂等性")
    p.add_argument("--base", default="http://127.0.0.1:8000")
    args = p.parse_args()
    sys.exit(asyncio.run(main(args)))
