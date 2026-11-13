"""特征化测试：`app/api/auth.py` 里**六个零覆盖的自助端点**（重构批 2 第七刀的前置裁判）。

现量（`git grep -l "<路径>" HEAD -- tests`，逐条跑过）：

| 端点 | 覆盖它的测试文件 |
|---|---|
| `/auth/register`、`/auth/login`、`/auth/me`、`/auth/refresh`、`/auth/logout` | 多个（`test_api.py`、`test_api_smoke.py`、`test_core.py` …） |
| `PUT /auth/profile` | **0** |
| `POST /auth/change-password` | **0** |
| `POST /auth/mfa/setup` / `enable` / `disable` / `verify` | **0** |

改密码、启停 MFA、换邮箱是**自助面里最要紧的四个动作**，全都没有测试；
而且它们正好是 `db_user = (await session.execute(select(User).where(User.id == …)))`
这一模一样的形状重复 7 次的地方（`app/api/auth.py:396 :526 :594 :644 :691 :720 :757`）。
所以本文件既是要动它之前的脸，也是本轮量出的**覆盖缺口本身**。

链的那几条断言钉的是**修后**的行为（N114 已修）：
`record_standalone_event` 在 `auth.py` 里除了登录侧（`:240 :253 :264`）与登出，还盖住
改密 / 换邮箱 / MFA 启停的成功与拒绝。改前这四个动作只写 `logger`，一个能改 `users` 表的人
可以静默换掉别人的密码或关掉别人的 MFA 而链上看不见 —— 与 D1-B 立下的
"invariant：特权写要进链"同性质。现在每条成功与拒绝都要能在 `audit_events` 里读到，
并且「留痕写不上」必须在响应里看得见（`trail=degraded` / `X-Audit-Warning: degraded`）。

限流：`change-password` 与四个 MFA 端点都挂 `@limiter.limit(TIER_LOGIN)`，
所以这里的用例每个动作只调 1–2 次；测出的 429 会被如实报成断言失败而不是被忽略。
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.container import get_container
from app.infrastructure.audit_models import AuditEvent

PROFILE = "/api/v1/auth/profile"
CHANGE_PASSWORD = "/api/v1/auth/change-password"
MFA_SETUP = "/api/v1/auth/mfa/setup"
MFA_ENABLE = "/api/v1/auth/mfa/enable"
MFA_DISABLE = "/api/v1/auth/mfa/disable"
MFA_VERIFY = "/api/v1/auth/mfa/verify"

STRONG_NEW_PASSWORD = "Xk9m2Qz7!pL4"
PASSWORD_TOO_WEAK = "short"


async def _chain_rows() -> int:
    db = get_container().database()
    async with db.session() as session:
        return int((await session.execute(select(func.count()).select_from(AuditEvent))).scalar_one())


async def _chain_actions() -> list[str]:
    db = get_container().database()
    async with db.session() as session:
        rows = (await session.execute(select(AuditEvent.action).order_by(AuditEvent.seq))).scalars().all()
    return list(rows)


def _data(resp) -> dict[str, Any]:
    assert resp.status_code == 200, f"{resp.status_code} {resp.text[:300]}"
    return resp.json()["data"]


def test_profile_returns_two_different_shapes(client: TestClient, auth_headers: dict) -> None:
    """**同一个端点两种响应形状**（今天就是这样）。

    有更新 → {id, username, email, role, is_active}；
    没有更新字段（或字段暂不支持）→ {id, username, email, role, message} —— 少了 `is_active`、多了 `message`。
    这条路由没有 `response_model`，所以契约判据看不见这个分叉，只能靠这里钉。
    """
    noop = _data(client.put(PROFILE, json={}, headers=auth_headers))
    assert "message" in noop and "is_active" not in noop, noop

    mine = _data(client.put(PROFILE, json={"email": "profile-noop@example.test"}, headers=auth_headers))
    # N114：真的换了一次邮箱 ⇒ 响应里带 `trail`（这次特权写有没有上链）。
    assert set(mine) == {"id", "username", "email", "role", "is_active", "trail"}, sorted(mine)
    assert mine["email"] == "profile-noop@example.test", mine
    assert mine["trail"] == "ok", mine


def test_profile_ignores_unsupported_fields_without_erroring(
    client: TestClient, auth_headers: dict
) -> None:
    """`full_name`/`phone` 模型里没有 —— 今天的行为是**静默忽略**（不 422 也不 400）。

    文档串里写了这一点，所以把它钉住：改成拒绝是一种行为变化，得单独决定。
    """
    data = _data(client.put(PROFILE, json={"full_name": "张三", "phone": "13800000000"}, headers=auth_headers))
    assert "message" in data, data
    assert "full_name" not in data and "phone" not in data, data


def test_profile_treats_resubmitting_the_same_email_as_a_noop(
    client: TestClient, auth_headers: dict
) -> None:
    """提交与库里相同的邮箱 → 走 `body.email != db_user.email` 那条短路（不查占用、不报错）。

    409 那一支要"两个不同用户抢同一个邮箱"才可达 —— 注册默认 `role=user`，
    要造出第二个用户得走 `/auth/register`，那是另一件事（本轮不做，标在下面 N114 的备注里）。
    """
    first = _data(client.put(PROFILE, json={"email": "solo@example.test"}, headers=auth_headers))
    assert first["email"] == "solo@example.test", first
    again = _data(client.put(PROFILE, json={"email": "solo@example.test"}, headers=auth_headers))
    assert "message" in again, f"同一个邮箱应当走'无更新'那条短路：{again}"


def test_change_password_requires_strong_new_password(client: TestClient, auth_headers: dict) -> None:
    resp = client.post(
        CHANGE_PASSWORD,
        json={"current_password": "whatever", "new_password": PASSWORD_TOO_WEAK},
        headers=auth_headers,
    )
    assert resp.status_code == 422, resp.text[:200]


def test_change_password_rejects_a_wrong_current_password(client: TestClient, auth_headers: dict) -> None:
    resp = client.post(
        CHANGE_PASSWORD,
        json={"current_password": "definitely-not-the-password", "new_password": STRONG_NEW_PASSWORD},
        headers=auth_headers,
    )
    assert resp.status_code == 401, resp.text[:200]


async def test_change_password_success_invalidates_the_old_one_and_leaves_a_chain_event(
    client: TestClient, auth_headers: dict, admin_user: dict
) -> None:
    """改密成功后旧口令必须立刻不能用；且这件事**在链上看得见**（N114）。"""
    before_rows = await _chain_rows()
    data = _data(
        client.post(
            CHANGE_PASSWORD,
            json={"current_password": admin_user["password"], "new_password": STRONG_NEW_PASSWORD},
            headers=auth_headers,
        )
    )
    assert data["message"] == "密码修改成功", data
    assert data.get("trail") == "ok", data

    # 先看链：下面两次登录会自己再写两行（一败一成），不先把这里的读数固定在改密那一刻，
    # 断言就变成"1 -> 4 != 1"这种把它人写的行算进来的噪声。
    after_rows = await _chain_rows()
    assert after_rows == before_rows + 1, (
        f"改密没上链（{before_rows} -> {after_rows}）：能改 users 表的人可以换掉别人的密码而链上看不见"
    )
    actions = await _chain_actions()
    assert "password_change" in actions, actions

    old_login = client.post("/api/v1/auth/login", json={"username": admin_user["username"], "password": admin_user["password"]})
    assert old_login.status_code == 401, f"旧口令还能登录：{old_login.status_code}"
    new_login = client.post("/api/v1/auth/login", json={"username": admin_user["username"], "password": STRONG_NEW_PASSWORD})
    assert new_login.status_code == 200, new_login.text[:200]


def test_mfa_setup_returns_the_otpauth_uri_and_a_deprecated_alias(
    client: TestClient, auth_headers: dict
) -> None:
    data = _data(client.post(MFA_SETUP, headers=auth_headers))
    assert data["provisioning_uri"].startswith("otpauth://totp/"), data["provisioning_uri"]
    assert data["secret"], "把密钥给回本人是绑定流程必需的一步"
    assert data["qr_code_url"] == data["provisioning_uri"], (
        "`qr_code_url` 是别名（曾指向第三方二维码服务，那会把 TOTP 共享密钥送出去）；"
        "真要改这个字段名，请连着它的历史一起说清"
    )


def test_mfa_enable_without_setup_is_refused(client: TestClient, auth_headers: dict) -> None:
    resp = client.post(MFA_ENABLE, json={"code": "123456"}, headers=auth_headers)
    assert resp.status_code == 400, resp.text[:200]


@pytest.mark.parametrize("code", ["12345", "abc123", "1234567"])
def test_mfa_enable_validates_the_code_shape_before_touching_the_secret(
    client: TestClient, auth_headers: dict, code: str
) -> None:
    resp = client.post(MFA_ENABLE, json={"code": code}, headers=auth_headers)
    assert resp.status_code == 422, f"{code} 竟然过了形状校验：{resp.text[:150]}"


def test_mfa_disable_requires_the_current_password(client: TestClient, auth_headers: dict) -> None:
    resp = client.post(MFA_DISABLE, json={"current_password": "nope-not-it"}, headers=auth_headers)
    assert resp.status_code == 401, resp.text[:200]


def test_mfa_disable_without_mfa_still_reports_success(
    client: TestClient, auth_headers: dict, admin_user: dict
) -> None:
    """口令对得上就能"禁用"一个从没启用过的 MFA（幂等，但**它不看状态**）。

    与 `mfa_enable` 的短路（已启用就直接返回）正好对称：两个端点都不把"当前状态"当门槛，
    于是 `mfa_enabled: false` 这句话可能是"我关掉了它"也可能是"它本来就没开" —— 响应分不出来。
    """
    data = _data(
        client.post(MFA_DISABLE, json={"current_password": admin_user["password"]}, headers=auth_headers)
    )
    assert data["mfa_enabled"] is False, data


def test_mfa_verify_rejects_a_bogus_session_token(client: TestClient, auth_headers: dict) -> None:
    resp = client.post(MFA_VERIFY, json={"mfa_token": "not-a-real-token-xxxx", "code": "123456"}, headers=auth_headers)
    assert resp.status_code == 401, resp.text[:200]

# ─── N114: 成功与拒绝都要上链；写不上必须看得见 ───

async def test_change_password_refusal_is_written_to_the_chain(
    client: TestClient, auth_headers: dict
) -> None:
    """拒绝也要留痕：有人拿错口令试图改密，正是复核要回答的那类事件。"""
    before = await _chain_rows()
    resp = client.post(
        CHANGE_PASSWORD,
        json={"current_password": "not-the-password", "new_password": STRONG_NEW_PASSWORD},
        headers=auth_headers,
    )
    assert resp.status_code == 401, resp.text[:200]
    assert await _chain_rows() == before + 1, "改密被拒却没上链"
    assert "password_change_denied" in await _chain_actions()


async def test_profile_email_change_and_conflict_are_both_on_the_chain(
    client: TestClient, auth_headers: dict
) -> None:
    """换邮箱成功要上链；409（邮箱被别人占了）也要上链。"""
    before = await _chain_rows()
    data = _data(client.put(PROFILE, json={"email": "chain-profile@example.test"}, headers=auth_headers))
    assert data["trail"] == "ok", data
    assert await _chain_rows() == before + 1, "换邮箱没上链"
    assert "profile_update" in await _chain_actions()

    # 409 那一支需要第二个既有用户：注册默认 role=user，不需要额外授权。
    reg = client.post(
        "/api/v1/auth/register",
        json={"username": "squatter01", "email": "taken@example.com", "password": STRONG_NEW_PASSWORD},
    )
    assert reg.status_code == 200, reg.text[:300]

    before = await _chain_rows()
    conflict = client.put(PROFILE, json={"email": "taken@example.com"}, headers=auth_headers)
    assert conflict.status_code == 409, conflict.text[:300]
    assert await _chain_rows() == before + 1, "邮箱冲突被拒却没上链"
    assert "profile_update_denied" in await _chain_actions()


async def test_mfa_enable_and_disable_are_on_the_chain_on_both_sides(
    client: TestClient, auth_headers: dict, admin_user: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """MFA 启停的成功与拒绝各一条链上记录（TOTP 校验在此处被替换，不伪造真密钥）。"""
    before = await _chain_rows()
    refused = client.post(MFA_ENABLE, json={"code": "123456"}, headers=auth_headers)
    assert refused.status_code == 400, refused.text[:200]
    assert await _chain_rows() == before + 1, "未 setup 就被拒却没上链"
    assert "mfa_enable_denied" in await _chain_actions()

    _data(client.post(MFA_SETUP, headers=auth_headers))
    monkeypatch.setattr("app.api.auth.verify_totp", lambda secret, code: True)
    enabled = _data(client.post(MFA_ENABLE, json={"code": "123456"}, headers=auth_headers))
    assert enabled["mfa_enabled"] is True and enabled["trail"] == "ok", enabled
    assert "mfa_enabled" in await _chain_actions()

    before = await _chain_rows()
    bad = client.post(MFA_DISABLE, json={"current_password": "not-the-password"}, headers=auth_headers)
    assert bad.status_code == 401, bad.text[:200]
    assert await _chain_rows() == before + 1, "MFA 禁用被拒却没上链"
    assert "mfa_disable_denied" in await _chain_actions()

    disabled = _data(
        client.post(MFA_DISABLE, json={"current_password": admin_user["password"]}, headers=auth_headers)
    )
    assert disabled["mfa_enabled"] is False and disabled["trail"] == "ok", disabled
    assert "mfa_disabled" in await _chain_actions()


async def test_a_failed_trail_write_is_visible_on_the_success_path(
    client: TestClient, auth_headers: dict, admin_user: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """留痕写不上时：业务结论不变（200），但 `trail` 与响应头都必须说 degraded。"""
    async def _boom(*args: Any, **kwargs: Any) -> int:
        raise RuntimeError("probe: 链写不上（N114 显式降级用例）")

    monkeypatch.setattr("app.services.chain_audit.ChainAuditLogger.log", _boom)
    resp = client.post(
        CHANGE_PASSWORD,
        json={"current_password": admin_user["password"], "new_password": STRONG_NEW_PASSWORD},
        headers=auth_headers,
    )
    assert resp.status_code == 200, resp.text[:300]
    data = resp.json()["data"]
    assert data["message"] == "密码修改成功", data
    assert data["trail"] == "degraded", data
    assert resp.headers.get("X-Audit-Warning") == "degraded", dict(resp.headers)


async def test_a_failed_refusal_trail_is_visible_in_the_response_header(
    client: TestClient, auth_headers: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """拒绝侧同理：结论仍是 401，但“这次拒绝没留下痕迹”要在响应头里说出来。"""
    async def _not_written(*args: Any, **kwargs: Any) -> bool:
        return False

    monkeypatch.setattr("app.api.auth.record_standalone_event", _not_written)
    resp = client.post(
        CHANGE_PASSWORD,
        json={"current_password": "not-the-password", "new_password": STRONG_NEW_PASSWORD},
        headers=auth_headers,
    )
    assert resp.status_code == 401, resp.text[:200]
    assert resp.headers.get("X-Audit-Warning") == "degraded", dict(resp.headers)
