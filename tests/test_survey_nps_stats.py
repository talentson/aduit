"""特征化测试：`GET /api/v1/survey/nps` 与 `/nps/stats`（重构批 2 第三刀的前置裁判）。

现量覆盖（`git grep -l -i survey HEAD -- tests` = 0 个文件）：这两个端点在改之前**没有任何测试**。
`/stats` 是**派生数字**（NPS = 推荐者% − 贬损者%），而 D3 那一轮已经量过本仓的毛病：
数字面没人核，错了也没人知道。`/nps` 列表则带两个容易悄悄错面的形状：
筛选后的 `total` 与页内排序。所以下沉那些 `session.execute` 之前，
先把"边界怎么归类、分数怎么取整、分页给什么"钉死。

造数走公开写入口 `POST /api/v1/survey/nps`（不 import ORM 模型）——
测试自己拼 ORM 行的话，模型一改就得改测试，而端点契约本来与模型无关。
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

STATS = "/api/v1/survey/nps/stats"


def _post(client: TestClient, headers: dict, score: int, feature: dict | None = None) -> None:
    body: dict[str, Any] = {"user_id": f"u{score}", "score": score}
    if feature is not None:
        body["feature_satisfaction"] = feature
    resp = client.post("/api/v1/survey/nps", json=body, headers=headers)
    assert resp.status_code in (200, 201), f"造数失败 score={score}: {resp.status_code} {resp.text[:200]}"
    assert resp.json()["code"] in (0, "ok", "success"), resp.text[:200]


def _stats(client: TestClient, headers: dict) -> dict[str, Any]:
    resp = client.get(STATS, headers=headers)
    assert resp.status_code == 200, resp.text[:300]
    body = resp.json()
    assert {"code", "message", "data"} <= set(body), body
    return body["data"]


def test_stats_of_no_surveys_is_all_zero_not_missing(client: TestClient, auth_headers: dict) -> None:
    data = _stats(client, auth_headers)
    assert data == {
        "total": 0,
        "nps_score": 0.0,
        "promoters": 0,
        "passives": 0,
        "detractors": 0,
        "avg_score": 0.0,
        "feature_avg_satisfaction": {},
    }, data


def test_score_boundaries_are_classified_exactly(client: TestClient, auth_headers: dict) -> None:
    """9 与 7 这两个边界必须各归其对：6→贬损、7/8→被动、9/10→推荐。

    今天实现的口径是 `>=9` / `7<=x<9` / `<7`（`app/api/survey.py:198-215`）。
    分桶边界一旦被写反（比如把 9 划进被动者），NPS 会静默偏移 20 个点而响应仍是 200 ——
    这正是这条用例存在的理由。
    """
    for score in (6, 7, 8, 9, 10):
        _post(client, auth_headers, score)
    data = _stats(client, auth_headers)
    assert data["total"] == 5, data
    assert (data["promoters"], data["passives"], data["detractors"]) == (2, 2, 1), data
    assert data["nps_score"] == 20.0, f"(2/5-1/5)*100 应为 20.0，实际 {data['nps_score']}"
    assert data["avg_score"] == 8.0, data


def test_nps_is_a_percentage_difference_rounded_to_two_decimals(client: TestClient, auth_headers: dict) -> None:
    """非整除的情形才检验"四舍五入到 2 位"这件事本身：4 条里 1 推荐、2 贬损 ⇒ 25 − 50 = −25.0。"""
    for score in (10, 3, 3, 7):
        _post(client, auth_headers, score)
    data = _stats(client, auth_headers)
    assert data["promoters"] == 1 and data["detractors"] == 2 and data["passives"] == 1, data
    assert data["nps_score"] == -25.0, data
    assert data["avg_score"] == 5.75, f"平均 (10+3+3+7)/4 = 5.75，实际 {data['avg_score']}"


def test_feature_satisfaction_averages_per_feature(client: TestClient, auth_headers: dict) -> None:
    """按功能模块分别求平均，且**按出现次数**分母（不是按记录数）。"""
    _post(client, auth_headers, 9, {"报表": 5, "导出": 3})
    _post(client, auth_headers, 6, {"报表": 1})
    data = _stats(client, auth_headers)
    assert data["feature_avg_satisfaction"] == {"报表": 3.0, "导出": 3.0}, data


def test_stats_requires_login(client: TestClient) -> None:
    """router 级 `Depends(get_current_user)`：匿名不许读到满意度数字。"""
    resp = client.get(STATS)
    assert resp.status_code in (401, 403), f"匿名访问得到了 {resp.status_code}"


@pytest.mark.parametrize("bad_score", [-1, 11])
def test_out_of_range_score_is_rejected_so_it_cannot_warp_the_buckets(
    client: TestClient, auth_headers: dict, bad_score: int
) -> None:
    """`ge=0/le=10` 是**分桶正确性**的一部分：一个 11 分或 -1 分会让 9-10 桶与 <7 桶同时失真。"""
    resp = client.post("/api/v1/survey/nps", json={"user_id": "u-bad", "score": bad_score}, headers=auth_headers)
    assert resp.status_code == 422, f"越界评分被接受了：{resp.status_code} {resp.text[:200]}"
    assert _stats(client, auth_headers)["total"] == 0, "被拒的请求不该留下任何一行统计基数"


# ─── 列表端点（`GET /api/v1/survey/nps`）：分页与筛选的口径 ───────────────────

LIST = "/api/v1/survey/nps"
ITEM_KEYS = {"id", "user_id", "score", "reason", "feature_satisfaction", "suggestions", "created_at"}


def _list(client: TestClient, headers: dict, **params: Any) -> tuple[list[dict], dict]:
    resp = client.get(LIST, params=params, headers=headers)
    assert resp.status_code == 200, resp.text[:300]
    body = resp.json()
    return body["data"], body["meta"]


def _seed_five(client: TestClient, headers: dict) -> None:
    for score in (6, 7, 8, 9, 10):
        _post(client, headers, score)


def test_pages_do_not_repeat_or_drop_rows(client: TestClient, auth_headers: dict) -> None:
    """三页拼起来必须正好是全部 5 条、不重不漏（顺序由 `test_list_is_strictly_newest_first` 单独钉）。"""
    _seed_five(client, auth_headers)
    seen: list[str] = []
    for page in (1, 2, 3):
        items, meta = _list(client, auth_headers, page=page, page_size=2)
        assert meta["total"] == 5, meta
        assert meta["page"] == page and meta["page_size"] == 2, meta
        seen.extend(item["id"] for item in items)
    assert len(seen) == 5 and len(set(seen)) == 5, f"分页有重复或丢行：{seen}"
    assert set(seen) == {i["id"] for i in _list(client, auth_headers, page=1, page_size=100)[0]}


def test_beyond_last_page_is_empty_but_total_still_reports(client: TestClient, auth_headers: dict) -> None:
    _seed_five(client, auth_headers)
    items, meta = _list(client, auth_headers, page=9, page_size=20)
    assert items == [], items
    assert meta["total"] == 5, meta


def test_score_filters_apply_to_the_total_not_only_the_rows(client: TestClient, auth_headers: dict) -> None:
    """**这一条是本页最值钱的断言**：筛过 `min_score` 之后，`meta.total` 必须是筛后的数。

    只把 where 加在取行那条查询、忘了加在计数查询上，是这类分页接口最常见的错法：
    列表明明只剩 3 条，`total` 还报 5，前端于是算出 2 页空白页。
    `app/services/nps_stats.py::list_surveys` 给两条查询都加了 where —— 这条断言就是让它不能退回去。
    """
    _seed_five(client, auth_headers)
    items, meta = _list(client, auth_headers, min_score=8)
    assert [i["score"] for i in items] == [10, 9, 8], items
    assert meta["total"] == 3, f"total 没跟着筛选走：{meta}"

    items, meta = _list(client, auth_headers, min_score=7, max_score=9)
    assert [i["score"] for i in items] == [9, 8, 7], items
    assert meta["total"] == 3, meta


def test_list_is_strictly_newest_first(client: TestClient, auth_headers: dict) -> None:
    """**排序也是契约**：第一页给的是"最近的"，不是"最早的那几条"。

    这条是被变异实验逼出来的：把 `list_surveys` 的 `order_by(...desc())` 改成 `asc()`，
    原来那 11 条断言**全绿**（分页只断集合、筛选那条形如 `[10, 9, 8] or sorted(...)` 的写法
    把升序也放过去了）。顺序翻了不影响"不重不漏"，但首页给用户看的是最老的评分 ——
    对满意度列表来说这是把结论倒过来。所以这里按提交顺序 6,7,8,9,10 断言倒序。
    """
    _seed_five(client, auth_headers)
    items, meta = _list(client, auth_headers, page=1, page_size=100)
    assert meta["total"] == 5, meta
    assert [i["score"] for i in items] == [10, 9, 8, 7, 6], items
    stamps = [i["created_at"] for i in items]
    assert stamps == sorted(stamps, reverse=True), stamps


def test_list_item_shape_is_the_declared_response_fields(client: TestClient, auth_headers: dict) -> None:
    _post(client, auth_headers, 9, {"报表": 4})
    items, _meta = _list(client, auth_headers, page=1, page_size=10)
    assert len(items) == 1, items
    assert set(items[0]) == ITEM_KEYS, sorted(items[0])
    assert items[0]["feature_satisfaction"] == {"报表": 4}, items[0]
