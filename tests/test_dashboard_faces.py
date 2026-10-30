"""特征化测试：`app/api/dashboard.py` 的三张脸（任务 #35 的前置裁判）。

现量（`git grep -n "dashboard/summary\\|dashboard/trends\\|audit-log" HEAD -- tests`）：
HEAD 里只回一行，而且是 `tests/test_human_journey_findings.py:531` 的一句**注释**，
不是用例；`tests/test_security_authorization.py:201` 打的是 `/api/v1/aggregate/dashboard`
（另一个端点，已由 `163e6cf` 覆盖）。也就是说 `app/api/dashboard.py` 这三张脸
（`/summary`、`/trends`、`/audit-log/*`）**没有任何一条用例真的打过。**

这批断言里最值钱的是前两条。`GET /dashboard/trends` 在 `5209ad4` 那笔提交时**不是趋势**：
`app/api/dashboard.py`（改前的 `:283-289`）把"当前总量"除成等差数列（前 n−1 个桶各给 `total // n`，
最后一个桶给余数），桶的日期却是真日期。而 `Dashboard.tsx:175-181`
把这份 label/value 直接画在首页上。所以那里用一个**没有历史可编**的口径来演示：
`metric=audit` 读的是本进程的内存日志，先记录 6 条全在"刚刚"的事件，再问三个桶 ——
旧实现给"过去三段各 2 条"，真实分桶之后必须是 `[0, 0, ≥6]`（那条断言在修复那一趟是红的，
红在被测代码上，不是靠放宽断言过关）。第二条钉的是**改完才会成立**的那个性质：
各桶之和（+ `unplaced`）必须等于总量 —— 旧代码是"造"出来的数列，天生相加等于总量，
所以这条性质过去没人需要守；现在桶边界要是写歪（例如最后一桶上端不开放）就会凭空丢行。

后面钉的是同族的老毛病（与 `aggregate.py`、`system.py:/config` 同一类，本笔**不修**）：
`/summary` 里九处 `except Exception` 把"读不动"写成 0，
而 `/trends` 用同一张表报的是真数 —— 同一个库、两个答案，看板不会说哪一个是因为什么。
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.container import get_container
from app.infrastructure.audit_models import AuditEvent
from app.infrastructure.models import KnowledgeItem

BASE = "/api/v1/dashboard"
SUMMARY = f"{BASE}/summary"
TRENDS = f"{BASE}/trends"
RECENT = f"{BASE}/audit-log/recent"
STATS = f"{BASE}/audit-log/stats"
RECORD = f"{BASE}/audit-log/record"

TREND_SUMMARY_KEYS = {
    "current_total",
    "bucket_count",
    "per_bucket_avg",
    "max_value",
    "min_value",
    # `unplaced` 是真实分桶带出来的第六个描述符：归一不了时间戳的行不丢，如实报数，
    # 由 `test_trend_bars_always_sum_to_the_total` 用 "各桶之和 + unplaced == 总量" 钉住。
    "unplaced",
}
POINT_KEYS = {"bucket", "label", "value", "extra"}


def _data(client: TestClient, headers: dict, path: str, **params: Any) -> dict:
    resp = client.get(path, params=params, headers=headers)
    assert resp.status_code == 200, resp.text[:300]
    body = resp.json()
    assert {"code", "message", "data"} <= set(body), body
    return body["data"]


async def _add_knowledge(count: int, *, age_days: int = 0) -> None:
    db = get_container().database()
    stamp = datetime.now(UTC) - timedelta(days=age_days)
    async with db.session() as session:
        for i in range(count):
            session.add(
                KnowledgeItem(
                    title=f"看板种子 {age_days}d {i}",
                    content="正文",
                    category="general",
                    created_at=stamp,
                )
            )
        await session.commit()


async def _chain_rows() -> int:
    db = get_container().database()
    async with db.session() as session:
        return int((await session.execute(select(func.count()).select_from(AuditEvent))).scalar_one())


def _record(client: TestClient, headers: dict, action: str, success: bool = True) -> dict:
    resp = client.post(RECORD, json={"action": action, "success": success}, headers=headers)
    assert resp.status_code == 200, resp.text[:200]
    return resp.json()["data"]


def test_trends_puts_each_event_in_the_window_it_really_happened_in(
    client: TestClient, auth_headers: dict
) -> None:
    """改后的口径（本来的脸见 `5209ad4` 这笔提交的说明与 git diff）。

    这一条原来钉的是**等差摊派律**：`app/api/dashboard.py` 把 `current_total` 除成
    `per_bucket` 铺满所有桶，label/bucket 却是真日期，而首页真的在画它
    （`frontend/src/modules/dashboard/pages/Dashboard.tsx:175-181`）。
    用 `metric=audit` 演示最干净：那条口径读的就是本进程的内存日志，
    刚记 6 条（全在"刚刚"）问 3 个桶，旧实现会答"过去三天各 2 条"。

    **这条断言在修复那一趟是红的**（旧代码给 `[2, 2, 2]`，新代码给 `[0, 0, 6]`），
    红得正是我们要的：改的是被测代码，不是断言迁就。现在钉的是真实分桶 ——
    六条事件全落在最后一个桶里，前面两个桶必须是 0。
    """
    for action in ("act_a1", "act_a2", "act_a3", "act_a4", "act_a5", "act_a6"):
        _record(client, auth_headers, action)

    data = _data(client, auth_headers, TRENDS, metric="audit", granularity="day", bucket_count=3)
    values = [p["value"] for p in data["points"]]
    assert len(values) == 3, values
    assert values[2] >= 6, f"刚刚发生的 6 条没全落在当前桶：{values}"
    assert values[0] == 0 and values[1] == 0, f"过去两天本来一条事件都没有，却在图上有了高度：{values}"


async def test_a_backdated_row_lands_in_its_own_period_not_the_newest_bar(
    client: TestClient, auth_headers: dict
) -> None:
    """**真实分桶的正例**：三条三天前的行必须落在"三天前"那一侧，两条现在的行落在最后一根柱。

    这条是补齐牙用的。`tests/conftest.py` 造的测试库里所有数据都是"刚刚"造的，
    于是"各桶之和 == 总量"那种记账式断言抓不到"放错桶"也抓不到"丢行"——
    全落在同一根柱上时两个断言都成立。所以这里用 `created_at` **倒着种**，
    并且只断增量（不断绝对值，避开 bootstrap 已有的几千行）：
    - 新柱比原来高 2 ⇒ 证明"现在"的行确实进了最后一桶（写成 `idx = j - 1` 那种错位会红）；
    - 除最后一桶以外的桶总和高 3 ⇒ 证明三天前的行没被塞进新桶，也没被丢掉。
    """
    before = _data(client, auth_headers, TRENDS, metric="knowledge", granularity="day", bucket_count=6)
    bars_before = [p["value"] for p in before["points"]]

    await _add_knowledge(3, age_days=3)
    await _add_knowledge(2, age_days=0)

    after = _data(client, auth_headers, TRENDS, metric="knowledge", granularity="day", bucket_count=6)
    bars_after = [p["value"] for p in after["points"]]

    assert after["summary"]["current_total"] == before["summary"]["current_total"] + 5, after["summary"]
    assert bars_after[-1] - bars_before[-1] == 2, (bars_before, bars_after)
    assert sum(bars_after[:-1]) - sum(bars_before[:-1]) == 3, (bars_before, bars_after)


def test_trend_bars_always_sum_to_the_total(client: TestClient, auth_headers: dict) -> None:
    """**这次修复要守住的不变式**：各桶之和（加上放不进时间轴的 `unplaced`）必须等于总量。

    旧实现不需要这条 —— 它是"造"出来的数列，天生相加等于总量。
    真实分桶之后这才成为一个会被写坏的性质：桶边界写歪（比如最后一桶上端不开放）
    就会**凭空丢行**，图上看起来正常，底下的数却对不上。
    """
    _record(client, auth_headers, "act_sum_check")
    for metric in ("audit", "knowledge", "projects", "evidences"):
        data = _data(client, auth_headers, TRENDS, metric=metric, bucket_count=5)
        s = data["summary"]
        total_of_bars = sum(p["value"] for p in data["points"])
        assert total_of_bars + s["unplaced"] == s["current_total"], (
            metric, s, total_of_bars, [p["value"] for p in data["points"]]
        )


def test_trends_buckets_are_real_dates_ending_now(client: TestClient, auth_headers: dict) -> None:
    data = _data(client, auth_headers, TRENDS, metric="audit", granularity="day", bucket_count=4)
    points = data["points"]
    assert set(points[0]) == POINT_KEYS, sorted(points[0])
    stamps = [datetime.fromisoformat(p["bucket"]) for p in points]
    assert stamps == sorted(stamps), stamps
    assert all(p["label"] for p in points), points
    age_hours = (datetime.now(UTC) - stamps[-1]).total_seconds() / 3600
    assert -1 <= age_hours <= 1, f"最后一个桶不是'现在'：{stamps[-1]}"


def test_trends_single_bucket_reports_the_whole_total(client: TestClient, auth_headers: dict) -> None:
    """`bucket_count=1` 时那一个桶 = 总量 —— 这条是等差律的分母，也是前端"当前值"的来源。"""
    one = _data(client, auth_headers, TRENDS, metric="audit", granularity="day", bucket_count=1)
    assert one["summary"]["current_total"] == one["summary"]["max_value"], one["summary"]
    assert [p["value"] for p in one["points"]] == [one["summary"]["current_total"]], one["points"]


def test_trends_summary_carries_exactly_the_six_descriptors(client: TestClient, auth_headers: dict) -> None:
    data = _data(client, auth_headers, TRENDS, metric="audit", granularity="week", bucket_count=2)
    assert set(data["summary"]) == TREND_SUMMARY_KEYS, sorted(data["summary"])
    assert data["metric"] == "audit" and data["granularity"] == "week", data
    s = data["summary"]
    assert s["per_bucket_avg"] == round(s["current_total"] / max(1, s["bucket_count"]), 2), s


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"metric": "moon"}, 400),
        ({"granularity": "hour"}, 422),
        ({"bucket_count": 0}, 422),
        ({"bucket_count": 61}, 422),
    ],
)
def test_trends_refuses_unknown_metric_and_out_of_range_arguments(
    client: TestClient, auth_headers: dict, params: dict, expected: int
) -> None:
    resp = client.get(TRENDS, params=params, headers=auth_headers)
    assert resp.status_code == expected, f"{params} -> {resp.status_code} {resp.text[:200]}"


def test_summary_sections_have_the_declared_shapes(client: TestClient, auth_headers: dict) -> None:
    data = _data(client, auth_headers, SUMMARY)
    assert {"projects", "evidences", "knowledge", "rules", "cases", "llm", "cache"} <= set(data), sorted(data)
    assert {"total", "active", "draft"} == set(data["projects"]), data["projects"]
    assert {"total", "pending", "total_amount"} == set(data["evidences"]), data["evidences"]
    assert set(data["knowledge"]) == {"total"}, data["knowledge"]
    assert isinstance(data["generated_at"], str) and data["generated_at"], data
    assert isinstance(data["uptime_seconds"], (int, float)), data["uptime_seconds"]
    assert data["projects"]["draft"] == data["projects"]["total"] - data["projects"]["active"], data["projects"]


@pytest.mark.parametrize("metric", ["projects", "evidences", "knowledge"])
def test_every_summary_metric_has_a_trends_twin(client: TestClient, auth_headers: dict, metric: str) -> None:
    """三个口径在两处都出现时必须是同一个数 —— 否则"看板对不上"没有裁判。"""
    summary = _data(client, auth_headers, SUMMARY)
    trends = _data(client, auth_headers, TRENDS, metric=metric, bucket_count=1)
    if metric == "projects":
        mine = summary["projects"]["total"]
    elif metric == "evidences":
        mine = summary["evidences"]["total"]
    else:
        mine = summary["knowledge"]["total"]
    assert trends["summary"]["current_total"] == mine, (metric, mine, trends["summary"])


async def test_summary_read_failure_currently_shows_up_as_zero_for_that_section(
    client: TestClient, auth_headers: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """**今天真实存在的坏行为**（与 `aggregate.py`、`system.py:/config` 同族）。

    `dashboard.py:139-146` 把知识库统计包在 `except Exception: 写 0` 里。
    先让 `/trends` 用真数证明"库里确实有内容"，再把 `KnowledgeItem` 换成会让查询
    构造期就炸的对象：`/summary` 照旧 200，`knowledge.total` 变成 0，
    而**其它六节仍是真数** —— 这种"只有一节归零"的响应最难被看出是故障。
    """
    await _add_knowledge(3)
    trends = _data(client, auth_headers, TRENDS, metric="knowledge", bucket_count=1)
    assert trends["summary"]["current_total"] >= 3, trends["summary"]
    before = _data(client, auth_headers, SUMMARY)
    assert before["knowledge"]["total"] == trends["summary"]["current_total"], before

    class _Broken:
        created_at = None
        __tablename__ = "knowledge_items"

    monkeypatch.setattr("app.api.dashboard.KnowledgeItem", _Broken)
    summary = _data(client, auth_headers, SUMMARY)
    assert summary["knowledge"] == {"total": 0}, summary["knowledge"]
    assert summary["projects"] == before["projects"], "归零的不止那一节，这条读数的意义就变了"
    assert summary["evidences"] == before["evidences"], "同上"


def test_record_then_recent_round_trips_the_same_entry(client: TestClient, auth_headers: dict) -> None:
    created = _record(client, auth_headers, "act_roundtrip", success=True)
    assert created["action"] == "act_roundtrip", created
    assert created["success"] is True, created
    assert created["actor"], f"记录完了却不知道是谁：{created}"
    data = _data(client, auth_headers, RECENT, action="act_roundtrip")
    assert [i["entry_id"] for i in data["items"]] == [created["entry_id"]], data
    assert data["total"] == 1, data


def test_recent_filters_by_success_and_caps_limit(client: TestClient, auth_headers: dict) -> None:
    _record(client, auth_headers, "act_ok_only", success=True)
    _record(client, auth_headers, "act_bad_only", success=False)
    ok = _data(client, auth_headers, RECENT, action="act_ok_only", success=True)
    assert [i["action"] for i in ok["items"]] == ["act_ok_only"], ok
    bad = _data(client, auth_headers, RECENT, success=False, limit=500)
    assert all(i["success"] is False for i in bad["items"]), bad["items"][:2]
    assert client.get(RECENT, params={"limit": 0}, headers=auth_headers).status_code == 422
    assert client.get(RECENT, params={"limit": 501}, headers=auth_headers).status_code == 422


def test_stats_counts_match_the_list_and_tops_are_pairs(client: TestClient, auth_headers: dict) -> None:
    _record(client, auth_headers, "act_stats_a")
    _record(client, auth_headers, "act_stats_b", success=False)
    stats = _data(client, auth_headers, STATS)
    assert stats["total"] == stats["success"] + stats["failure"], stats
    assert stats["total"] >= 2, stats
    for key in ("top_actions", "top_actors"):
        assert all(isinstance(x, list) and len(x) == 2 for x in stats[key]), (key, stats[key])
    listed = _data(client, auth_headers, RECENT, limit=500)
    assert listed["total"] == stats["total"], (listed["total"], stats["total"])


async def test_dashboard_audit_log_is_not_the_tamper_evident_chain(
    client: TestClient, auth_headers: dict
) -> None:
    """端点叫"审计日志"，但它一行都不进 `audit_events` 哈希链，而且只活在内存里。

    这条不是挑刺：产品里有两个"审计日志"，一个能验链（`/api/v1/audit-events`），
    一个重启即丢（这里）。把事件记到哪一个，用户看不出来。
    """
    before = await _chain_rows()
    _record(client, auth_headers, "act_not_in_chain")
    recent = _data(client, auth_headers, RECENT, action="act_not_in_chain")
    assert recent["total"] == 1, recent
    after = await _chain_rows()
    assert after == before, f"看板审计日志写进了链：{before} -> {after}（那这条断言要改口径）"


@pytest.mark.parametrize("path", [SUMMARY, TRENDS, RECENT, STATS])
def test_dashboard_faces_require_login(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 401, path
