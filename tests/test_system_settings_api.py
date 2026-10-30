"""特征化测试：`app/api/system.py` 的系统设置面（重构批 2 第四刀的前置裁判）。

现量（`git grep -n -E "system/settings|/system/config|/system/metrics" HEAD -- tests`）：
这 6 条路由只有**两个面**碰过 —— `GET /system/settings` 的 401（`tests/test_api.py:118`）和
`GET /system/metrics` 的 403（`tests/test_security_authorization.py:266`，那里已经把
`metrics_token` 清成空串再断，本文件不再重复它）。
**写、读单键、改、删、`/config` 的合并与降级** 五张脸一条测试都没有。
本文件走 HTTP 面，造数只经公开写入口 `PUT /system/settings/{key}`，不 import ORM ——
模型改了不该拖着契约一起改。

钉住的三类"今天就是这样"的形状，将来改成可分辨时**这几条会红**，那是有意的：

* `PUT` 不带 `description` 会把已有的说明**清掉**（`payload.description` 默认 None 就直接赋值），
  部分更新（PATCH 语义）与整体替换（PUT 语义）在这里混着用了；
* `updated_by` 只在调用者 id 能解析成 UUID 时才换 —— 换不掉的那一次，值改了、署名还是上一个人的；
* `GET /config` 里读 `public_config:%` 那一段整个包在 `except Exception: pass` 里，
  于是"读不动系统设置表"与"没人配过公开项"在响应上**一模一样**。
  这和 `aggregate.py` 的 `fetch_recent_projects` 是同一族（见
  `tests/test_aggregate_dashboard.py::test_read_failure_currently_shows_up_as_no_data`），
  登记而不顺手修：分层的那一刀里不能混进行为变化。
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user

BASE = "/api/v1/system"
SETTINGS = f"{BASE}/settings"
CONFIG = f"{BASE}/config"

SETTING_KEYS = {"id", "key", "value", "description", "updated_by", "created_at", "updated_at"}
PAGE_KEYS = {"items", "total", "page", "page_size", "total_pages"}


def _put(client: TestClient, headers: dict, key: str, value: str, **extra: Any) -> dict:
    resp = client.put(f"{SETTINGS}/{key}", json={"value": value, **extra}, headers=headers)
    assert resp.status_code == 200, f"写入失败 key={key}: {resp.status_code} {resp.text[:200]}"
    return resp.json()["data"]


def _get(client: TestClient, path: str, headers: dict | None = None, **params: Any):
    return client.get(path, params=params, headers=headers or {})


def _data(client: TestClient, headers: dict, path: str, **params: Any) -> dict:
    resp = _get(client, path, headers, **params)
    assert resp.status_code == 200, resp.text[:300]
    body = resp.json()
    assert {"code", "message", "data"} <= set(body), body
    return body["data"]


def test_list_is_ordered_by_key_not_by_insertion(
    client: TestClient, auth_headers: dict
) -> None:
    """`order_by(key.asc())` 必须在起作用 —— 用**故意倒着写**的三行来逼它。

    这条是被变异实验改出来的。原来那版写 `a/b/c` 三个键再断"整体升序"，
    把 `order_by` 整条删掉，三条断言**全绿**：库里本来就只剩这几行，
    而它们的插入顺序恰好也是字典序 —— 那样的断言等于没断。
    现在按 `zz / mm / aa` 的次序写入：插入序（= SQLite 的 rowid 序）与 key 序相反，
    删掉 order_by 就会露出来。
    """
    for k in ("zz_order_probe", "mm_order_probe", "aa_order_probe"):
        _put(client, auth_headers, k, "1")

    data = _data(client, auth_headers, SETTINGS, page=1, page_size=2)
    assert set(data) == PAGE_KEYS, sorted(data)
    assert len(data["items"]) == 2, data
    assert data["page"] == 1 and data["page_size"] == 2, data

    collected: list[str] = []
    page = 1
    total = data["total"]
    while True:
        d = _data(client, auth_headers, SETTINGS, page=page, page_size=2)
        assert d["total"] == total, "翻页途中总数变了"
        collected.extend(i["key"] for i in d["items"])
        if not d["items"]:
            break
        page += 1
        assert page < 400, "分页没有走到尽头"
    assert len(collected) == len(set(collected)) == total, "分页不重不漏对不上总数"
    probes = [k for k in collected if k.endswith("_order_probe")]
    assert probes == ["aa_order_probe", "mm_order_probe", "zz_order_probe"], (
        f"不是按 key 升序（写入次序是 zz/mm/aa）：{probes}"
    )
    assert collected == sorted(collected), "整页拼起来不是全局升序"


def total_pages_math(total: int, page_size: int) -> int:
    return (total + page_size - 1) // page_size


def test_total_pages_follows_the_first_page_not_the_empty_one(
    client: TestClient, auth_headers: dict
) -> None:
    """`total_pages = ceil(total / page_size)` —— 前端靠它决定"还有没有下一页"。"""
    _put(client, auth_headers, "zz_probe_pages", "1")
    data = _data(client, auth_headers, SETTINGS, page=1, page_size=7)
    assert data["total_pages"] == total_pages_math(data["total"], 7), data


def test_page_size_above_the_ceiling_is_rejected(client: TestClient, auth_headers: dict) -> None:
    """`page_size` 有 `le=100` 这道闸：超了是 422，而不是"给多少拿多少"。"""
    assert _get(client, SETTINGS, auth_headers, page_size=500).status_code == 422


def test_total_counts_rows_the_page_did_not_show(client: TestClient, auth_headers: dict) -> None:
    """"这一页只有 2 条"不等于"一共 2 条"：total 是全表数，与 page_size 无关。"""
    _put(client, auth_headers, "zz_probe_total", "1")
    big = _data(client, auth_headers, SETTINGS, page=1, page_size=100)
    small = _data(client, auth_headers, SETTINGS, page=1, page_size=1)
    assert big["total"] == small["total"], (big["total"], small["total"])
    assert len(small["items"]) == 1


def test_unknown_key_answers_404_with_the_key_in_the_message(client: TestClient, auth_headers: dict) -> None:
    resp = _get(client, f"{SETTINGS}/zz_never_written", auth_headers)
    assert resp.status_code == 404, resp.text[:200]
    assert "zz_never_written" in resp.text, resp.text[:200]


def test_put_then_get_returns_the_declared_field_set(client: TestClient, auth_headers: dict) -> None:
    data = _put(client, auth_headers, "shape_probe", "v1", description="说明一")
    assert set(data) == SETTING_KEYS, sorted(data)
    assert data["key"] == "shape_probe" and data["value"] == "v1", data
    assert data["description"] == "说明一", data
    assert data["created_at"] and data["updated_at"], data
    again = _data(client, auth_headers, f"{SETTINGS}/shape_probe")
    assert again["id"] == data["id"], "第二次读到的必须是同一行"


def test_second_put_updates_the_same_row_instead_of_adding_one(client: TestClient, auth_headers: dict) -> None:
    first = _put(client, auth_headers, "upsert_probe", "v1")
    second = _put(client, auth_headers, "upsert_probe", "v2")
    assert second["id"] == first["id"], "PUT 到同一个 key 必须落在同一行上"
    assert second["value"] == "v2", second
    before = _data(client, auth_headers, SETTINGS, page=1, page_size=1)["total"]
    _put(client, auth_headers, "upsert_probe", "v3")
    after = _data(client, auth_headers, SETTINGS, page=1, page_size=1)["total"]
    assert after == before, f"第三次 PUT 多开了一行：{before} -> {after}"


def test_updated_by_is_a_parsable_caller_id(client: TestClient, auth_headers: dict) -> None:
    """`updated_by` 是 `safe_uuid(user["id"])` 的产物 —— 谁改的要查得出来（审计面）。"""
    data = _put(client, auth_headers, "who_probe", "v1")
    assert data["updated_by"], f"改了却没人记名：{data}"
    uuid.UUID(data["updated_by"])  # 抛异常就是"署名不是一条能反查的 id"


def test_a_non_uuid_caller_leaves_the_previous_signature(
    client: TestClient, auth_headers: dict
) -> None:
    """**今天真实存在的第三件坏行为**（钉住它）。

    `upsert_setting` 是 `if updated_by: setting.updated_by = updated_by` —— 只有当调用者 id
    能解析成 UUID 时才换署名。于是拿不到 UUID 身份的那一次修改**值变了、署名没变**，
    系统设置上留下的还是上一个人的名字。审计上这是"谁改的"最坏的一种失真：
    不是记错，是记成了别人。
    """
    first = _put(client, auth_headers, "stale_sig_probe", "v1")
    assert first["updated_by"], first

    client.app.dependency_overrides[get_current_user] = lambda: {
        "id": "not-a-uuid",
        "role": "admin",
        "username": "imported",
    }
    try:
        resp = client.put(f"{SETTINGS}/stale_sig_probe", json={"value": "v2"})
        assert resp.status_code == 200, resp.text[:200]
    finally:
        client.app.dependency_overrides.pop(get_current_user, None)

    after = _data(client, auth_headers, f"{SETTINGS}/stale_sig_probe")
    assert after["value"] == "v2", after
    assert after["updated_by"] == first["updated_by"], (
        f"非 UUID 的调用者把署名换掉了，这条断言要跟着改口径：{after}"
    )


def test_put_without_description_clears_the_previous_one(client: TestClient, auth_headers: dict) -> None:
    """**今天真实存在的坏行为**（钉住它）。

    `SystemSettingUpdate.description` 默认 None，而 `upsert_setting` 是
    `setting.description = payload.description` 无条件赋值 —— 只改值不带说明，
    旧说明就被抹掉了。这与同仓 `settings.py` 的 `_merge_dict`（只合并非 None 字段）
    是两个口径。改成部分更新时**这条会红**，那时要在提交信息里说清为什么改。
    """
    _put(client, auth_headers, "clobber_probe", "v1", description="别丢")
    assert _data(client, auth_headers, f"{SETTINGS}/clobber_probe")["description"] == "别丢"
    after = _put(client, auth_headers, "clobber_probe", "v2")
    assert after["description"] is None, f"没带 description 的那次 PUT 把旧说明留下了：{after}"


def test_empty_value_is_rejected_so_an_empty_setting_cannot_be_written(
    client: TestClient, auth_headers: dict
) -> None:
    resp = client.put(f"{SETTINGS}/empty_probe", json={"value": ""}, headers=auth_headers)
    assert resp.status_code == 422, resp.text[:200]
    assert _get(client, f"{SETTINGS}/empty_probe", auth_headers).status_code == 404


def test_delete_removes_the_row_and_a_second_delete_is_404(client: TestClient, auth_headers: dict) -> None:
    _put(client, auth_headers, "del_probe", "v1")
    resp = client.delete(f"{SETTINGS}/del_probe", headers=auth_headers)
    assert resp.status_code == 200, resp.text[:200]
    assert resp.json()["data"] == {"deleted": True, "key": "del_probe"}, resp.text[:200]
    assert _get(client, f"{SETTINGS}/del_probe", auth_headers).status_code == 404
    assert client.delete(f"{SETTINGS}/del_probe", headers=auth_headers).status_code == 404


def test_config_carries_the_static_keys(client: TestClient, auth_headers: dict) -> None:
    data = _data(client, auth_headers, CONFIG)
    static = {
        "default_audit_type": "financial",
        "max_upload_size": 50 * 1024 * 1024,
        "session_timeout": 3600,
    }
    for k, v in static.items():
        assert data[k] == v, (k, data.get(k))
    assert {"llm_provider", "version", "env", "debug"} <= set(data), sorted(data)
    assert isinstance(data["version"], str) and data["version"], data["version"]


def test_config_merges_public_prefixed_rows_json_first_raw_otherwise(
    client: TestClient, auth_headers: dict
) -> None:
    """`public_config:` 前缀的行去掉前缀并进 config；能 `json.loads` 的用解析值，不能的原样给。"""
    _put(client, auth_headers, "public_config:tile_probe", "12")
    _put(client, auth_headers, "public_config:text_probe", "不是 JSON")
    data = _data(client, auth_headers, CONFIG)
    assert data["tile_probe"] == 12, data.get("tile_probe")
    assert data["text_probe"] == "不是 JSON", data.get("text_probe")


def test_config_read_failure_currently_shows_up_as_no_overrides(
    client: TestClient, auth_headers: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """**今天真实存在的坏行为**（第二件，与 aggregate 看板同族）。

    `get_public_config` 把读 `public_config:%` 的那段整个包在 `except Exception: pass` 里：
    读不动表 = 没有配过公开项，两者在响应上完全一样，HTTP 还是 200。
    这里把模块命名空间里的 `SystemSetting` 换成一个构造期就炸的对象来证明这条路真的通。
    """
    _put(client, auth_headers, "public_config:keepme_probe", "1")
    assert _data(client, auth_headers, CONFIG)["keepme_probe"] == 1, "前提：覆盖项本来能读出来"

    class _Broken:
        key = None  # select(_Broken).where(_Broken.key.like(...)) 构造期就炸

    monkeypatch.setattr("app.services.system_settings_store.SystemSetting", _Broken)
    data = _data(client, auth_headers, CONFIG)
    assert "keepme_probe" not in data, "读失败今天被伪装成没人配过 —— 这条断言钉住这个坏形状"
    assert data["default_audit_type"] == "financial", "静态那半照旧返回，所以看起来更像正常"


@pytest.mark.parametrize("path", [SETTINGS, CONFIG])
def test_settings_and_config_require_login(client: TestClient, path: str) -> None:
    """`SETTINGS` 的 401 面在 `tests/test_api.py:118` 已经钉过；这里把两张脸放在一起，
    是因为下沉那一刀同时动了这个模块，谁都不该在没登录时被悄悄放行。"""
    assert _get(client, path).status_code == 401, path
