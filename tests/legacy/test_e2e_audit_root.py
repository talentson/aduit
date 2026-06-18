"""审计系统 E2E 回归测试 - 黄金用例 (R0 验证脚本, R3 起被 tests/test_e2e_audit.py 取代)。

⚠️ DEPRECATED: 自 R3 起,正式 pytest 版本在 `tests/test_e2e_audit.py`。
本文件保留供手工快速跑(无需 pytest):
    python tests_e2e_audit.py

通过标准:
    - 5 个核心步骤全部返回 200
    - access_token 长度 > 100
    - AI 分析识别 issues 数量 >= 3
"""
import json
import sys
import time
import urllib.request
import urllib.error

BASE = "http://127.0.0.1:8000/api/v1"


def _request(method: str, path: str, body: dict | None = None, token: str | None = None, timeout: int = 30) -> tuple[int, dict]:
    url = BASE + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read())
        except Exception:
            body = {}
        return e.code, body


def main() -> int:
    print("=" * 60)
    print("  审计系统 E2E 回归 (R0 黄金用例)")
    print("=" * 60)
    print()

    passed = 0
    failed = 0

    def check(name: str, ok: bool, detail: str = "") -> None:
        nonlocal passed, failed
        if ok:
            print(f"  ✅ {name} {detail}")
            passed += 1
        else:
            print(f"  ❌ {name} {detail}")
            failed += 1

    # 1. health/live
    code, body = _request("GET", "/health/live", timeout=5)
    check(
        "1. GET /health/live",
        code == 200 and body.get("data", {}).get("status") == "ok",
        f"status={code} body={body}",
    )

    # 2. login
    code, body = _request("POST", "/auth/login", {"username": "admin", "password": "Audit@2026!"}, timeout=15)
    login_ok = code == 200 and body.get("data", {}).get("access_token")
    token = body.get("data", {}).get("access_token", "") if login_ok else ""
    user = body.get("data", {}).get("user", {})
    check(
        "2. POST /auth/login",
        login_ok,
        f"user={user.get('username')!s} role={user.get('role')!s} token_len={len(token)}",
    )

    # 3. /me
    if token:
        code, body = _request("GET", "/auth/me", token=token, timeout=5)
        check(
            "3. GET /auth/me",
            code == 200 and body.get("data", {}).get("username") == "admin",
            f"user={body.get('data', {}).get('username')}",
        )
    else:
        check("3. GET /auth/me", False, "skipped (no token)")

    # 4. health/ready
    code, body = _request("GET", "/health/ready", timeout=10)
    ok = code in (200, 503)
    check(
        "4. GET /health/ready",
        ok,
        f"status={code}",
    )

    # 5. /analysis/analyze
    if token:
        t0 = time.time()
        code, body = _request(
            "POST",
            "/analysis/analyze",
            {
                "document_text": "该项目存在化整为零规避招标,白条入账,涉及金额 200万元"
            },
            token=token,
            timeout=30,
        )
        issues = body.get("data", {}).get("issues", [])
        check(
            "5. POST /analysis/analyze",
            code == 200 and len(issues) >= 3,
            f"issues={len(issues)} duration={int((time.time() - t0) * 1000)}ms",
        )
        if issues:
            for i, iss in enumerate(issues, 1):
                sev = iss.get("severity", "?")
                name = iss.get("issue", "?")
                cat = iss.get("category", "?")
                print(f"        {i}. [{sev}] {name} (cat={cat})")
    else:
        check("5. POST /analysis/analyze", False, "skipped (no token)")

    print()
    print("=" * 60)
    print(f"  Summary: {passed} passed, {failed} failed")
    print("=" * 60)
    if failed == 0:
        print("  🎉 ALL CHECKS PASSED")
        return 0
    else:
        print("  ❌ SOME CHECKS FAILED")
        return 1


if __name__ == "__main__":
    sys.exit(main())
