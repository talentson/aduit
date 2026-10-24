"""正式文书的一生、被拒绝的批准、会话结束 —— 都必须在防篡改链上（D5 V2 / 2026-10-25）。

D5 让一个陌生 agent 跑了一次真审计会话，逐动作数链上多了哪几行（原始表在
`.superpowers/d5/verify/scratch/v2b-20261025-010157/out_v2b.txt`）：

    SUMMARY privileged ops=22 ops_that_left_chain_row=3 chain_rows_this_run=3

留下留痕的只有三行：login、finding_reviewed、create（API Key 那条走的还是缓冲门）。
⇒ **21 个真执行成功的特权动作里 18 个零留痕**，其中包括整条报告生命周期
（生成 / 定稿 / 归档 / 下载 / 删除）、证据改写与删除、级联删项目、系统设置的改写与删除、
登出，也包括**被拒绝的批准尝试**。

这条链存在的唯一理由是「审计轨迹落库之后不能被悄悄改」，而它今天保护的是次要物件：
产品对外承担责任的那份文书，什么时候被谁生成、定稿、取走、删掉，链上一个字都没有。
一个能改库的人可以今天生成一份报告、明天把它删掉，库里与链上都找不到它存在过的证据 ——
这跟 D1 抓到的「删掉链尾行不留痕」是同一族问题，只是发生在更值钱的物件上。

所以这里钉的是：**文书的每一次生命周期动作都必须与它自己的写在同一事务里进链**
（与 `finding_reviewed` 同一口径：业务写与留痕要么都在、要么都不在）；被 403 拒绝的
自批尝试也要留痕（走 D1-B 那条独立短事务，因为它所在的请求事务会被回滚）；
登出也要留痕（它是「这段时间是谁在用这个账户」的右端点）。

最后一条不是装饰：新写入必须仍然维持 `audit_seq_counter.value == 链尾 seq`，
因为 D1 那条 `tail_below_counter` 判据就是靠这个等式吃饭的 —— 加留痕加到把水位写坏，
等于把上一轮的修复一起废掉。

测试姿势：`isolated_settings`（临时 sqlite + reset_container），绝不碰 `data/audit.db`。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

import app.infrastructure.audit_models  # noqa: F401 - 建表需要它（删掉这行本文件全红）
from app.core.container import get_container
from app.infrastructure.audit_models import AuditEvent, AuditFinding, AuditSeqCounter
from app.infrastructure.models import Project, Report
from app.services.chain_audit import COUNTER_NAME_AUDIT_EVENTS
from app.services.finding_service import record_raw_finding

USER = "00000000-0000-0000-0000-000000000001"
RULE_META = {"source": "rule_engine", "llm_provider": "none"}
REPORTS = "/api/v1/reports"


async def _chain_actions() -> list[str]:
    async with get_container().database().session() as session:
        return [str(a) for a in (await session.scalars(select(AuditEvent.action))).all()]


async def _report_events() -> list[tuple[str, str, str]]:
    """链上 `(action, resource, 报告 id)` —— resource 必须是 `report:<那一行>`。"""
    async with get_container().database().session() as session:
        rows = (await session.execute(
            select(AuditEvent.action, AuditEvent.resource, AuditEvent.payload_json)
        )).all()
    out = []
    for action, resource, payload in rows:
        if not str(resource or "").startswith("report:"):
            continue
        rid = ""
        if payload:
            import json

            try:
                rid = str(json.loads(payload).get("report_id", ""))
            except (ValueError, TypeError):
                rid = ""
        out.append((str(action), str(resource), rid))
    return out


async def _seed_draft_report(pid: str, rid: str) -> None:
    """种一份草稿，挂在**一条结论都没有**的项目上。

    门禁的已知局限 (i) 说"零结论的项目直接放行"（`app/services/report_gate.py`），
    所以这里不需要先造复核过的结论就能走到定稿/归档/下载/删除 —— 也顺便证明这条测试
    没有偷偷依赖门禁被绕过。`reports.project_id` 是 NOT NULL（`models.py:175`），
    所以"没有项目归属的报告"这个形状今天在产品里根本写不出来。
    """
    async with get_container().database().transaction() as session:
        session.add(Project(id=pid, name="D5 文书链项目", created_by=USER))
        session.add(Report(
            id=rid, project_id=pid, title="D5 正式文书", format="markdown",
            content="# D5 正文", status="draft", version=1,
        ))


async def _report_payloads(action: str) -> list[dict]:
    """链上某个 action 的全部 `payload_json`（解码后）。"""
    import json

    async with get_container().database().session() as session:
        raw = (await session.execute(
            select(AuditEvent.payload_json).where(AuditEvent.action == action)
        )).scalars().all()
    out = []
    for item in raw:
        try:
            out.append(json.loads(item) if item else {})
        except (ValueError, TypeError):
            out.append({})
    return out


async def _water_level() -> tuple[int | None, int | None]:
    async with get_container().database().session() as session:
        counter = (await session.scalars(
            select(AuditSeqCounter).where(AuditSeqCounter.name == COUNTER_NAME_AUDIT_EVENTS)
        )).one_or_none()
        tail = (await session.scalars(
            select(AuditEvent.seq).order_by(AuditEvent.seq.desc()).limit(1)
        )).first()
        return (counter.value if counter is not None else None, tail)


async def test_report_lifecycle_writes_one_chain_event_per_action(
    client: TestClient, auth_headers
) -> None:
    """定稿 / 下载 / 归档 / 删除 四个动作必须在链上各留一行，且能指认是哪一份文书。"""
    pid, rid = "d5a10000-0000-4000-8000-000000000001", "d5a10000-0000-4000-8000-000000000002"
    await _seed_draft_report(pid, rid)

    assert client.post(f"{REPORTS}/{rid}/finalize", headers=auth_headers).status_code == 200
    assert client.get(f"{REPORTS}/{rid}/download", headers=auth_headers).status_code == 200
    assert client.post(f"{REPORTS}/{rid}/archive", headers=auth_headers).status_code == 200
    assert client.delete(f"{REPORTS}/{rid}", headers=auth_headers).status_code == 200

    events = await _report_events()
    actions = {a for a, _, _ in events}
    for expected in ("report_finalized", "report_downloaded", "report_archived", "report_deleted"):
        assert expected in actions, f"{expected} 没有进链；链上报告相关的动作是 {sorted(actions)}"
    assert {r for _, r, _ in events} == {f"report:{rid}"}, events
    assert {x for _, _, x in events} == {rid}, f"留痕里没带上是哪一份文书：{events}"


async def test_delete_leaves_evidence_after_the_row_is_gone(
    client: TestClient, auth_headers
) -> None:
    """删除是**硬删**：报告行没了之后，链上那一行是它存在过的唯一剩余证据。

    这条单独写，是因为它测的不是"有没有留痕"，而是"痕迹不许跟着业务行一起消失" ——
    N43 那条无痕删除里，文书这一支从此不再无痕。
    """
    pid, rid = "d5b20000-0000-4000-8000-000000000001", "d5b20000-0000-4000-8000-000000000002"
    await _seed_draft_report(pid, rid)
    assert client.delete(f"{REPORTS}/{rid}", headers=auth_headers).status_code == 200

    async with get_container().database().session() as session:
        gone = (await session.scalars(select(Report).where(Report.id == rid))).first()
    assert gone is None, "报告没被删掉，这条用例的后半段就没意义了"

    events = await _report_events()
    assert any(a == "report_deleted" for a, _, _ in events), f"删除没有留痕：{events}"
    assert f"report:{rid}" in {r for _, r, _ in events}, events

    # 留痕必须能指认**那是哪一份文书**：只有 uuid 的那一行等于没留 —— 一年后没人知道
    # 它属于哪个项目、标题是什么。（这是我写第一版时自己漏掉的：payload 只有 id。）
    identified = await _report_payloads("report_deleted")
    assert identified, "report_deleted 没有 payload"
    row = identified[0]
    assert row.get("title") == "D5 正式文书", row
    assert row.get("project_id") == pid, row
    assert row.get("status_before_delete") in ("draft", "final", "archived"), row


async def test_gate_refusal_leaves_a_chain_row(client: TestClient, auth_headers) -> None:
    """门禁 409 必须在链上留下 `report_generation_blocked`（D5 复审 N-R1-2）。

    复审判的形状是**拒绝面的不对称**：`login_failed` 与自批 403 都已经进链，唯独
    "有人试图把未复核的高危结论印成对外文书"这条最该取证的路径全无痕（C2–C6 实测 0 行）。
    而 D1-B 立"拒绝也要有痕"的理由就是"有人试过推门"这件事本身 —— 声称了只兑现一半，
    等于把最重的那一次推门漏掉。

    断言落在 **action 字符串**上（复审点名的口径）：把这条改成"数链上总行数"或"看日志里有
    没有 blocked 字样"，都是可以被放宽的写法。

    留痕走 `record_standalone_event`（自己的短事务）而不是请求事务：这个请求以 409 收尾，
    同事务写的痕会跟着一起回滚 —— 那正是 D1-B 的起因，也是这条用例真正在证的东西。
    """
    pid = "d5c30000-0000-4000-8000-000000000001"
    async with get_container().database().transaction() as session:
        session.add(Project(id=pid, name="D5 门禁推门项目", created_by=USER))
        await record_raw_finding(
            session,
            project_id=pid,
            module="d5",
            kind="issue",
            title="未批先建",
            detail={"status": "completed"},
            severity="high",
            source_meta=RULE_META,
            user_id=USER,
        )

    blocked = client.post(f"{REPORTS}/from-project/{pid}", headers=auth_headers)
    assert blocked.status_code == 409, blocked.text[:300]

    actions = await _chain_actions()
    assert actions.count("report_generation_blocked") == 1, (
        f"门禁拦下了却没在链上留下一次尝试：{sorted(set(actions))}"
    )
    payloads = await _payloads_for("report_generation_blocked")
    assert payloads, "report_generation_blocked 没有 payload"
    row = payloads[0]
    assert row.get("project_id") == pid, row
    assert row.get("trail_required") is True, row
    assert "未经复核" in str(row.get("gate_message")), row
    # 被拦的人要能看清门禁数的是什么：留痕不许只写一句"被拦了"
    assert (row.get("gate_details") or {}).get("high_total") == 1, row

    # 留痕不许改写对外契约（`tests/test_report_approval_gate.py:387` 与 `:413` 逐键比着同一个 409 的 body）
    body = blocked.json()
    assert "1 条高危结论未经复核" in body["message"], body["message"]
    assert body["data"]["high_total"] == 1 and body["data"]["high_reviewed"] == 0, body["data"]
    # 写上了就不该在响应里制造一个新键：`trail` 只在写不上时出现
    assert "trail" not in body["data"], body["data"]


async def test_allowed_generation_writes_no_block_row(client: TestClient, auth_headers) -> None:
    """放行路径不许留"被拦"痕 —— 否则这条判据变成"反正会有行"的空真。"""
    pid = "d5c30000-0000-4000-8000-000000000002"
    async with get_container().database().transaction() as session:
        session.add(Project(id=pid, name="D5 无结论项目", created_by=USER))

    ok = client.post(f"{REPORTS}/from-project/{pid}", headers=auth_headers)
    assert ok.status_code == 200, ok.text[:300]
    assert "report_generation_blocked" not in await _chain_actions()


async def _payloads_for(action: str) -> list[dict]:
    """链上某个 action 的全部 payload（解码）—— 上面那条用例要用，放在引用之后定义不影响，
    pytest 收集时才解析名字。（本文件已有 `_report_payloads`，那个按 `resource` 过滤报告，
    这里的 `report_generation_blocked` 的 resource 是 `report` 而不是 `report:<id>`。）"""
    import json

    async with get_container().database().session() as session:
        raw = (await session.execute(
            select(AuditEvent.payload_json).where(AuditEvent.action == action)
        )).scalars().all()
    out: list[dict] = []
    for item in raw:
        try:
            out.append(json.loads(item) if item else {})
        except (ValueError, TypeError):
            out.append({})
    return out
async def test_denied_self_approval_is_recorded(client: TestClient, auth_headers) -> None:
    """"有人试图批准自己产出的结论"这件事必须被记住，而不是当场 403 之后什么都不剩。

    拒绝所在的请求事务会被回滚，所以这条留痕走 `record_standalone_event()` 那条独立短事务
    （与 D1-B 的 `login_failed` 同一口径）。当场 403 这个答复不许变。
    """
    me = client.get("/api/v1/auth/me", headers=auth_headers).json()["data"]
    admin_id, project_id = str(me["id"]), "d5c30000-0000-4000-8000-000000000001"
    async with get_container().database().transaction() as session:
        session.add(Project(id=project_id, name="D5 自批拒绝项目", created_by=admin_id))
    async with get_container().database().transaction() as session:
        fid = await record_raw_finding(
            session, project_id=project_id, module="d5", kind="issue",
            title="同一账户出保证金", severity="high", detail={},
            source_meta=RULE_META, user_id=admin_id,   # 产出者 = 当前登录用户 ⇒ 必然 403
        )
    before = await _chain_actions()

    r = client.post(f"/api/v1/findings/{fid}/review", headers=auth_headers,
                    json={"reviewed": True})
    assert r.status_code == 403, f"自批没被拦住，这一支测不到拒绝留痕：{r.status_code} {r.text[:200]}"

    after = await _chain_actions()
    assert len(after) == len(before) + 1, (
        f"被拒绝的批准尝试没有新增链留痕（拒绝前 {len(before)} 行，之后 {len(after)} 行）"
    )
    assert "finding_review_denied" in after
    assert "finding_reviewed" not in after, "被拒绝的一趟不该同时写进一条「批准」留痕"

    async with get_container().database().session() as session:
        row = (await session.scalars(select(AuditFinding).where(AuditFinding.id == fid))).one()
    assert row.reviewed is False and row.reviewed_by is None, "拒绝的那一趟改动了结论状态"


async def test_logout_ends_the_session_on_the_chain(client: TestClient, auth_headers) -> None:
    """会话结束必须在链上有右端点，否则「这段时间是谁在用这个账户」永远闭不上。"""
    before = await _chain_actions()
    assert client.post("/api/v1/auth/logout", headers=auth_headers).status_code == 200
    after = await _chain_actions()
    assert len(after) == len(before) + 1, (
        f"登出没有新增链留痕：before={sorted(before)} after={sorted(after)}"
    )
    assert "logout" in after


async def test_denial_reports_whether_its_own_trail_was_written(
    client: TestClient, auth_headers, monkeypatch
) -> None:
    """写不上的那一次，403 必须**自己说出来**（`data.trail = "degraded"`）。

    这条是 D5 复审 N-R1-1 的常驻判据：它实测 12 次被拒自批里 5 次留痕静默丢失
    （`verify/scratch/review_R1c-*/out_review_R1c.txt`），而响应一律是干净的 403。
    不测"锁真被抢"那种时序（CI 里会 flaky），测的是**门没写成时响应诚不诚实** ——
    所以这里把那道门换成一个可控的桩：返回 False 就必须看见 degraded，返回 True 就必须没有。
    """
    import app.api.findings as findings_mod

    me = client.get("/api/v1/auth/me", headers=auth_headers).json()["data"]
    admin_id, project_id = str(me["id"]), "d5tr1p00-0000-4000-8000-000000000001"
    async with get_container().database().transaction() as session:
        session.add(Project(id=project_id, name="D5 留痕降级项目", created_by=admin_id))
    async with get_container().database().transaction() as session:
        fid = await record_raw_finding(
            session, project_id=project_id, module="d5", kind="issue",
            title="同一账户出保证金", severity="high", detail={},
            source_meta=RULE_META, user_id=admin_id,
        )

    async def _fake_fail(**_kwargs: object) -> bool:
        return False

    monkeypatch.setattr(findings_mod, "record_standalone_event", _fake_fail)
    r = client.post(f"/api/v1/findings/{fid}/review", headers=auth_headers,
                    json={"reviewed": True})
    assert r.status_code == 403, r.text[:200]
    body = r.json()
    assert (body.get("data") or {}).get("trail") == "degraded", (
        f"留痕没写上，响应里却看不见这件事：{body}"
    )

    async def _fake_ok(**_kwargs: object) -> bool:
        return True

    monkeypatch.setattr(findings_mod, "record_standalone_event", _fake_ok)
    r2 = client.post(f"/api/v1/findings/{fid}/review", headers=auth_headers,
                     json={"reviewed": True})
    assert r2.status_code == 403, r2.text[:200]
    assert r2.json()["data"]["trail"] == "ok", r2.json()["data"]


async def test_logout_reports_whether_its_own_trail_was_written(
    client: TestClient, auth_headers, monkeypatch
) -> None:
    """登出同一条口径：门写不上时响应必须说 degraded，而不是安静地回一句"已登出"。"""
    import app.api.auth as auth_mod

    async def _fake_fail(**_kwargs: object) -> bool:
        return False

    monkeypatch.setattr(auth_mod, "record_standalone_event", _fake_fail)
    r = client.post("/api/v1/auth/logout", headers=auth_headers)
    assert r.status_code == 200, r.text[:200]
    assert r.json()["data"]["trail"] == "degraded", r.json()["data"]


@pytest.mark.parametrize("extra", ["lifecycle", "logout"], ids=["文书生命周期后", "登出后"])
async def test_new_events_keep_the_chain_water_level_consistent(
    client: TestClient, auth_headers, extra: str
) -> None:
    """新加的这些写入不许把 D1 那条水位判据写坏：`audit_seq_counter.value` 必须仍等于链尾 seq。"""
    pid, rid = "d5d40000-0000-4000-8000-000000000001", "d5d40000-0000-4000-8000-000000000002"
    await _seed_draft_report(pid, rid)
    if extra == "lifecycle":
        for call in (
            lambda: client.post(f"{REPORTS}/{rid}/finalize", headers=auth_headers),
            lambda: client.get(f"{REPORTS}/{rid}/download", headers=auth_headers),
            lambda: client.post(f"{REPORTS}/{rid}/archive", headers=auth_headers),
            lambda: client.delete(f"{REPORTS}/{rid}", headers=auth_headers),
        ):
            assert call().status_code == 200
    else:
        assert client.post("/api/v1/auth/logout", headers=auth_headers).status_code == 200

    counter, tail = await _water_level()
    assert counter is not None and tail is not None, (counter, tail)
    assert counter == tail, (
        f"链尾 seq={tail} 与 audit_seq_counter.value={counter} 不一致 —— "
        "D1 的 tail_below_counter 判据会把这种形状读成尾部被人删过"
    )
