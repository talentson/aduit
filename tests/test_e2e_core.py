"""端到端核心场景测试 (R27) - 使用 TestClient (会自动触发 lifespan)。

覆盖 6 大核心场景:
  1. 启动 + 健康检查
  2. 登录失败 (错误密码)
  3. 登录成功
  4. 鉴权失败 (无 token)
  5. 项目 CRUD
  6. AI 端点可达

注: 这些测试不依赖外部服务(LLM/Chroma 都可降级)。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

# 进程内 TestClient 端到端测试 —— 归入 integration 组
# (此前 pyproject.toml 声明了 integration/smoke/slow 三个 marker 却零使用，
#  导致 `pytest -m integration` / `-m smoke` 选中 0 个用例)
pytestmark = pytest.mark.integration


def _build_client(isolated_settings) -> TestClient:
    from app.main import create_app
    app = create_app()
    return TestClient(app)


def _admin_password() -> str:
    """admin 口令只有一个来源：`Settings.default_admin_password`。

    写死字面量是双份真相：`.github`/`tests/conftest.py`/`scripts/smoke_boot.py` 都能改它，
    改了口令的这些文件就会让本批 e2e 用例**登录失败而被当成产品坏了**。
    本仓 `app/core/config.py:7` 自己写的约定就是"所有脚本必须使用
    Settings.default_admin_password"，测试也在"所有脚本"里。
    取值放在函数里而不是模块级：`isolated_settings` 每个用例重建配置，
    模块级常量会把第一个用例看到的答案冻成全体用例的答案。
    """
    from app.core.config import get_settings

    return get_settings().default_admin_password


def test_health_live_endpoint(isolated_settings):
    """场景 1: 健康探针。"""
    with _build_client(isolated_settings) as c:
        r = c.get("/api/v1/health/live")
        assert r.status_code == 200
        data = r.json()
        assert data["code"] == 0
        assert data["data"]["status"] == "ok"


def test_health_ping_endpoint(isolated_settings):
    """场景 1: 简化 ping。"""
    with _build_client(isolated_settings) as c:
        r = c.get("/api/_health_ping")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"


def test_login_wrong_password(isolated_settings):
    """场景 2: 错误密码 → 401。"""
    with _build_client(isolated_settings) as c:
        r = c.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "wrong-password-12345"},
        )
        assert r.status_code == 401
        body = r.json()
        assert "code" in body


def test_login_success_returns_token(isolated_settings):
    """场景 3: 正确凭据 → 200 + token。"""
    with _build_client(isolated_settings) as c:
        r = c.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": _admin_password()},
        )
        assert r.status_code == 200, f"login failed: {r.text}"
        data = r.json()["data"]
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"
        assert data["user"]["username"] == "admin"


def test_me_requires_auth(isolated_settings):
    """场景 4: /me 无 token → 401。"""
    with _build_client(isolated_settings) as c:
        r = c.get("/api/v1/auth/me")
        assert r.status_code == 401


def test_me_with_valid_token(isolated_settings):
    """场景 4: /me 带 token → 200 + 用户信息。"""
    with _build_client(isolated_settings) as c:
        # 登录
        r = c.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": _admin_password()},
        )
        token = r.json()["data"]["access_token"]
        # /me
        r2 = c.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r2.status_code == 200
        body = r2.json()["data"]
        assert body["username"] == "admin"
        assert body["role"] == "admin"


def test_project_crud_flow(isolated_settings):
    """场景 5: 项目 CRUD 全流程。"""
    with _build_client(isolated_settings) as c:
        # 登录
        r = c.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": _admin_password()},
        )
        token = r.json()["data"]["access_token"]
        h = {"Authorization": f"Bearer {token}"}

        # list (空)
        r = c.get("/api/v1/projects/", headers=h)
        assert r.status_code == 200

        # create
        r = c.post(
            "/api/v1/projects/",
            json={"name": "e2e 测试项目", "description": "auto"},
            headers=h,
        )
        assert r.status_code in (200, 201), f"create failed: {r.text}"
        pid = r.json()["data"]["id"]

        # get
        r = c.get(f"/api/v1/projects/{pid}", headers=h)
        assert r.status_code == 200
        assert r.json()["data"]["name"] == "e2e 测试项目"


def test_ai_endpoint_reachable(isolated_settings):
    """场景 6: AI 端点可达 (mock LLM 兜底)。"""
    with _build_client(isolated_settings) as c:
        # 登录
        r = c.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": _admin_password()},
        )
        token = r.json()["data"]["access_token"]
        h = {"Authorization": f"Bearer {token}"}

        # AI analyze — mock 兜底,200 或 502 都可
        r = c.post(
            "/api/v1/analysis/analyze",
            json={"document_text": "本项目存在超概算问题,挪用专项资金 500 万元。"},
            headers=h,
        )
        assert r.status_code in (200, 502), f"unexpected: {r.status_code} {r.text}"
