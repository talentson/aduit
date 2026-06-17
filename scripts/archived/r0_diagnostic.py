"""R0 端到端诊断脚本 - 不修改代码,客观记录现状。

执行内容:
  1. create_app() - 验证应用可创建
  2. TestClient lifespan - 验证启动序列完整
  3. /api/_health_ping - 无依赖探针
  4. /api/v1/health/live - 业务探针
  5. /api/v1/health/ready - 数据库 + 缓存就绪检查
  6. /api/v1/auth/login (错误密码) - 401
  7. /api/v1/auth/login (正确密码) - 200 + token
  8. /api/v1/auth/me (无 token) - 401
  9. /api/v1/auth/me (有 token) - 200

每个步骤都打印 PASS/FAIL + 关键信息。
"""
import os
import sys
import tempfile
from pathlib import Path

# 1. 隔离临时目录,避免污染项目 data/
tmpdir = tempfile.mkdtemp(prefix="audit_r0_")
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{tmpdir}/test.db"
os.environ["CHROMA_PERSIST_DIR"] = f"{tmpdir}/chroma"
os.environ["UPLOAD_DIR"] = f"{tmpdir}/uploads"
os.environ["LOG_LEVEL"] = "WARNING"
os.environ["ENV"] = "test"
os.environ["SKIP_STARTUP_LOCK"] = "1"

# 项目根加入 path (脚本在 scripts/, 要回退到项目根)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

print("=" * 70)
print("R0 诊断: 启动后端 + 登录流程")
print("=" * 70)

# 清空 lru_cache
from app.core.config import get_settings
get_settings.cache_clear()

from app.core.container import reset_container
reset_container()

# 1. create_app
print("\n[1/9] create_app() ...", end=" ")
try:
    from app.main import create_app
    app = create_app()
    print(f"PASS  (title={app.title})")
except Exception as e:
    print(f"FAIL  {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# 2-9. TestClient with lifespan
print("\n[2-9/9] 启动 TestClient + 端到端测试 ...")
from fastapi.testclient import TestClient

failed = 0
passed = 0
results = []

with TestClient(app) as c:
    # 2. _health_ping
    print("\n[2] GET /api/_health_ping ...", end=" ")
    try:
        r = c.get("/api/_health_ping")
        if r.status_code == 200 and r.json().get("status") == "ok":
            print(f"PASS  ({r.json()})")
            passed += 1
        else:
            print(f"FAIL  status={r.status_code} body={r.text[:200]}")
            failed += 1
    except Exception as e:
        print(f"FAIL  {type(e).__name__}: {e}")
        failed += 1

    # 3. /api/v1/health/live
    print("\n[3] GET /api/v1/health/live ...", end=" ")
    try:
        r = c.get("/api/v1/health/live")
        if r.status_code == 200:
            print(f"PASS  body={r.json()}")
            passed += 1
        else:
            print(f"FAIL  status={r.status_code} body={r.text[:200]}")
            failed += 1
    except Exception as e:
        print(f"FAIL  {type(e).__name__}: {e}")
        failed += 1

    # 4. /api/v1/health/ready
    print("\n[4] GET /api/v1/health/ready ...", end=" ")
    try:
        r = c.get("/api/v1/health/ready")
        if r.status_code == 200:
            print(f"PASS  body={r.json()}")
            passed += 1
        else:
            print(f"FAIL  status={r.status_code} body={r.text[:200]}")
            failed += 1
    except Exception as e:
        print(f"FAIL  {type(e).__name__}: {e}")
        failed += 1

    # 5. login wrong password
    print("\n[5] POST /api/v1/auth/login (wrong pwd) ...", end=" ")
    try:
        r = c.post("/api/v1/auth/login", json={"username": "admin", "password": "wrong-password-12345"})
        if r.status_code == 401:
            print(f"PASS  (401 as expected)")
            passed += 1
        else:
            print(f"FAIL  expected 401 got {r.status_code} body={r.text[:200]}")
            failed += 1
    except Exception as e:
        print(f"FAIL  {type(e).__name__}: {e}")
        failed += 1

    # 6. login success
    print("\n[6] POST /api/v1/auth/login (correct pwd) ...", end=" ")
    token = None
    try:
        s = get_settings()
        r = c.post("/api/v1/auth/login", json={"username": s.default_admin_username, "password": s.default_admin_password})
        if r.status_code == 200:
            data = r.json()["data"]
            token = data.get("access_token")
            if token:
                print(f"PASS  (token len={len(token)})")
                passed += 1
            else:
                print(f"FAIL  no access_token in response: {r.json()}")
                failed += 1
        else:
            print(f"FAIL  status={r.status_code} body={r.text[:300]}")
            failed += 1
    except Exception as e:
        print(f"FAIL  {type(e).__name__}: {e}")
        failed += 1

    # 7. /me without token
    print("\n[7] GET /api/v1/auth/me (no token) ...", end=" ")
    try:
        r = c.get("/api/v1/auth/me")
        if r.status_code == 401:
            print(f"PASS  (401 as expected)")
            passed += 1
        else:
            print(f"FAIL  expected 401 got {r.status_code} body={r.text[:200]}")
            failed += 1
    except Exception as e:
        print(f"FAIL  {type(e).__name__}: {e}")
        failed += 1

    # 8. /me with token
    print("\n[8] GET /api/v1/auth/me (with token) ...", end=" ")
    try:
        if not token:
            print("SKIP  (no token from step 6)")
        else:
            r = c.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
            if r.status_code == 200:
                body = r.json()["data"]
                print(f"PASS  (user={body.get('username')}, role={body.get('role')})")
                passed += 1
            else:
                print(f"FAIL  status={r.status_code} body={r.text[:200]}")
                failed += 1
    except Exception as e:
        print(f"FAIL  {type(e).__name__}: {e}")
        failed += 1

    # 9. 知识库搜索 (业务级 — R12 验证 Repository 落地)
    print("\n[9] GET /api/v1/knowledge/regulations ...", end=" ")
    try:
        r = c.get("/api/v1/knowledge/regulations?keyword=%E5%AE%A1%E8%AE%A1&top_k=3", headers={"Authorization": f"Bearer {token}"})
        if r.status_code in (200, 422):
            print(f"PASS  status={r.status_code}")
            passed += 1
        else:
            print(f"FAIL  status={r.status_code} body={r.text[:200]}")
            failed += 1
    except Exception as e:
        print(f"FAIL  {type(e).__name__}: {e}")
        failed += 1

    # 10. 知识库分类 (R12 get_category_counts)
    print("\n[10] GET /api/v1/knowledge/categories ...", end=" ")
    try:
        r = c.get("/api/v1/knowledge/categories", headers={"Authorization": f"Bearer {token}"})
        if r.status_code == 200:
            print(f"PASS  body={r.text[:200]}")
            passed += 1
        else:
            print(f"FAIL  status={r.status_code} body={r.text[:200]}")
            failed += 1
    except Exception as e:
        print(f"FAIL  {type(e).__name__}: {e}")
        failed += 1

    # 11. cursor 分页 (R12 cursor_paginate)
    print("\n[11] GET /api/v1/knowledge/list-cursor ...", end=" ")
    try:
        r = c.get("/api/v1/knowledge/list-cursor?limit=5", headers={"Authorization": f"Bearer {token}"})
        if r.status_code == 200:
            print(f"PASS  body={r.text[:200]}")
            passed += 1
        else:
            print(f"FAIL  status={r.status_code} body={r.text[:200]}")
            failed += 1
    except Exception as e:
        print(f"FAIL  {type(e).__name__}: {e}")
        failed += 1

print("\n" + "=" * 70)
print(f"R0 诊断结果: {passed} PASS / {failed} FAIL")
print("=" * 70)
sys.exit(0 if failed == 0 else 1)
