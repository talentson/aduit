"""特征化测试：`POST /api/v1/knowledge/items/bulk` 的去重语义（重构批 2 第六刀的前置裁判）。

现量（`git grep -ln "items/bulk\\|skip_duplicates" HEAD -- tests`）：HEAD 里只有
`tests/test_security_authorization.py` 提到这个路径，而且它矩阵里写的是
**`bulk-delete`**（`:62`），不是 `bulk-create` —— 也就是说"按 title 跳过重复"这套语义
一条测试都没有。`app/api/knowledge.py:646-647` 那段 `select(KnowledgeItem.title).where(title.in_(titles))`
就是这套语义的全部实现，下沉它之前先把脸钉住。

值得单独钉的三件事，都是"看着无害的重构"最容易改坏的：

1. **同一批次内部也去重**（`:664` 的 `existing_titles.add(it.title)`）：
   一次请求里给两条同名，第二条必须 skipped —— 只查库不补批次内集合的实现会给出两条 created。
2. **去重按精确 title**：大小写与首尾空格不同都算不同条目。今天用的是 `in_` 精确匹配，
   谁"顺手改成 `func.lower`/`strip`"就会把两条不同的知识合并成一条。
3. **`skip_duplicates` 默认是 True**（`app/api/schemas.py:174`）：不写这个字段就等于要跳过重复。
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

BULK = "/api/v1/knowledge/items/bulk"
ITEMS = "/api/v1/knowledge/items"
RESULT_KEYS = {"id", "title", "status", "error"}
BULK_KEYS = {"total", "created", "skipped", "failed", "items"}


def _item(title: str, category: str, content: str = "正文") -> dict[str, Any]:
    return {"title": title, "content": content, "category": category}


def _data(client: TestClient, headers: dict, path: str, **params: Any) -> dict:
    resp = client.get(path, params=params, headers=headers)
    assert resp.status_code == 200, resp.text[:300]
    return resp.json()["data"]


def _bulk(client: TestClient, headers: dict, items: list[dict], **extra: Any) -> dict:
    resp = client.post(BULK, json={"items": items, **extra}, headers=headers)
    assert resp.status_code == 200, f"批量创建失败: {resp.status_code} {resp.text[:300]}"
    body = resp.json()
    assert {"code", "message", "data"} <= set(body), body
    return body["data"]


def _count_in_category(client: TestClient, headers: dict, category: str) -> int:
    """按 category 数条数：列表端点没有标题过滤器，但 category 过滤 + `total` 够用。"""
    return _data(client, headers, ITEMS, category=category, page=1, page_size=1)["total"]


def test_bulk_response_shape_and_per_item_status(client: TestClient, auth_headers: dict) -> None:
    data = _bulk(
        client,
        auth_headers,
        [_item("批量甲", "bulk_shape"), _item("批量乙", "bulk_shape"), _item("批量丙", "bulk_shape")],
    )
    assert set(data) == BULK_KEYS, sorted(data)
    assert (data["total"], data["created"], data["skipped"], data["failed"]) == (3, 3, 0, 0), data
    assert len(data["items"]) == 3, data["items"]
    assert set(data["items"][0]) == RESULT_KEYS, sorted(data["items"][0])
    for row in data["items"]:
        assert row["status"] == "created", row
        assert row["id"], f"created 的行必须能给得出 id：{row}"
    assert _count_in_category(client, auth_headers, "bulk_shape") == 3


def test_skip_duplicates_is_the_default(client: TestClient, auth_headers: dict) -> None:
    """不写 `skip_duplicates` 就等于 True —— 这条断言钉的是**默认值**，不是参数处理。"""
    data = _bulk(client, auth_headers, [_item("同名默认", "bulk_default"), _item("同名默认", "bulk_default")])
    assert (data["created"], data["skipped"]) == (1, 1), data
    assert [i["status"] for i in data["items"]] == ["created", "skipped"], data["items"]


def test_duplicates_inside_one_batch_are_skipped_not_merged_silently(
    client: TestClient, auth_headers: dict
) -> None:
    """批次内去重：库里本来没有这个 title，两条同名仍然只落一条。"""
    data = _bulk(
        client,
        auth_headers,
        [_item("批次内重复", "bulk_inbatch"), _item("另一条", "bulk_inbatch"), _item("批次内重复", "bulk_inbatch")],
    )
    assert (data["total"], data["created"], data["skipped"]) == (3, 2, 1), data
    assert [i["status"] for i in data["items"]] == ["created", "created", "skipped"], data["items"]
    assert data["items"][2]["id"] is None, f"skipped 的行不该带 id：{data['items'][2]}"
    assert _count_in_category(client, auth_headers, "bulk_inbatch") == 2


def test_pre_existing_title_is_skipped(client: TestClient, auth_headers: dict) -> None:
    """跨请求去重：先单条建一个 title，再批量提交它 —— 必须走那条 `select ... in_` 查到。"""
    resp = client.post(
        ITEMS,
        json=_item("已存在的标题", "bulk_pre"),
        headers=auth_headers,
    )
    assert resp.status_code == 200, resp.text[:300]
    data = _bulk(client, auth_headers, [_item("已存在的标题", "bulk_pre"), _item("新标题", "bulk_pre")])
    assert [i["status"] for i in data["items"]] == ["skipped", "created"], data["items"]
    assert _count_in_category(client, auth_headers, "bulk_pre") == 2


def test_dedup_is_exact_match_on_title(client: TestClient, auth_headers: dict) -> None:
    """大小写与空格不同 = 不同条目。改成"不区分大小写"看着像改进，实际会把两条不同知识合并。

    第一版这条是**空断言**（自己跑变异跑出来的）：四个写法全塞进同一个批次时，批次内判重走的是
    `app/api/knowledge.py` 那个 Python `set`（`existing_titles.add(it.title)`），那条 SQL 收到的
    四个 title 库里一个都没有 ⇒ 变异（只把 WHERE 换成 `func.lower(...)`）读数仍是 created=4。
    把变体先落库再二次提交后，`where` 单独降级**还是**测不出来，原因是投影返回的是库里那一条的
    原文（`select(KnowledgeItem.title)`），而调用方拿**提交的那一条**去 `in` 判：
    库里 `PRECISE` / 提交 `precise` 时，两边都 lower 后 WHERE 命中了，集合里装的却是 `PRECISE`，
    Python 那一步仍然判"不重复"。所以钉住的是完整的那个改法（投影 + 条件一起归一化）：
    `select(func.lower(...)).where(func.lower(...).in_([t.lower() ...]))` 会让 `precise` 变 skipped ⇒ 红。
    末尾一段是同一条查询的正向可达性证明：库里真有精确相等的 title 时它必须查得出来
    （把条件换成 `false()` 只能打红这一段，打不红前两段）—— 否则"没合并"只是因为什么都没匹配上。
    """
    seeded = _bulk(client, auth_headers, [_item(t, "bulk_exact") for t in ["精确匹配", "PRECISE"]])
    assert (seeded["created"], seeded["skipped"]) == (2, 0), seeded

    variants = _bulk(client, auth_headers, [_item(t, "bulk_exact") for t in ["精确匹配 ", "precise"]])
    assert (variants["created"], variants["skipped"]) == (2, 0), (
        f"精确匹配的去重把不同写法合并了：{variants}"
    )

    exact_again = _bulk(client, auth_headers, [_item(t, "bulk_exact") for t in ["精确匹配", "PRECISE"]])
    assert (exact_again["created"], exact_again["skipped"]) == (0, 2), (
        f"库里就躺着精确相等的 title，这条查询却没认出来 —— 上一段的『没合并』是假的：{exact_again}"
    )
    assert _count_in_category(client, auth_headers, "bulk_exact") == 4


def test_skip_duplicates_false_creates_every_row(client: TestClient, auth_headers: dict) -> None:
    data = _bulk(
        client,
        auth_headers,
        [_item("显式不跳过", "bulk_off"), _item("显式不跳过", "bulk_off")],
        skip_duplicates=False,
    )
    assert (data["created"], data["skipped"]) == (2, 0), data
    assert _count_in_category(client, auth_headers, "bulk_off") == 2


def test_empty_batch_is_rejected_before_any_query(client: TestClient, auth_headers: dict) -> None:
    """`min_length=1` ⇒ 空批次连库都不该问（响应里也不该有那一类）。"""
    resp = client.post(BULK, json={"items": [], "skip_duplicates": True}, headers=auth_headers)
    assert resp.status_code == 422, resp.text[:200]


def test_batch_over_the_ceiling_is_rejected(client: TestClient, auth_headers: dict) -> None:
    """上限 500 是 `max_length` 定的；超了必须整单拒绝，而不是"收前 500 条"。"""
    items = [_item(f"超量_{i}", "bulk_ceiling") for i in range(501)]
    resp = client.post(BULK, json={"items": items}, headers=auth_headers)
    assert resp.status_code == 422, resp.status_code


def test_failed_counter_stays_zero_for_a_wellformed_batch(
    client: TestClient, auth_headers: dict
) -> None:
    """`status="failed"` 这一支今天只可能由**存储层报错**触发（`app/api/knowledge.py:669-671`）。

    合法的载荷走不到它：字段校验在 Pydantic 就挡住空值/空标题，而 `title` 不是唯一索引，
    重名也不是错误（重名的处置是 skipped）。这条断言不是"failed 没用"，
    而是钉住"计数不会把 created 漏算成 failed"—— 三个计数与 total 必须自洽。
    """
    data = _bulk(client, auth_headers, [_item("计数自洽", "bulk_counts")])
    assert data["failed"] == 0, data
    assert data["created"] + data["skipped"] + data["failed"] == data["total"], data
    assert {i["status"] for i in data["items"]} <= {"created", "skipped", "failed"}, data["items"]


@pytest.mark.parametrize(
    ("path", "body"),
    [
        (BULK, {"items": [{"title": "匿名批量", "content": "正文"}]}),
        (ITEMS, {"title": "匿名单条", "content": "正文"}),
    ],
)
def test_bulk_and_list_require_login(client: TestClient, path: str, body: dict) -> None:
    """401 面：路由级 `Depends(get_current_user)`（`app/api/knowledge.py:49`）。

    载荷给的是**合法形状** —— 否则 422（校验先跑）会顶掉 401，这条断言就变成了
    "测了 Pydantic 而不是测了闸"。`tests/test_security_authorization.py` 的矩阵里
    只有 `bulk-delete`，没有创建这条路 —— 这张脸过去是没人看的。
    """
    assert client.post(path, json=body).status_code == 401, path
