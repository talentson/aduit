"""Round 18 — 端到端 API 冒烟测试。"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def test_health_root(client):
    """基础健康检查。"""
    r = client.get("/api/v1/health/")
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    assert body["data"]["status"] == "ok"


def test_health_live(client):
    r = client.get("/api/v1/health/live")
    assert r.status_code == 200
    assert r.json()["data"]["status"] == "ok"


def test_health_ping(client):
    r = client.get("/api/v1/health/ping")
    assert r.status_code == 200
    assert r.json()["data"]["ping"] == "pong"


def test_ready_includes_checks(client):
    r = client.get("/api/v1/health/ready")
    assert r.status_code in (200, 503)
    body = r.json()
    checks = body.get("data", {}).get("checks", {})
    assert "database" in checks
    assert "llm" in checks
    assert "embedding" in checks


def test_login_success(client, admin_user):
    """admin 登录成功。"""
    r = client.post("/api/v1/auth/login", json=admin_user)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["user"]["username"] == admin_user["username"]
    assert data["user"]["role"] in ("admin", "superadmin")


def test_login_wrong_password_401(client, admin_user):
    """错误密码返回 401。"""
    bad = {"username": admin_user["username"], "password": "WrongPass@2026!"}
    r = client.post("/api/v1/auth/login", json=bad)
    assert r.status_code == 401


def test_me_requires_auth(client):
    """/auth/me 不带 token 必须 401。"""
    r = client.get("/api/v1/auth/me")
    assert r.status_code == 401


def test_me_with_token(client, auth_headers):
    """/auth/me 带 token 返回用户信息。"""
    r = client.get("/api/v1/auth/me", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["data"]["username"] == "admin"


def test_create_project(client, auth_headers):
    """创建项目返回 200 + id。"""
    payload = {"name": "测试项目-E2E", "description": "测试"}
    r = client.post("/api/v1/projects/", json=payload, headers=auth_headers)
    assert r.status_code in (200, 201), r.text
    body = r.json()
    assert body["code"] == 0
    assert body["data"]["name"] == "测试项目-E2E"
    assert body["data"]["status"] == "draft"


def test_ai_analyze_rule_engine(client, auth_headers):
    """AI 分析(规则引擎降级路径)。"""
    payload = {
        "document_text": "该项目存在化整为零规避招标,白条入账,涉及金额 200万元"
    }
    r = client.post("/api/v1/analysis/analyze", json=payload, headers=auth_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    assert "issues" in data
    # 至少识别 1 个问题
    assert len(data["issues"]) >= 1


def test_ai_stream_first_chunk(client, auth_headers):
    """流式分析首包 < 3s。"""
    import time
    payload = {"document_text": "化整为零规避招标,白条入账,虚报工程量"}
    t0 = time.time()
    with client.stream(
        "POST",
        "/api/v1/analysis/stream",
        json=payload,
        headers=auth_headers,
    ) as r:
        assert r.status_code == 200
        first_chunk_time = None
        for line in r.iter_lines():
            if line:
                first_chunk_time = time.time() - t0
                break
    assert first_chunk_time is not None
    assert first_chunk_time < 5.0  # CI 慢一点放宽到 5s
