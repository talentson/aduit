"""复核的并发不变量（D2 / 2026-10-24）。

D2 实验室抓到的形状（`.superpowers/evidence/d2_race_red_before.txt`，8/8 轮稳定）：
两个都有 (DATA, APPROVE) 的人同时提交复核，**两边都拿到 200**，
落库的 `reviewed_by` 由竞态顺序决定，而哈希链上留下**两条**批准留痕 ——
状态只有一位归属，留痕却说"批了两次"。原因不是逻辑写错，是那条判断
"先读后写"：`if row.reviewed and row.reviewed_by != actor: 409` 之后才赋值。

这里钉的是修好之后的三件事：
  1. 迟到的那一趟**改不动**别人的批准（`rowcount == 0`），而且不是靠运气排布时间；
  2. 一次被接受 = 链上一条留痕（状态与留痕不许各说各话）；
  3. 老形状"批过但没有归因"仍然允许被补齐（不能被新谓词一起锁死）。

测试刻意调用**路由用的同一个** `_approve_cas()`：如果测试另抄一份谓词，
它就变成"我证我自己"，改坏路由也不会红。
"""
from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.api.findings import _approve_cas
from app.core.container import get_container
from app.infrastructure.audit_models import AuditEvent, AuditFinding
from app.infrastructure.models import Project

PROJECT_ID = "d2c2c2c2-0000-0000-0000-000000000001"
FINDING_ID = "d2f1f1f1-0000-0000-0000-000000000001"
CREATOR_ID = "d2cr33d2-0000-0000-0000-000000000001"
LATE_ACTOR_ID = "d2lt3lat-0000-0000-0000-000000000001"


@pytest.fixture(autouse=True)
async def _seeded_finding(isolated_settings):  # noqa: B008 - pytest 依赖注入写法
    async with get_container().database().transaction() as session:
        await session.execute(delete(AuditFinding))
        await session.execute(delete(AuditEvent))
        session.add(Project(
            id=PROJECT_ID, name="D2 并发复核项目", status="in_progress",
            created_by=CREATOR_ID,
        ))
        session.add(AuditFinding(
            id=FINDING_ID, project_id=PROJECT_ID, module="d2", kind="detection",
            title="同一账户出保证金", severity="high", detail_json="{}", source="d2-test",
            llm_provider="mock", reviewed=False, reviewed_by=None, reviewed_at=None,
            created_by=CREATOR_ID, created_at=datetime.now(UTC),
        ))
    yield


async def _finding() -> AuditFinding:
    async with get_container().database().session() as session:
        return (await session.scalars(
            select(AuditFinding).where(AuditFinding.id == FINDING_ID)
        )).one()


async def _review_events() -> list[AuditEvent]:
    async with get_container().database().session() as session:
        return list((await session.scalars(
            select(AuditEvent).where(AuditEvent.action == "finding_reviewed")
        )).all())


async def test_late_approver_cannot_overwrite_the_winner(
    client: TestClient, auth_headers
) -> None:
    """先读后写的那一支必须变成"迟到的人改不动"。

    做法：另开一个会话、按旧代码的顺序先把行读出来（模拟"我已经看过它，还没批"），
    然后让 admin 通过**真实端点**完成批准并提交，最后让那个过期会话执行路由用的同一条 CAS。
    旧实现在这一步是一次无条件赋值 —— 它会成功并把归属改成迟到的那个人。
    """
    async with get_container().database().session() as stale:
        loaded = (await stale.scalars(
            select(AuditFinding).where(AuditFinding.id == FINDING_ID)
        )).one()
        assert loaded.reviewed is False, "前置：开始时没人批过"

        r = client.post(f"/api/v1/findings/{FINDING_ID}/review", headers=auth_headers,
                        json={"reviewed": True, "comment": "D2 第一位复核人"})
        assert r.status_code == 200, r.text[:300]
        winner = str(r.json()["data"]["reviewed_by"])

        changed = await _approve_cas(stale, FINDING_ID, LATE_ACTOR_ID)
        await stale.commit()

    assert changed == 0, "迟到的复核拿到了写入权 —— 谓词没拦住，回到先读后写的老形状"
    row = await _finding()
    assert row.reviewed_by == winner, f"归属被迟到者改写：{row.reviewed_by} != {winner}"
    assert row.reviewed is True


async def test_one_accepted_review_writes_exactly_one_chain_event(
    client: TestClient, auth_headers
) -> None:
    """状态与留痕必须一致：一次被接受的批准 = 链上正好一条 `finding_reviewed`。

    D2 抓到的正是它的反面（一位归属、两条留痕）。这条单独钉住"每个 200 一条事件、
    被拒的那次不产生事件"。
    """
    r1 = client.post(f"/api/v1/findings/{FINDING_ID}/review", headers=auth_headers,
                     json={"reviewed": True, "comment": "第一次"})
    assert r1.status_code == 200, r1.text[:300]
    assert len(await _review_events()) == 1

    # 换一个身份从 API 进不来（没有第二个 token），所以这里验的是"重复提交同一人"的幂等支：
    # 它按设计允许，但每次接受都留一条事件 —— 这是留痕，不是覆盖，两回事都要能说清。
    r2 = client.post(f"/api/v1/findings/{FINDING_ID}/review", headers=auth_headers,
                     json={"reviewed": True, "comment": "同一人重复提交"})
    assert r2.status_code == 200, r2.text[:300]
    events = await _review_events()
    assert len(events) == 2, (
        f"同一人重复提交的留痕数={len(events)} —— 按设计每次被接受都留一条，"
        "这是留痕不是覆盖；如果哪天它变成 1，说明有人把幂等实现成了静默吞掉"
    )
    row = await _finding()
    assert row.reviewed_by == str(r1.json()["data"]["reviewed_by"]), "同一人重复提交不该换归属"


async def test_legacy_row_without_attribution_can_still_be_completed(
    client: TestClient, auth_headers
) -> None:
    """老形状（`reviewed=True` 但 `reviewed_by IS NULL`）必须还能补齐归因。

    新谓词如果只放行"未批过"，这些行就永久出不了文书 —— 那是一种用修复制造的死锁。
    """
    async with get_container().database().transaction() as session:
        row = (await session.scalars(
            select(AuditFinding).where(AuditFinding.id == FINDING_ID)
        )).one()
        row.reviewed = True
        row.reviewed_by = None
        row.reviewed_at = None

    r = client.post(f"/api/v1/findings/{FINDING_ID}/review", headers=auth_headers,
                    json={"reviewed": True, "comment": "补齐归因"})
    assert r.status_code == 200, r.text[:300]
    assert (await _finding()).reviewed_by == r.json()["data"]["reviewed_by"]


async def test_second_reviewer_gets_a_loud_conflict(client: TestClient, auth_headers) -> None:
    """串行世界里另一位的批准必须响亮地撞 409（CAS 之后这条更容易满足，不是更难）。"""
    r1 = client.post(f"/api/v1/findings/{FINDING_ID}/review", headers=auth_headers,
                     json={"reviewed": True, "comment": "A 批"})
    assert r1.status_code == 200, r1.text[:300]
    owner = str(r1.json()["data"]["reviewed_by"])

    async with get_container().database().session() as other:
        changed = await _approve_cas(other, FINDING_ID, LATE_ACTOR_ID)
        await other.commit()
    assert changed == 0, f"另一个身份覆盖成功了（归属应为 {owner}）"
    assert (await _finding()).reviewed_by == owner
