#!/usr/bin/env python3
"""E2E 端到端烟测脚本 - 一站式验证审计系统主链路。

测试流程:
  1. 等待 /api/v1/health/ 可达
  2. 登录 admin（口令见 `DEFAULT_ADMIN_PASSWORD`）拿 token
  3. /me 拿用户信息
  4. 创建项目
  5. 创建证据
  6. AI 分析(规则引擎)
  7. 生成报告(首次)
  8. 生成报告(二次,验证缓存 < 500ms)
  9. 限流测试(连续 6 次错误登录)
  10. /system/metrics 端点

退出码: 0=全通过, 1=有失败。

用法:
  # 默认 http://localhost:8000
  python scripts/e2e_smoke_test.py
  # 自定义 base URL
  python scripts/e2e_smoke_test.py --base http://localhost:9000
  # 等待超时(秒)
  python scripts/e2e_smoke_test.py --wait 60
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from typing import Any

from app.core.config import get_settings


def _admin_password() -> str:
    """口令不写死在这里：见 `app/core/config.py:7` 的约定（`DEFAULT_ADMIN_PASSWORD` → 本机 `data/.generated_admin_password`）."""
    return get_settings().default_admin_password

try:
    import requests
except ImportError:
    print("缺少 requests 库,请运行: pip install requests", file=sys.stderr)
    sys.exit(2)


# ─── 默认配置 ───
DEFAULT_BASE = "http://localhost:8000/api/v1"
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = _admin_password()


# ─── 测试结果收集 ───
results: list[tuple[str, bool, str]] = []


def step(name: str, ok: bool, detail: str = "") -> None:
    """记录一步测试结果。"""
    sym = "[OK]" if ok else "[FAIL]"
    print(f"  {sym} {name}: {detail}")
    results.append((name, ok, detail))


def wait_for_service(base: str, timeout: int = 30) -> bool:
    """等待服务 /health/ 可达。"""
    url = f"{base}/health/"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = requests.get(url, timeout=2)
            if r.status_code == 200 and r.json().get("code") == 0:
                return True
        except Exception:
            pass
        time.sleep(1)
    return False


# ─── 测试步骤 ───
def test_health(base: str) -> None:
    print("\n[1/10] 健康检查")
    try:
        r = requests.get(f"{base}/health/", timeout=5)
        body = r.json()
        ok = r.status_code == 200 and body.get("code") == 0
        step("GET /health/", ok, f"status={r.status_code} body.code={body.get('code')}")
    except Exception as e:
        step("GET /health/", False, f"异常: {e}")


def test_ready(base: str) -> None:
    print("\n[2/10] Readiness 端点(含完整 checks)")
    try:
        r = requests.get(f"{base}/health/ready", timeout=5)
        body = r.json()
        data = body.get("data", {})
        checks = data.get("checks", {}) if isinstance(data, dict) else {}
        ok = r.status_code in (200, 503) and "database" in checks and "llm" in checks and "embedding" in checks
        step(
            "GET /health/ready",
            ok,
            f"status={r.status_code} checks={list(checks.keys())}",
        )
    except Exception as e:
        step("GET /health/ready", False, f"异常: {e}")


def test_login(base: str) -> tuple[str | None, dict[str, str]]:
    """Round 14: 增强登录断言 - 检查 code=0、token、refresh_token、user 角色。"""
    print("\n[3/10] 登录 + 拿 token + 角色校验")
    try:
        r = requests.post(
            f"{base}/auth/login",
            json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD},
            timeout=5,
        )
        body = r.json()
        data = body.get("data", {}) if isinstance(body, dict) else {}
        token = data.get("access_token") if isinstance(data, dict) else None
        refresh = data.get("refresh_token") if isinstance(data, dict) else None
        user = data.get("user", {}) if isinstance(data, dict) else {}
        ok = (
            r.status_code == 200
            and body.get("code") == 0
            and bool(token)
            and len(token) > 50
            and bool(refresh)
            and user.get("username") == ADMIN_USERNAME
            and user.get("role") in ("admin", "superadmin")
        )
        step(
            "POST /auth/login",
            ok,
            f"status={r.status_code} token_len={len(token) if token else 0} role={user.get('role')}",
        )
        if not ok:
            return None, {}
        return token, {"Authorization": f"Bearer {token}"}
    except Exception as e:
        step("POST /auth/login", False, f"异常: {e}")
        return None, {}


def test_login_wrong_password(base: str) -> None:
    """Round 14: 错误密码必须返回 401 + 统一错误消息。"""
    try:
        r = requests.post(
            f"{base}/auth/login",
            json={"username": ADMIN_USERNAME, "password": "WrongPass@2026!"},
            timeout=5,
        )
        body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        ok = r.status_code == 401
        step(
            "POST /auth/login (错误密码 -> 401)",
            ok,
            f"status={r.status_code} msg={body.get('detail', 'N/A')}",
        )
    except Exception as e:
        step("错误密码测试", False, f"异常: {e}")


def test_refresh_token(base: str) -> None:
    """Round 14: 用 refresh_token 拿新 access_token。"""
    try:
        # 先登录拿 refresh
        r = requests.post(
            f"{base}/auth/login",
            json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD},
            timeout=5,
        )
        data = r.json().get("data", {})
        refresh = data.get("refresh_token")
        if not refresh:
            step("POST /auth/refresh", False, "无 refresh_token,跳过")
            return
        r2 = requests.post(
            f"{base}/auth/refresh",
            json={"refresh_token": refresh},
            timeout=5,
        )
        body2 = r2.json()
        new_token = body2.get("data", {}).get("access_token") if isinstance(body2.get("data"), dict) else None
        ok = r2.status_code == 200 and bool(new_token) and new_token != refresh
        step(
            "POST /auth/refresh",
            ok,
            f"status={r2.status_code} new_token_len={len(new_token) if new_token else 0}",
        )
    except Exception as e:
        step("刷新令牌测试", False, f"异常: {e}")


def test_me(base: str, headers: dict[str, str]) -> None:
    print("\n[4/10] /auth/me 当前用户")
    try:
        r = requests.get(f"{base}/auth/me", headers=headers, timeout=5)
        body = r.json()
        data = body.get("data", {}) if isinstance(body, dict) else {}
        ok = r.status_code == 200 and data.get("username") == ADMIN_USERNAME
        step("GET /auth/me", ok, f"status={r.status_code} user={data.get('username')}")
    except Exception as ase:
        step("GET /auth/me", False, f"异常: {ase}")


def test_request_id(base: str) -> None:
    print("\n[5/10] X-Request-ID 客户端传入")
    try:
        custom_rid = f"e2e-test-{uuid.uuid4().hex[:12]}"
        r = requests.get(
            f"{base}/health/ping",
            headers={"X-Request-ID": custom_rid},
            timeout=5,
        )
        rid_returned = r.headers.get("X-Request-ID", "")
        ok = r.status_code == 200 and rid_returned == custom_rid
        step("X-Request-ID 透传", ok, f"sent={custom_rid} returned={rid_returned}")
    except Exception as e:
        step("X-Request-ID 透传", False, f"异常: {e}")


def test_create_project(base: str, headers: dict[str, str]) -> str | None:
    print("\n[6/10] 创建项目 + 证据")
    project_id: str | None = None
    project_name = f"E2E测试-{uuid.uuid4().hex[:8]}"
    try:
        r = requests.post(
            f"{base}/projects/",
            json={"name": project_name, "description": "E2E 烟测"},
            headers=headers,
            timeout=10,
        )
        body = r.json()
        data = body.get("data", {}) if isinstance(body, dict) else {}
        project_id = data.get("id") if isinstance(data, dict) else None
        ok = r.status_code in (200, 201) and bool(project_id)
        step("POST /projects/", ok, f"status={r.status_code} id={project_id}")

        if project_id:
            r2 = requests.post(
                f"{base}/projects/{project_id}/evidences",
                json={
                    "issue": "该项目存在化整为零规避招标,白条入账,虚报工程量",
                    "regulation_basis": "《政府采购法》第二十八条",
                    "amount": 2000000.0,
                },
                headers=headers,
                timeout=10,
            )
            body2 = r2.json()
            ok2 = r2.status_code in (200, 201)
            step(
                "POST /projects/{id}/evidences",
                ok2,
                f"status={r2.status_code} evidence_id={body2.get('data', {}).get('id') if isinstance(body2.get('data'), dict) else 'N/A'}",
            )
    except Exception as e:
        step("创建项目/证据", False, f"异常: {e}")
    return project_id


def test_ai_analyze(base: str, headers: dict[str, str]) -> None:
    print("\n[7/10] AI 分析(规则引擎)")
    test_text = (
        "该项目存在化整为零规避招标,截留专项资金,白条入账,虚报工程量,涉及金额 200万元。"
    )
    try:
        r = requests.post(
            f"{base}/analysis/analyze",
            json={"document_text": test_text},
            headers=headers,
            timeout=30,
        )
        body = r.json()
        data = body.get("data", {}) if isinstance(body, dict) else {}
        issues = data.get("issues", []) if isinstance(data, dict) else []
        ok = r.status_code == 200 and len(issues) >= 1
        step(
            "POST /analysis/analyze",
            ok,
            f"status={r.status_code} issues={len(issues)} source={data.get('source') if isinstance(data, dict) else 'N/A'}",
        )
    except Exception as e:
        step("AI 分析", False, f"异常: {e}")


def test_ai_stream(base: str, headers: dict[str, str]) -> None:
    print("\n[7.5/10] AI 流式分析(首包 < 3s)")
    test_text = "该项目超概算,化整为零规避招标,白条入账,虚报工程量"
    try:
        t0 = time.time()
        r = requests.post(
            f"{base}/analysis/stream",
            json={"document_text": test_text},
            headers=headers,
            timeout=30,
            stream=True,
        )
        first_chunk_time = None
        for line in r.iter_lines():
            if line:
                first_chunk_time = time.time() - t0
                break
        ok = r.status_code == 200 and first_chunk_time is not None and first_chunk_time < 3.0
        step(
            "POST /analysis/stream (SSE)",
            ok,
            f"status={r.status_code} first_chunk={first_chunk_time:.2f}s" if first_chunk_time else "no chunk",
        )
    except Exception as e:
        step("AI 流式分析", False, f"异常: {e}")


def test_report_generate(base: str, headers: dict[str, str], project_id: str | None) -> None:
    print("\n[8/10] 生成报告 + 缓存验证")
    if not project_id:
        step("生成报告", False, "无 project_id,跳过")
        return
    try:
        # 首次
        t0 = time.time()
        r1 = requests.post(
            f"{base}/reports/generate",
            json={"project_id": project_id},
            headers=headers,
            timeout=15,
        )
        first_ms = int((time.time() - t0) * 1000)
        ok1 = r1.status_code == 200
        step("POST /reports/generate (首次)", ok1, f"status={r1.status_code} {first_ms}ms")

        # 二次(应命中缓存)
        t0 = time.time()
        r2 = requests.post(
            f"{base}/reports/generate",
            json={"project_id": project_id},
            headers=headers,
            timeout=15,
        )
        second_ms = int((time.time() - t0) * 1000)
        ok2 = r2.status_code == 200 and second_ms < 500
        step(
            "POST /reports/generate (二次/缓存)",
            ok2,
            f"status={r2.status_code} {second_ms}ms (期望 < 500ms)",
        )
    except Exception as e:
        step("生成报告", False, f"异常: {e}")


def test_rate_limit(base: str) -> None:
    print("\n[9/10] 限流测试(连续 6 次错误登录)")
    fail_count = 0
    try:
        for _i in range(6):
            r = requests.post(
                f"{base}/auth/login",
                json={"username": "wrong_user_xxx", "password": "wrong_pass_xxx"},
                timeout=5,
            )
            if r.status_code == 429:
                fail_count += 1
        # 期望至少 1 次 429(TIER_LOGIN = 5/minute)
        ok = fail_count >= 1
        step("Rate limit 生效", ok, f"6 次请求后 {fail_count} 次 429")
    except Exception as e:
        step("限流测试", False, f"异常: {e}")


def test_metrics(base: str) -> None:
    print("\n[10/10] /system/metrics Prometheus 端点")
    try:
        r = requests.get(f"{base}/system/metrics", timeout=5)
        ok = (
            r.status_code == 200
            and "http_requests_total" in r.text
            and "process_uptime_seconds" in r.text
        )
        snippet = "\n".join(r.text.splitlines()[:5])
        step("GET /system/metrics", ok, f"status={r.status_code}\n  预览: {snippet[:200]}")
    except Exception as e:
        step("Metrics", False, f"异常: {e}")


# ─── 主入口 ───
def main() -> int:
    parser = argparse.ArgumentParser(description="审计系统 E2E 烟测")
    parser.add_argument("--base", default=DEFAULT_BASE, help="API base URL")
    parser.add_argument("--wait", type=int, default=30, help="等待服务启动的超时(秒)")
    args = parser.parse_args()

    print("=" * 60)
    print("  Audit System - E2E 烟测")
    print(f"  Base URL: {args.base}")
    print(f"  等待超时: {args.wait}s")
    print("=" * 60)

    # 0. 等待服务启动
    print(f"\n[0/10] 等待 {args.base}/health/ 可达...")
    if not wait_for_service(args.base, timeout=args.wait):
        step("服务启动", False, f"等待 {args.wait}s 后仍不可达")
        return 1
    step("服务就绪", True, "health/ 返回 200")

    # 1-10
    test_health(args.base)
    test_ready(args.base)
    token, headers = test_login(args.base)
    test_login_wrong_password(args.base)
    if token:
        test_me(args.base, headers)
        test_refresh_token(args.base)
    test_request_id(args.base)
    project_id = test_create_project(args.base, headers) if token else None
    test_ai_analyze(args.base, headers) if token else None
    test_ai_stream(args.base, headers) if token else None
    test_report_generate(args.base, headers, project_id)
    test_rate_limit(args.base)
    test_metrics(args.base)

    # 总结
    total = len(results)
    passed = sum(1 for _, ok, _ in results if ok)
    failed = total - passed
    print("\n" + "=" * 60)
    print(f"  总结: {passed}/{total} 通过" + (f", {failed} 失败" if failed else ""))
    print("=" * 60)

    if failed:
        print("\n失败项:")
        for name, ok, detail in results:
            if not ok:
                print(f"  [FAIL] {name}: {detail}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
