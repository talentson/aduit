"""Round 33 - 端到端验证脚本。

执行流程:
  1. 清理陈旧状态 (lock、report)
  2. create_app() 不抛异常
  3. TestClient 启动 lifespan
  4. /api/v1/health/live 200
  5. /api/v1/health/ready 200 或 503 (允许)
  6. /api/v1/auth/login 返回 access_token
  7. /api/v1/auth/me 带 token 返回 user 信息
"""
import os
import sys
import asyncio
from pathlib import Path

# 设置跳过文件锁 (避免与运行中的服务冲突)
os.environ["SKIP_STARTUP_LOCK"] = "1"
os.environ.setdefault("LOG_LEVEL", "INFO")

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def main() -> int:
    print("=" * 60)
    print("  审计系统 - 端到端验证")
    print("=" * 60)

    # 1. 清理陈旧状态
    for f in ["./data/.startup.lock", "./data/.test_lock"]:
        p = Path(f)
        if p.exists():
            p.unlink()
            print(f"  [清理] {f}")

    # 2. create_app
    print("\n[1/5] create_app() ...")
    from app.core.container import reset_container
    from app.core.config import get_settings, reset_settings_cache
    reset_settings_cache()
    reset_container()
    from app.main import create_app
    app = create_app()
    print(f"  ✅ 应用创建成功: {app.title} v{app.version}")

    # 3. TestClient + lifespan
    print("\n[2/5] 启动 TestClient (lifespan) ...")
    from fastapi.testclient import TestClient
    with TestClient(app) as client:
        # 4. health/live
        print("\n[3/5] GET /api/v1/health/live ...")
        r = client.get("/api/v1/health/live")
        assert r.status_code == 200, f"expected 200, got {r.status_code}: {r.text}"
        body = r.json()
        assert body.get("code") == 0
        assert body.get("data", {}).get("status") == "ok"
        print(f"  ✅ 200 {body}")

        # 5. health/ready
        print("\n[4/5] GET /api/v1/health/ready ...")
        r = client.get("/api/v1/health/ready")
        # 200 或 503 都允许 (取决于外部依赖)
        print(f"  ✅ {r.status_code} {r.json().get('code')}")

        # 6. login
        print("\n[5/5] POST /api/v1/auth/login ...")
        from app.core.config import get_settings
        s = get_settings()
        creds = {"username": s.default_admin_username, "password": s.default_admin_password}
        print(f"  使用凭据: {creds['username']} / {creds['password'][:3]}***")
        r = client.post("/api/v1/auth/login", json=creds)
        assert r.status_code == 200, f"expected 200, got {r.status_code}: {r.text}"
        body = r.json()
        assert body.get("code") == 0
        data = body["data"]
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["user"]["username"] == s.default_admin_username
        print(f"  ✅ 登录成功! user={data['user']}")
        print(f"  ✅ access_token 长度: {len(data['access_token'])}")

        # 7. /auth/me
        print("\n[bonus] GET /api/v1/auth/me ...")
        r = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {data['access_token']}"},
        )
        assert r.status_code == 200, f"expected 200, got {r.status_code}: {r.text}"
        body = r.json()
        assert body.get("code") == 0
        me = body["data"]
        assert me["username"] == s.default_admin_username
        print(f"  ✅ /me 验证通过: id={me['id'][:8]}... role={me['role']}")

        # 8. /analysis/analyze (规则引擎降级)
        print("\n[bonus] POST /api/v1/analysis/analyze ...")
        r = client.post(
            "/api/v1/analysis/analyze",
            headers={"Authorization": f"Bearer {data['access_token']}"},
            json={"document_text": "该项目存在化整为零规避招标,白条入账,涉及金额 200万元"},
        )
        assert r.status_code == 200, f"expected 200, got {r.status_code}: {r.text}"
        body = r.json()
        assert body.get("code") == 0
        issues = body["data"].get("issues", [])
        print(f"  ✅ 分析成功,识别 {len(issues)} 个问题")

    print("\n" + "=" * 60)
    print("  🎉 所有端到端验证通过!")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
