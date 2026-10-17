"""授权粒度与端点暴露的回归测试。

对应 docs/KNOWN_GAPS.md 的 N1–N4：这些端点此前只要求"已登录"，
于是任意普通用户可执行 SQL、清空知识库、回滚数据库、抓取外部数据库连接，
而 /metrics 与 Swagger 则完全对外敞开。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.security import create_access_token


@pytest.fixture
def user_headers() -> dict[str, str]:
    """合法但非 admin 的 token —— 用来证明"已认证但无权限"确实被拒。"""
    settings = get_settings()
    token = create_access_token({"sub": "900001", "role": "user"}, settings.secret_key)
    return {"Authorization": f"Bearer {token}"}


# 只需要认证、不需要请求体即可判定权限的路径
ADMIN_ONLY_NO_BODY = [
    ("get", "/api/v1/dbconn/"),
    ("delete", "/api/v1/backup/does_not_exist.gz"),
    ("get", "/api/v1/data-collection/export/some_table"),
]


@pytest.mark.parametrize("method,path", ADMIN_ONLY_NO_BODY)
def test_admin_only_endpoints_reject_ordinary_user(
    client: TestClient, user_headers: dict[str, str], method: str, path: str
) -> None:
    r = client.request(method, path, headers=user_headers)
    assert r.status_code == 403, f"{method} {path} 对非 admin 返回了 {r.status_code}"
    assert "Admin" in r.text or "权限" in r.text


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("post", "/api/v1/backup/restore", {"backup_id": "does_not_exist.gz"}),
        ("post", "/api/v1/knowledge/items/bulk-delete", {"ids": ["00000000-0000-0000-0000-000000000000"]}),
        ("post", "/api/v1/data-collection/sql/execute", {"sql": "SELECT 1"}),
    ],
)
def test_admin_only_body_endpoints_reject_ordinary_user(
    client: TestClient, user_headers: dict[str, str], method: str, path: str, body: dict
) -> None:
    r = client.request(method, path, json=body, headers=user_headers)
    # 权限依赖必须先于业务处理生效；若落到 422/404 说明请求已被放行
    assert r.status_code == 403, f"{method} {path} 对非 admin 返回了 {r.status_code}: {r.text[:200]}"


def test_admin_is_not_blocked_by_the_new_guards(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """反向确认：门禁不是把所有人都挡住。备份不存在应是 404，而非 403。"""
    r = client.delete("/api/v1/backup/does_not_exist.gz", headers=auth_headers)
    assert r.status_code == 404, r.text[:200]


# ─── N1: SQL 工作台只读收口 ───
WRITE_SQL = [
    "INSERT INTO t VALUES (1)",
    "UPDATE t SET a = 1",
    "DELETE FROM t",
    "DROP TABLE t",
    "PRAGMA writable_schema=ON",
    "ATTACH 'evil.db' AS e",
]


@pytest.mark.parametrize("sql", WRITE_SQL)
def test_write_statements_rejected_even_for_admin(
    client: TestClient, auth_headers: dict[str, str], sql: str
) -> None:
    r = client.post(
        "/api/v1/data-collection/sql/execute", json={"sql": sql}, headers=auth_headers
    )
    assert r.status_code == 200, r.text[:200]
    payload = r.json()
    assert payload["data"]["success"] is False, f"{sql!r} 未被拒绝: {payload}"


def test_read_only_select_still_allowed(client: TestClient, auth_headers: dict[str, str]) -> None:
    r = client.post(
        "/api/v1/data-collection/sql/execute",
        json={"sql": "SELECT 1 AS one"},
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text[:200]
    data = r.json()["data"]
    assert data["success"] is True, data
    assert data["rows"][0]["one"] == 1


# ─── N2: 限流逃生口不再由请求头控制 ───
def test_load_test_header_no_longer_bypasses_rate_limiting(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.middleware import load_test_bypass_enabled

    monkeypatch.delenv("LOAD_TEST_BYPASS", raising=False)
    monkeypatch.delenv("ENV", raising=False)
    assert load_test_bypass_enabled() is False

    monkeypatch.setenv("LOAD_TEST_BYPASS", "1")
    assert load_test_bypass_enabled() is True

    monkeypatch.setenv("ENV", "production")
    assert load_test_bypass_enabled() is False, "生产环境仍可被逃生口绕过限流"


# ─── N4: 指标端点与 API 文档暴露 ───
def test_metrics_denied_for_non_loopback_without_token(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "metrics_token", "", raising=False)
    # TestClient 的 client host 是 "testclient"，不是 loopback
    assert client.get("/metrics").status_code == 403
    assert client.get("/api/v1/system/metrics").status_code == 403


def test_metrics_accepts_bearer_token_when_configured(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "metrics_token", "sekret-token", raising=False)
    assert client.get("/metrics").status_code == 403
    r = client.get("/metrics", headers={"Authorization": "Bearer sekret-token"})
    assert r.status_code == 200
    assert "text/plain" in r.headers["content-type"]


def test_api_docs_available_in_non_production(client: TestClient) -> None:
    """开发/测试环境下文档保持可用（回归保护：别把 dev 也关掉）。"""
    assert client.get("/api/openapi.json").status_code == 200
