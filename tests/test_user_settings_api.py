"""特征化测试：`/api/v1/settings/{notifications,system}` 的**当前**行为（重构批 2 的前置）。

为什么先写测试再动代码：这两个端点**没有任何既有测试覆盖**。
现量（2026-10-30，只数 .py）：`grep -rln --include=*.py "settings/notifications" tests/` 与同形
的 `settings/system` 都**只有本文件**一个命中。裸 `grep -rln` 会报"2 个"，第二个是
`tests/__pycache__/test_user_settings_api…pyc` —— 我自己的编译产物（计数之前先固定单位，否则
"2" 会被读成"还有一个别的地方测过"）。
而这两个端点**不声明 `response_model`** ⇒ 批 1 的契约快照看得见路径/方法/参数，**看不见响应体**。
也就是说：如果我现在直接把查询下沉到 service，行为变了也不会红。
按本仓的规矩（"改之前必须先有一台能红的机器"），这一文件就是那台机器 ——
它钉的是**今天真实发生的事**，不是我认为应该发生的事。

本文件覆盖：默认值、部分更新后的读回、空 body 的 no-op、库里存了坏 JSON 时的兜底、越界值的响应面。
本文件**不**覆盖（写清楚，别让它冒充全绿）：跨用户隔离（需要第二个用户与口令注入，属另一件事）、
以及 `SystemSetting` 里 key 的具体拼法（那是存储布局，不该被 HTTP 层测试钉死）。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

NOTIFICATION_DEFAULTS: dict[str, Any] = {
    "email_notifications": True,
    "in_app_notifications": True,
    "audit_task_assigned": True,
    "audit_task_completed": True,
    "evidence_created": True,
    "report_generated": True,
    "workpaper_reviewed": True,
    "system_maintenance": False,
}
SYSTEM_DEFAULTS: dict[str, Any] = {
    "theme": "light",
    "language": "zh-CN",
    "timezone": "Asia/Shanghai",
    "date_format": "YYYY-MM-DD",
    "page_size": 20,
    "auto_save_draft": True,
    "show_tutorial": True,
}


def _data(resp: Any) -> dict:
    assert resp.status_code == 200, resp.text[:300]
    body = resp.json()
    # 信封的键是这一层契约的一部分：批 2 之后必须一模一样（多一个少一个都算破坏契约）
    assert {"code", "message", "data"} <= set(body), body
    return body["data"]


def test_get_notifications_fresh_user_returns_documented_defaults(client: TestClient, auth_headers: dict) -> None:
    got = _data(client.get("/api/v1/settings/notifications", headers=auth_headers))
    assert got == NOTIFICATION_DEFAULTS, f"新用户拿到的是默认值集合，任何增删都是行为变化：{got}"


def test_get_system_fresh_user_returns_documented_defaults(client: TestClient, auth_headers: dict) -> None:
    got = _data(client.get("/api/v1/settings/system", headers=auth_headers))
    assert got == SYSTEM_DEFAULTS, got


def test_partial_update_merges_and_is_read_back(client: TestClient, auth_headers: dict) -> None:
    """PUT 只带一个字段 ⇒ 其余字段保持默认，且**这次响应**与**之后 GET** 必须一致。

    这是今天 `_merge_dict` + `exclude_none=True` 的实际形状；下沉到 service 之后
    如果谁把"未提供的字段"当成"要清空"，这条会立刻红。
    """
    updated = _data(client.put("/api/v1/settings/notifications", json={"email_notifications": False}, headers=auth_headers))
    assert updated["email_notifications"] is False
    assert updated["system_maintenance"] is False  # 本来就是默认 False
    assert updated["report_generated"] is True, "未提供的字段被清了"
    again = _data(client.get("/api/v1/settings/notifications", headers=auth_headers))
    assert again == updated, f"写后读不一致：PUT 返回 {updated}，GET 返回 {again}"


def test_empty_body_put_is_a_noop_that_still_returns_current(client: TestClient, auth_headers: dict) -> None:
    first = _data(client.put("/api/v1/settings/system", json={"theme": "dark"}, headers=auth_headers))
    assert first["theme"] == "dark"
    second = _data(client.put("/api/v1/settings/system", json={}, headers=auth_headers))
    assert second == first, "空 body 不该把已有设置冲掉"


def test_corrupt_stored_value_falls_back_to_defaults_without_500(
    client: TestClient, auth_headers: dict, isolated_settings
) -> None:
    """库里存的东西不是合法 JSON ⇒ 今天的兜底是"记 warning + 回默认值"，不是 500。

    这一条专门给重构兜底：把查询下沉时最容易顺手改掉异常边界（比如让 json.loads 直接穿出去）。
    """
    _data(client.put("/api/v1/settings/notifications", json={"in_app_notifications": False}, headers=auth_headers))
    url = isolated_settings.database_url
    assert url.startswith("sqlite"), f"这条用例的前提是临时 sqlite 文件: {url}"
    db_path = Path(url.replace("sqlite+aiosqlite:///", ""))
    user_id = _data(client.get("/api/v1/auth/me", headers=auth_headers))["id"]
    key = f"user_settings:{user_id}:notifications"
    con = sqlite3.connect(db_path)
    try:
        row = con.execute("SELECT key FROM system_settings WHERE key = ?", (key,)).fetchone()
        assert row, f"设置没落库（找不到 {key}），那这条用例的前提就不成立"
        con.execute("UPDATE system_settings SET value = ? WHERE key = ?", ("{不是 JSON", key))
        con.commit()
    finally:
        con.close()
    got = _data(client.get("/api/v1/settings/notifications", headers=auth_headers))
    assert got == NOTIFICATION_DEFAULTS, f"坏值应当回默认值而不是抛：{got}"


@pytest.mark.parametrize("bad_page_size", [1, 500])
def test_out_of_range_page_size_is_rejected_with_422_not_silently_clamped(
    client: TestClient, auth_headers: dict, bad_page_size: int
) -> None:
    """`page_size` 的 `ge=5/le=100` 是**响应面契约**的一部分：批 2 不许把它变成"悄悄夹住"。"""
    resp = client.put("/api/v1/settings/system", json={"page_size": bad_page_size}, headers=auth_headers)
    assert resp.status_code == 422, f"越界值应当 422，实际 {resp.status_code}: {resp.text[:200]}"
    assert _data(client.get("/api/v1/settings/system", headers=auth_headers)) == SYSTEM_DEFAULTS, "被拒的请求不该留下任何写入"
