"""认证授权链路的回归测试。

覆盖 docs/KNOWN_GAPS.md 的 P1-2（鉴权不查库）与 N1–N4（授权粒度 / 端点暴露）。
这些用例刻意**不靠"随便铸一个 token"**：自 2026-10-17 起 get_current_user 以
数据库为准，虚构 sub 只会得到 401，那样测到的是认证而不是授权。
"""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_settings
from app.core.permissions import Action, Resource, has_permission
from app.core.security import create_access_token, hash_password


async def _make_headers(client: TestClient, role: str, *, is_active: bool = True) -> dict[str, str]:
    """直接在库里建用户，再按该用户签发 token。

    走库而不是 /auth/register，是因为 register 带 5/minute 限流，多个测试共用
    同一个 limiter storage 会随机 429（全局单例架构的副作用之一）。
    """
    from app.core.container import get_container
    from app.infrastructure.models import User

    settings = get_settings()
    uid = str(uuid.uuid4())
    async with get_container().database().transaction() as session:
        session.add(
            User(
                id=uid,
                username=f"{role}_{uid[:8]}",
                email=f"{uid[:8]}@example.test",
                hashed_password=hash_password("Regresst!Passw0rd"),
                role=role,
                is_active=is_active,
            )
        )

    token = create_access_token({"sub": uid, "role": role}, settings.secret_key)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def user_headers(client: TestClient) -> dict[str, str]:
    return await _make_headers(client, "user")


@pytest.fixture
async def auditor_headers(client: TestClient) -> dict[str, str]:
    return await _make_headers(client, "auditor")


# 仅 admin 可做（数据生命周期 / 全局库破坏性操作）
ADMIN_ONLY = [
    ("get", "/api/v1/dbconn/", None),
    ("post", "/api/v1/dbconn/test", None),
    ("post", "/api/v1/backup/restore", {"backup_id": "nope.gz"}),
    ("delete", "/api/v1/backup/nope.gz", None),
    ("post", "/api/v1/knowledge/items/bulk-delete", {"ids": ["00000000-0000-0000-0000-000000000000"]}),
    ("post", "/api/v1/data-collection/database/connect", {"db_type": "sqlite"}),
]

# admin 与 auditor 都可做（分析工作台）
ANALYST_ALLOWED = [
    ("post", "/api/v1/data-collection/sql/execute", {"sql": "SELECT 1 AS one"}),
    ("get", "/api/v1/data-collection/export/some_table", None),
]


@pytest.mark.parametrize("method,path,body", ADMIN_ONLY)
def test_admin_only_endpoints_reject_ordinary_user(
    client: TestClient, user_headers: dict[str, str], method: str, path: str, body: dict | None
) -> None:
    r = client.request(method, path, json=body, headers=user_headers)
    assert r.status_code == 403, f"{method} {path} 对 user 返回了 {r.status_code}: {r.text[:200]}"


@pytest.mark.parametrize("method,path,body", ADMIN_ONLY[:4])
def test_admin_only_endpoints_reject_auditor(
    client: TestClient, auditor_headers: dict[str, str], method: str, path: str, body: dict | None
) -> None:
    """auditor 能用分析工作台，但仍碰不到备份恢复与外部连接配置。"""
    r = client.request(method, path, json=body, headers=auditor_headers)
    assert r.status_code == 403, f"{method} {path} 对 auditor 返回了 {r.status_code}: {r.text[:200]}"


@pytest.mark.parametrize("method,path,body", ANALYST_ALLOWED)
def test_auditor_not_blocked_on_analyst_workbench(
    client: TestClient, auditor_headers: dict[str, str], method: str, path: str, body: dict | None
) -> None:
    r = client.request(method, path, json=body, headers=auditor_headers)
    assert r.status_code != 403, f"分析工作台对 auditor 被误挡: {method} {path}"


@pytest.mark.parametrize("method,path,body", ANALYST_ALLOWED)
def test_ordinary_user_blocked_on_analyst_workbench(
    client: TestClient, user_headers: dict[str, str], method: str, path: str, body: dict | None
) -> None:
    r = client.request(method, path, json=body, headers=user_headers)
    assert r.status_code == 403, f"{method} {path} 对 user 返回了 {r.status_code}"


def test_admin_is_not_blocked_by_the_new_guards(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """反向确认：门禁不是把所有人都挡住。备份不存在应是 404，而非 403。"""
    r = client.delete("/api/v1/backup/does_not_exist.gz", headers=auth_headers)
    assert r.status_code == 404, r.text[:200]


# ─── P1-2: 授权必须以数据库为准 ───
async def test_role_downgrade_takes_effect_immediately(client: TestClient) -> None:
    """核心回归：先按 admin 签发 token，再把库里的角色降为 user。

    修复前 get_current_user 不查库，降权后的 token 在过期前（默认 30 分钟）仍是
    admin；现在必须立刻失效。
    """
    from sqlalchemy import update

    from app.core.container import get_container
    from app.core.security import create_access_token
    from app.infrastructure.models import User

    settings = get_settings()
    uid = str(uuid.uuid4())
    async with get_container().database().transaction() as session:
        session.add(
            User(
                id=uid,
                username=f"demote_{uid[:8]}",
                email=f"demote_{uid[:8]}@example.test",
                hashed_password=hash_password("Regresst!Passw0rd"),
                role="admin",
                is_active=True,
            )
        )

    # token 里写 admin；降权只改库，不改已签发的 token
    headers = {"Authorization": f"Bearer {create_access_token({'sub': uid, 'role': 'admin'}, settings.secret_key)}"}
    assert client.delete("/api/v1/backup/nope.gz", headers=headers).status_code == 404

    async with get_container().database().transaction() as session:
        await session.execute(update(User).where(User.id == uid).values(role="user"))

    r = client.delete("/api/v1/backup/nope.gz", headers=headers)
    assert r.status_code == 403, "降权后旧 token 仍保留 admin —— 鉴权又变成只信 JWT 了"


async def test_disabled_account_rejected_despite_valid_token(client: TestClient) -> None:
    """is_active=False 必须立刻挡住已签发的 token。"""
    from sqlalchemy import update

    from app.core.container import get_container
    from app.core.security import create_access_token
    from app.infrastructure.models import User

    settings = get_settings()
    uid = str(uuid.uuid4())
    async with get_container().database().transaction() as session:
        session.add(
            User(
                id=uid,
                username=f"disabled_{uid[:8]}",
                email=f"disabled_{uid[:8]}@example.test",
                hashed_password=hash_password("Regresst!Passw0rd"),
                role="admin",
                is_active=True,
            )
        )
    headers = {"Authorization": f"Bearer {create_access_token({'sub': uid, 'role': 'admin'}, settings.secret_key)}"}
    assert client.get("/api/v1/dbconn/", headers=headers).status_code == 200

    async with get_container().database().transaction() as session:
        await session.execute(update(User).where(User.id == uid).values(is_active=False))

    r = client.get("/api/v1/dbconn/", headers=headers)
    assert r.status_code == 401, r.text[:200]


def test_unknown_token_subject_is_rejected(client: TestClient) -> None:
    """库里不存在的 sub 不再被当作合法用户放行（修复前只看 JWT 签名）。"""
    settings = get_settings()
    token = create_access_token({"sub": str(uuid.uuid4()), "role": "admin"}, settings.secret_key)
    r = client.delete("/api/v1/backup/nope.gz", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401, r.text[:200]


def test_optional_auth_endpoint_still_allows_anonymous(client: TestClient) -> None:
    """允许匿名的端点不能因为"鉴权改查库"而变成 500。

    get_current_user_optional 以前直接调 get_current_user(request)；后者一旦需要
    session，默认参数位置会落成 Depends 对象，匿名请求将抛 AttributeError → 500。

    这条用例同时抓到一个更早就存在的问题：/aggregate/dashboard 声明了
    response_model=DashboardData 却返回 {code,message,data} 信封，FastAPI 用
    response_model 校验实际返回值 → 该端点对任何人都是 500（此前无测试覆盖）。
    """
    r = client.get("/api/v1/aggregate/dashboard")
    assert r.status_code == 200, f"匿名访问聚合端点得到 {r.status_code}: {r.text[:300]}"
    body = r.json()
    assert body["code"] == 0, body
    assert "metrics" in body["data"], list(body["data"].keys())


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


# ─── 权限矩阵本身（N3 分级依据）───
@pytest.mark.parametrize(
    "role,resource,action,expected",
    [
        ("user", Resource.DATA, Action.EXECUTE, False),
        ("auditor", Resource.DATA, Action.EXECUTE, True),
        ("auditor", Resource.DATA, Action.EXPORT, True),
        ("auditor", Resource.SYSTEM, Action.EXECUTE, False),
        ("auditor", Resource.KNOWLEDGE, Action.DELETE, False),
        ("admin", Resource.SYSTEM, Action.UPDATE, True),
        ("superadmin", Resource.SYSTEM, Action.DELETE, True),
        ("", Resource.DATA, Action.READ, False),
    ],
)
def test_permission_matrix_tiers(role: str, resource: Resource, action: Action, expected: bool) -> None:
    assert has_permission(role, resource, action) is expected
