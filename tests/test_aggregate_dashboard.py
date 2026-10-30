"""特征化测试：`GET /api/v1/aggregate/dashboard`（重构批 2 第二刀的前置裁判）。

为什么要先写它：批 2 要下沉的就是这个端点里两条 `session.execute(select(...))`
（`app/api/aggregate.py:101` 与 `:130`）。既有覆盖只有
`tests/test_security_authorization.py::test_optional_auth_endpoint_still_allows_anonymous` 一条，
它断言"200 + code + data 里有 metrics"——**看不见 recent_projects / recent_knowledge 的任何形状**。
而这两个端点不声明 `response_model` ⇒ 批 1 的契约快照也看不见体。
两头都没有裁判时改代码，就是"改完靠全绿自我安慰"。

最后一行注释里钉的是今天**真实存在**的坏行为（读失败伪装成"没有数据"）：
它现在通过，将来谁把它修好，这条会红着提醒他改断言 —— 而不是让缺陷继续以绿的颜色出现。
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.container import get_container
from app.infrastructure.models import KnowledgeItem, Project

ENDPOINT = "/api/v1/aggregate/dashboard"
# 比 bootstrap 灌进来的任何行都新 ⇒ limit(5) 的窗口里必然是我种的这些。
# （初版用 2026-03 的时间戳，四条全红：本仓夹具不是空库，bootstrap 会灌 3524 条知识，
#   `app/core/knowledge_init.py:162` 那条 warning 就是它自己报的。）
BASE_TIME = datetime(2030, 1, 1, 12, 0, 0)


async def _seed(projects: int, knowledge: int) -> None:
    # 用 transaction()（退出时提交），不是 session()：本仓造数的先例是
    # `tests/test_privileged_actions_chain.py:82` 那一形，`db.session()` 退出时不落盘，
    # 端点读不到我种的行 —— 第一版三条"前提"红就红在这里。
    async with get_container().database().transaction() as session:
        for i in range(projects):
            session.add(
                Project(
                    name=f"项目 {i}",
                    created_by="seeder",
                    created_at=BASE_TIME + timedelta(days=i),
                )
            )
        for i in range(knowledge):
            session.add(
                KnowledgeItem(
                    title=f"知识 {i}",
                    content=f"正文 {i}",
                    category="seeder",
                    created_at=BASE_TIME + timedelta(days=i),
                )
            )


def _data(client: TestClient) -> dict[str, Any]:
    resp = client.get(ENDPOINT)
    assert resp.status_code == 200, resp.text[:300]
    body = resp.json()
    assert {"code", "message", "data"} <= set(body), body
    return body["data"]


async def test_recent_projects_are_top5_newest_first_with_exact_keys(client: TestClient) -> None:
    await _seed(7, 0)
    data = _data(client)
    got = data["recent_projects"]
    assert len(got) == 5, f"limit 是 5，实际给了 {len(got)} 条"
    assert [p["name"] for p in got] == [f"项目 {i}" for i in (6, 5, 4, 3, 2)], got
    assert set(got[0]) == {"id", "name", "status", "description", "created_at"}, sorted(got[0])


async def test_recent_knowledge_are_top5_newest_first_with_exact_keys(client: TestClient) -> None:
    await _seed(0, 6)
    got = _data(client)["recent_knowledge"]
    assert len(got) == 5, f"limit 是 5，实际给了 {len(got)} 条"
    assert [k["title"] for k in got] == [f"知识 {i}" for i in (5, 4, 3, 2, 1)], got
    assert set(got[0]) == {"id", "title", "category", "created_at"}, sorted(got[0])


async def test_response_shape_contract_of_the_two_lists(client: TestClient) -> None:
    """不断言"库里有多少行"（夹具会灌 3524 条知识，"空库"在这个 harness 里没有前提），
    只钉体的**形状**：两个列表都在、不超过 5 条、`created_at` 是 ISO 字符串或 None、
    metrics 的四个 `*_total` 键齐。下沉查询时最容易悄悄改掉的就是字段名与时间序列化形状。
    """
    data = _data(client)
    for key, expected in (
        ("recent_projects", {"id", "name", "status", "description", "created_at"}),
        ("recent_knowledge", {"id", "title", "category", "created_at"}),
    ):
        rows = data[key]
        assert isinstance(rows, list) and len(rows) <= 5, f"{key} 形状变了：{type(rows)} len={len(rows)}"
        if rows:
            assert set(rows[0]) == expected, f"{key} 的键集合变了：{sorted(rows[0])}"
            created = rows[0]["created_at"]
            assert created is None or isinstance(created, str), f"{key}.created_at 不是 ISO 字符串：{created!r}"
            if created is not None:
                datetime.fromisoformat(created)
    assert {k for k in data["metrics"] if k.endswith("_total")} == {
        "projects_total",
        "knowledge_total",
        "evidences_total",
        "reports_total",
    }, sorted(data["metrics"])


async def test_read_failure_currently_shows_up_as_no_data(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """**今天真实存在的坏行为**（钉住它，别让它以绿的身份继续存在）。

    `fetch_recent_projects` 是 `except Exception: logger.warning(...); return []`。
    于是"读不动 projects 表"与"库里确实没有项目"在响应上**完全一样**：HTTP 200、
    `recent_projects: []`、`metrics.projects_total: 0`。一个只看板子的审计负责人
    拿到的就是"什么都没发生"，而这正是本仓反复在治的那类静默丢
    （口径见 `app/services/chain_audit.py::record_standalone_event` 的 trail=degraded：
    写不上必须自己说出来）。

    这里把模型换成一个会让查询构造当场抛错的对象来证明这条路真的通到"伪装成空"。
    将来把降级做成可分辨（比如 `data["errors"] = ["recent_projects"]` 或 degraded 标记）时，
    **这条用例会红** —— 那时要改的是断言，并且必须在提交信息里说清为什么改。
    """
    await _seed(3, 0)
    assert len(_data(client)["recent_projects"]) >= 3, "前提：种子数据可读"

    class _Broken:
        created_at = None  # 让 select(...).order_by(desc(_Broken.created_at)) 构造期就炸
        __tablename__ = "projects"

    monkeypatch.setattr("app.infrastructure.models.Project", _Broken)
    data = _data(client)
    assert data["recent_projects"] == [], "读失败今天被伪装成空列表 —— 这条断言就是钉住这个坏形状"
