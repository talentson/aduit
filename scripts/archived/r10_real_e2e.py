"""R10 验收: 真实 uvicorn 进程端到端测试。

用法:
  1. 先启动 uvicorn: python -m uvicorn app.main:app --port 8124
  2. 然后跑: python scripts/r10_real_e2e.py

每个步骤都打 PASS/FAIL + 关键信息。
"""
import json
import sys
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8124"


def _request(method: str, path: str, body: dict | None = None, token: str | None = None, timeout: int = 30) -> tuple[int, dict]:
    url = BASE + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read())
        except Exception:
            payload = {}
        return e.code, payload


def main() -> int:
    print("=" * 70)
    print("R10 真实 uvicorn 端到端验收")
    print(f"目标: {BASE}")
    print("=" * 70)

    passed = 0
    failed = 0
    token = None

    # 1. health ping
    print("\n[1] GET /api/_health_ping ...", end=" ")
    t = time.time()
    try:
        code, body = _request("GET", "/api/_health_ping", timeout=5)
        if code == 200 and body.get("status") == "ok":
            print(f"PASS  ({int((time.time()-t)*1000)}ms)")
            passed += 1
        else:
            print(f"FAIL  status={code} body={body}")
            failed += 1
    except Exception as e:
        print(f"FAIL  {type(e).__name__}: {e}")
        failed += 1

    # 2. /api/v1/health/ready
    print("\n[2] GET /api/v1/health/ready ...", end=" ")
    t = time.time()
    try:
        code, body = _request("GET", "/api/v1/health/ready", timeout=10)
        if code == 200:
            data = body.get("data", {})
            checks = data.get("checks", {})
            print(f"PASS  status={data.get('status')} checks={list(checks.keys())} ({int((time.time()-t)*1000)}ms)")
            passed += 1
        else:
            print(f"FAIL  status={code}")
            failed += 1
    except Exception as e:
        print(f"FAIL  {type(e).__name__}: {e}")
        failed += 1

    # 3. login wrong
    print("\n[3] POST /api/v1/auth/login (wrong pwd) ...", end=" ")
    t = time.time()
    try:
        code, body = _request("POST", "/api/v1/auth/login",
                              {"username": "admin", "password": "WRONG-PWD-12345"},
                              timeout=5)
        if code == 401:
            print(f"PASS  (401 as expected, {int((time.time()-t)*1000)}ms)")
            passed += 1
        else:
            print(f"FAIL  expected 401 got {code}")
            failed += 1
    except Exception as e:
        print(f"FAIL  {type(e).__name__}: {e}")
        failed += 1

    # 4. login correct
    print("\n[4] POST /api/v1/auth/login (correct pwd) ...", end=" ")
    t = time.time()
    try:
        code, body = _request("POST", "/api/v1/auth/login",
                              {"username": "admin", "password": "Audit@2026!"},
                              timeout=10)
        if code == 200:
            data = body.get("data", {})
            token = data.get("access_token")
            user = data.get("user", {})
            print(f"PASS  user={user.get('username')} role={user.get('role')} token_len={len(token) if token else 0} ({int((time.time()-t)*1000)}ms)")
            passed += 1
        else:
            print(f"FAIL  status={code} body={body}")
            failed += 1
    except Exception as e:
        print(f"FAIL  {type(e).__name__}: {e}")
        failed += 1

    # 5. /me with token
    print("\n[5] GET /api/v1/auth/me (with token) ...", end=" ")
    t = time.time()
    try:
        code, body = _request("GET", "/api/v1/auth/me", token=token, timeout=5)
        if code == 200:
            data = body.get("data", {})
            print(f"PASS  user={data.get('username')} role={data.get('role')} ({int((time.time()-t)*1000)}ms)")
            passed += 1
        else:
            print(f"FAIL  status={code}")
            failed += 1
    except Exception as e:
        print(f"FAIL  {type(e).__name__}: {e}")
        failed += 1

    # 6. AI 分析
    print("\n[6] POST /api/v1/analysis/analyze ...", end=" ")
    t = time.time()
    try:
        code, body = _request("POST", "/api/v1/analysis/analyze",
                              {"document_text": "该项目存在化整为零规避招标,白条入账,涉及金额200万元。"},
                              token=token, timeout=30)
        if code == 200:
            data = body.get("data", {})
            issues = data.get("issues", [])
            print(f"PASS  issues={len(issues)} source={data.get('source')} ({int((time.time()-t)*1000)}ms)")
            passed += 1
        else:
            print(f"FAIL  status={code} body={str(body)[:200]}")
            failed += 1
    except Exception as e:
        print(f"FAIL  {type(e).__name__}: {e}")
        failed += 1

    # 7. 知识库搜索
    print("\n[7] GET /api/v1/knowledge/search ...", end=" ")
    t = time.time()
    try:
        code, body = _request("GET", "/api/v1/knowledge/search?q=test&limit=5",
                              token=token, timeout=10)
        if code in (200, 404):
            data = body.get("data", {}) if code == 200 else {}
            print(f"PASS  status={code} results={len(data.get('results', []))} ({int((time.time()-t)*1000)}ms)")
            passed += 1
        else:
            print(f"FAIL  status={code}")
            failed += 1
    except Exception as e:
        print(f"FAIL  {type(e).__name__}: {e}")
        failed += 1

    print("\n" + "=" * 70)
    print(f"R10 真实端到端: {passed} PASS / {failed} FAIL")
    print("=" * 70)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
