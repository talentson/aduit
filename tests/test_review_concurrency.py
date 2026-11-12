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

测试刻意调用**路由用的同一个** `approve_cas()`（在 `app/services/finding_service.py`）：
如果测试另抄一份谓词，
它就变成"我证我自己"，改坏路由也不会红。
"""
from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.container import get_container
from app.infrastructure.audit_models import AuditEvent, AuditFinding
from app.infrastructure.models import Project
from app.services.finding_service import approve_cas

PROJECT_ID = "d2c2c2c2-0000-0000-0000-000000000001"
FINDING_ID = "d2f1f1f1-0000-0000-0000-000000000001"
CREATOR_ID = "d2cr33d2-0000-0000-0000-000000000001"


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
    # 迟到的那一位在**开过期会话之前**就铸好：`_new_reviewer` 要写一行 users，
    # 而 `stale` 手里已经有一个读事务 —— 顺序反了就是自己给自己造一次写锁撞车。
    late_id, _late = await _new_reviewer(client)

    async with get_container().database().session() as stale:
        loaded = (await stale.scalars(
            select(AuditFinding).where(AuditFinding.id == FINDING_ID)
        )).one()
        assert loaded.reviewed is False, "前置：开始时没人批过"

        r = client.post(f"/api/v1/findings/{FINDING_ID}/review", headers=auth_headers,
                        json={"reviewed": True, "comment": "D2 第一位复核人"})
        assert r.status_code == 200, r.text[:300]
        winner = str(r.json()["data"]["reviewed_by"])

        changed = await approve_cas(stale, FINDING_ID, late_id)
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


async def test_blank_attribution_row_can_still_be_completed(
    client: TestClient, auth_headers
) -> None:
    """`reviewed_by=''`（空串，不是 NULL）的老形状也必须能被补齐 —— 否则就是死锁。

    D2 复审 `d2rev_q5_paths.txt` 4a 量到：谓词当时只认 `IS NULL`，于是
    `reviewed=True / reviewed_by=''` 的行 `rowcount=0`，**任何人都补不了归因**。
    第二轮把门禁的凭据改成"两位"（空串同样不算已复核）之后，这个形状从"悄悄放行"
    变成"永久拦住且无人能修" —— 那是用修复制造的死锁，比原来的洞更糟。
    所以补齐分支必须同时覆盖 NULL 与空串。
    """
    async with get_container().database().transaction() as session:
        row = (await session.scalars(
            select(AuditFinding).where(AuditFinding.id == FINDING_ID)
        )).one()
        row.reviewed = True
        row.reviewed_by = ""
        row.reviewed_at = None

    r = client.post(f"/api/v1/findings/{FINDING_ID}/review", headers=auth_headers,
                    json={"reviewed": True, "comment": "补齐归因（空串形状）"})
    assert r.status_code == 200, (
        f"空串归因补不了：{r.status_code} {r.text[:300]} —— 这一行将永久拦住文书且没人能修"
    )
    got = await _finding()
    assert got.reviewed_by == r.json()["data"]["reviewed_by"]
    assert got.reviewed_by != "", "补齐后仍然是空归属，门禁会继续拦一条没有主语的批准"


async def _headers_for(client: TestClient, uid: str, role: str, *, named: str) -> dict[str, str]:
    """给一个**指定 ID** 的主体铸头（ID 必须是库里的真实用户，`get_current_user` 查库）。

    不走 `/auth/register`（那条 5/minute 限流，套件里多跑几次就随机 429）。要能指名
    ID 是因为 403 那一支比的是"当前登录用户 == 结论产出者"，用的就是那个 ID。
    姿势沿用 `tests/test_report_approval_gate.py::_headers_for_role`。
    """
    from app.api.deps import get_settings
    from app.core.security import create_access_token, hash_password
    from app.infrastructure.models import User

    settings = get_settings()
    async with get_container().database().transaction() as session:
        exists = (await session.execute(select(User.id).where(User.id == uid))).scalar_one_or_none()
        if exists is None:
            session.add(User(
                id=uid, username=f"d2_{named}_{uid[:8]}", email=f"{uid[:8]}@example.test",
                hashed_password=hash_password("Regresst!Passw0rd"), role=role,
                is_active=True,
            ))
    return {"Authorization": f"Bearer {create_access_token({'sub': uid, 'role': role}, settings.secret_key)}"}


async def _reviewer_headers(client: TestClient) -> dict[str, str]:
    """铸**第二个**能批的身份（reviewer，全新 ID），它不是这条结论的产出者。"""
    return (await _new_reviewer(client))[1]


async def _new_reviewer(client: TestClient) -> tuple[str, dict[str, str]]:
    """返回 (新身份的真实 user id, 可直接用的头)。

    要 ID 是因为有的用例得**以那个身份写一次**（走端点或被测的 `approve_cas`），
    归属里出现的必须是查得到的账户 —— 编一个没人能登录的字符串，测到的就是假的。
    """
    from uuid import uuid4

    uid = str(uuid4())
    assert uid != await _creator_id(), "迟到者与产出者撞了，测到的会是 403 不是 409"
    return uid, await _headers_for(client, uid, "reviewer", named="late")


async def _creator_id() -> str:
    async with get_container().database().session() as session:
        return str((await session.execute(
            select(AuditFinding.created_by).where(AuditFinding.id == FINDING_ID)
        )).scalar_one())


async def test_second_reviewer_gets_a_loud_conflict(client: TestClient, auth_headers) -> None:
    """第二个人**走端点**来批，必须响亮地撞 409 —— 而且是 CAS 那一支在拦，不是先读后判。

    D2 复审量到：路由里原先还留着一段"先读后判"的 409（`if row.reviewed and
    row.reviewed_by != actor`）。非竞态的第二复核人总是被它先拦下，于是 `tests/` 里
    `lost_update_prevented` 这个字符串 **0 命中** —— 被钉住的那一支恰好是真实并发里
    的主角（握锁 8s → 409，用时 8.03s）。现在 CAS 是唯一判决点，这一支必须带 `reason`。
    """
    r1 = client.post(f"/api/v1/findings/{FINDING_ID}/review", headers=auth_headers,
                     json={"reviewed": True, "comment": "A 批"})
    assert r1.status_code == 200, r1.text[:300]
    owner = str(r1.json()["data"]["reviewed_by"])
    events_after_win = len(await _review_events())

    late = await _reviewer_headers(client)
    r2 = client.post(f"/api/v1/findings/{FINDING_ID}/review", headers=late,
                     json={"reviewed": True, "comment": "B 也来批"})
    assert r2.status_code == 409, f"第二个人没有被拦住：{r2.status_code} {r2.text[:300]}"
    body = r2.json()
    assert body["code"] == "conflict", body
    # 这一支的身份标识：`reason` 说明拦它的是 CAS，不是一段更早的读
    assert body["data"]["reason"] == "lost_update_prevented", body["data"]
    assert body["data"]["reviewed_by"] == owner, "409 必须说清是谁批的，否则被拦的人无从下手"

    row = await _finding()
    assert row.reviewed_by == owner, "迟到者的请求改动了归属"
    assert len(await _review_events()) == events_after_win, "被拒的一趟在链上留下了留痕"


async def test_rejected_review_paths_write_no_chain_event(
    client: TestClient, auth_headers
) -> None:
    """三条被拒的路（422 撤销 / 403 自批 / 409 他人已批）都不许在链上留痕。

    钉的是"留痕 = 真的发生了这件事"：被拒的动作如果在链上留下了记录，链就变成
    一份说发生过没发生的事的账本 —— 这比少一条记录更糟。
    """
    baseline = len(await _review_events())

    # 422：把批准擦掉这件事今天没有路（`reviewed=False` 被端点拒绝）
    r = client.post(f"/api/v1/findings/{FINDING_ID}/review", headers=auth_headers,
                    json={"reviewed": False})
    assert r.status_code == 422, r.text[:300]

    # 403：产出者自己来批（用结论行上那个真实的 `created_by` 登录）
    creator = await _creator_id()
    own = await _headers_for(client, creator, "reviewer", named="creator")
    r = client.post(f"/api/v1/findings/{FINDING_ID}/review", headers=own,
                    json={"reviewed": True})
    assert r.status_code == 403, f"产出者批动了自己的结论：{r.status_code} {r.text[:300]}"

    # 两次接受：首次 + 同一人重复（幂等），各留一条
    late = await _reviewer_headers(client)
    for _ in range(2):
        r = client.post(f"/api/v1/findings/{FINDING_ID}/review", headers=late,
                        json={"reviewed": True})
        assert r.status_code == 200, r.text[:300]

    # 换一个身份：已被别人批过 → 409
    r = client.post(f"/api/v1/findings/{FINDING_ID}/review", headers=auth_headers,
                    json={"reviewed": True})
    assert r.status_code == 409, r.text[:300]

    events = await _review_events()
    assert len(events) == baseline + 2, (
        f"链上留痕数（{len(events)}-基线 {baseline}）与接受的批准数 2 不一致"
    )
    assert (await _finding()).reviewed_by != creator, "产出者的 403 居然改动了归属"
