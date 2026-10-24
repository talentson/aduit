"""`from-project` 的 severity 投影（D3 / 2026-10-24）。

终审 FIX2-7 已经把"**有 severity 就必须用 severity**"接在
`report_generation_service.py:860-867` 上了 —— 但 `POST /api/v1/reports/from-project/{pid}`
这条路上，调用方 `app/api/report_v2.py` 把证据投影成
`{id, issue, amount, regulation_basis, status, created_at}`，**根本没有 severity 这个键**。
于是服务侧那个正确的判断永远拿到空值，退回 `_severity_from_status`，而它自己的 docstring
就写着"按 status 推断出来的级别是猜的，永远不可能推出 high"
（`report_generation_service.py:987`）⇒ `high_severity_count` 在这条主路径上**结构恒为 0**。

后果是文书自己打自己：正文逐条印着证据的真实级别，同一页的 `high_severity_count` 是 0。
本文件钉的就是"两条录入路径必须给同一个数"。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.container import get_container
from app.infrastructure.models import Evidence, Project

PROJECT_ID = "d3d3d3d3-0000-0000-0000-000000000001"
REPORTS = "/api/v1/reports"


@pytest.fixture(autouse=True)
async def _seeded_project(isolated_settings):  # noqa: B008 - pytest 依赖注入写法
    async with get_container().database().transaction() as session:
        session.add(Project(
            id=PROJECT_ID, name="D3 投影验证项目", audit_object="验证单位",
            audit_period="2026-01-01~2026-12-31", status="in_progress",
            created_by="d3-projection-test",
        ))
        # 三条证据：一条带尾空格的 HIGH（必须被归一化成 high）、
        # 一条 severity 为空只能靠 status 兜（应当 low）、一条明确"一般"。
        session.add_all([
            Evidence(id="d3ev-0001", project_id=PROJECT_ID, issue="同一账户出保证金",
                     amount=5000.0, severity="HIGH ", status="confirmed"),
            Evidence(id="d3ev-0002", project_id=PROJECT_ID, issue="台账登记不及时",
                     amount=1000.0, severity=None, status="confirmed"),
            Evidence(id="d3ev-0003", project_id=PROJECT_ID, issue="资料归档不完整",
                     amount=200.0, severity="一般", status="draft"),
        ])
    yield
    async with get_container().database().transaction() as session:
        for ev in (await session.scalars(select(Evidence).where(Evidence.project_id == PROJECT_ID))).all():
            await session.delete(ev)
        p = (await session.scalars(select(Project).where(Project.id == PROJECT_ID))).one_or_none()
        if p is not None:
            await session.delete(p)


async def _evidence_severity_column() -> list[str | None]:
    async with get_container().database().session() as session:
        rows = (await session.scalars(
            select(Evidence.severity).where(Evidence.project_id == PROJECT_ID)
        )).all()
    return sorted(str(x) for x in rows)


async def test_from_project_counts_the_high_evidence_it_was_given(
    client: TestClient, auth_headers
) -> None:
    """主路径必须把那条 `HIGH ` 证据数成 1 个高危。"""
    stored = await _evidence_severity_column()
    assert any(s.strip() == "HIGH" for s in stored), f"种子没落上：{stored}"

    r = client.post(f"{REPORTS}/from-project/{PROJECT_ID}", headers=auth_headers)
    assert r.status_code == 200, r.text[:300]
    data = r.json()["data"]
    assert data["issues_count"] == 3, data
    assert data["high_severity_count"] == 1, (
        f"有 severity 却数成 {data['high_severity_count']} —— 说明调用方的投影又把 severity 丢了"
    )
    # 那条没标注的只能靠 status 兜，方向是保守的低估，不许顺手也被算成高危
    assert data["medium_severity_count"] == 0, data
    assert data["risk_level"] == "high", data["risk_level"]


async def test_from_project_and_manual_entry_agree_on_the_same_issue(
    client: TestClient, auth_headers
) -> None:
    """两条录入路径对同一条结论必须给同一个数 —— 这才是"文档与门禁各说各话"的真正判据。

    手工口（`POST /reports/`，issues 里带 severity）一直是对的；`from-project` 是坏的那一支。
    所以判别性来自这两个数**相等**，而不是任意一个等于 1（等于 1 也可能两边都算错成 1）。
    """
    manual = client.post(f"{REPORTS}/", headers=auth_headers, json={
        "project_id": PROJECT_ID, "project_name": "D3 手工对照",
        "issues": [{"issue": "同一账户出保证金", "severity": "HIGH ", "amount": 5000.0}],
    })
    assert manual.status_code == 200, manual.text[:300]
    m = manual.json()["data"]

    auto = client.post(f"{REPORTS}/from-project/{PROJECT_ID}", headers=auth_headers)
    assert auto.status_code == 200, auto.text[:300]
    a = auto.json()["data"]

    assert m["high_severity_count"] == 1, m
    assert a["high_severity_count"] == m["high_severity_count"], (
        f"两条路径给出不同的高危数：手工 {m['high_severity_count']} vs from-project "
        f"{a['high_severity_count']}（后者 issues_count={a['issues_count']}）"
    )


async def test_document_body_and_the_count_cannot_disagree(
    client: TestClient, auth_headers
) -> None:
    """正文与同一页的计数不许各说各话：正文里出现的 HIGH 行数必须等于 high_severity_count。"""
    r = client.post(f"{REPORTS}/from-project/{PROJECT_ID}", headers=auth_headers)
    rid = r.json()["data"]["id"]
    got = client.get(f"{REPORTS}/{rid}", headers=auth_headers)
    content = got.json()["data"]["content"]
    n_high_in_body = content.count("[HIGH]")
    assert n_high_in_body == r.json()["data"]["high_severity_count"], (
        f"正文印了 {n_high_in_body} 个 [HIGH]，计数却是 "
        f"{r.json()['data']['high_severity_count']}"
    )
    assert "[HIGH]" in content, content[:400]
