"""失败认证必须进链（D1-B / 2026-10-24）。

D1 实验室实拍的形状：3 轮错口令 + 1 轮成功登录之后，`audit_events` 里只有
`{('login', 200): N}` —— **关于失败的记录是 0 行**（`.superpowers/evidence/d1_lab_run2.txt` 的 Q1）。
机制不是"忘了写"，是写不进去：登录失败分支上的 `raise HTTPException(401, ...)` 发生在
成功分支那句 `audit_logger.log_in_transaction()` 之前，而留痕与请求同事务，
请求以异常收尾时整笔回滚。

这里钉四件事，最后一条最重要：
1. 错口令 / 用户不存在 / 账户被禁用 三种失败各留一行；
2. 这些行走的是 `next_event_seq()`，所以链仍然自洽、分配器水位仍然等于链尾
   （否则 D1 的尾部守卫会因为产品自己的新写法而误报）；
3. 留痕写失败**不改变认证结论** —— 401 还是 401，不许升级成 500；
4. 记的是"被尝试的身份"，不是凭空造出一个用户行。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.container import get_container
from app.infrastructure.audit_models import AuditEvent, AuditSeqCounter
from app.services.chain_audit import COUNTER_NAME_AUDIT_EVENTS, ChainAuditLogger, verify_chain


@pytest.fixture(autouse=True)
async def _isolated_db_and_clean_chain(isolated_settings):  # noqa: B008 - pytest 依赖注入写法
    async with get_container().database().transaction() as session:
        await session.execute(delete(AuditEvent))
        await session.execute(delete(AuditSeqCounter))
    yield


async def _chain_rows() -> list[AuditEvent]:
    async with get_container().database().session() as session:
        return list((await session.scalars(
            select(AuditEvent).order_by(AuditEvent.seq)
        )).all())


async def _counter_value() -> int | None:
    async with get_container().database().session() as session:
        row = (await session.scalars(
            select(AuditSeqCounter).where(AuditSeqCounter.name == COUNTER_NAME_AUDIT_EVENTS)
        )).one_or_none()
        return None if row is None else int(row.value)


async def test_three_bad_password_attempts_leave_three_chain_rows(
    client: TestClient, admin_user: dict[str, str]
) -> None:
    """三次错口令：三次 401，链上三行 `login_failed`，且链仍然自洽、水位仍然等于链尾。"""
    for i in range(3):
        r = client.post("/api/v1/auth/login",
                        json={"username": admin_user["username"], "password": f"Bad#{i}Passw0rd"})
        assert r.status_code == 401, (i, r.status_code, r.text[:200])

    rows = await _chain_rows()
    assert len(rows) == 3, [(x.action, x.status_code) for x in rows]
    assert all(x.action == "login_failed" for x in rows), [x.action for x in rows]
    assert all(x.status_code == 401 for x in rows), [x.status_code for x in rows]
    assert all("bad_password" in (x.payload_json or "") for x in rows), [x.payload_json for x in rows]
    # 成功登录的 action 是 "login"，失败必须是另一个词 —— 混用会让"链上有几次登录"
    # 这种最朴素的问法答错。
    assert not any(x.action == "login" for x in rows)

    async with get_container().database().session() as session:
        rep = await verify_chain(session)
    assert rep.ok is True, rep
    assert rep.reason is None, rep
    assert rep.total == 3, rep
    assert await _counter_value() == 3, "独立留痕也必须走 next_event_seq()，否则尾部守卫会误报"


async def test_unknown_username_attempt_is_recorded(client: TestClient) -> None:
    """用户名不存在也要留一行：这是账号枚举唯一的信号来源。

    它以前是彻底没有的 —— 而"有人拿一批用户名试出来哪些存在"正是这类系统要防的事。
    """
    r = client.post("/api/v1/auth/login",
                    json={"username": "nobody-here-zzz", "password": "Whatever#123"})
    assert r.status_code == 401, r.text[:200]
    rows = await _chain_rows()
    assert len(rows) == 1, [(x.action, x.username) for x in rows]
    assert rows[0].username == "nobody-here-zzz"
    assert "user_not_found" in (rows[0].payload_json or ""), rows[0].payload_json
    assert rows[0].user_id is None, "身份不存在就不该凭空写出一个 user_id"


async def test_disabled_account_attempt_is_recorded_as_403(
    client: TestClient, admin_user: dict[str, str]
) -> None:
    """账户被禁用 → 403，并且链上是 403 那一行（不是 401，也不是没有）。"""
    async with get_container().database().transaction() as session:
        from app.infrastructure.models import User  # noqa: PLC0415 - 与 app/api/auth.py:52 同一出处

        u = (await session.scalars(select(User).where(User.username == admin_user["username"]))).one()
        u.is_active = False

    r = client.post("/api/v1/auth/login", json=admin_user)
    assert r.status_code == 403, (r.status_code, r.text[:200])

    rows = await _chain_rows()
    assert len(rows) == 1, [(x.action, x.status_code) for x in rows]
    assert rows[0].action == "login_failed" and rows[0].status_code == 403
    assert "account_disabled" in (rows[0].payload_json or ""), rows[0].payload_json


async def test_a_broken_trail_writer_does_not_change_the_auth_verdict(
    client: TestClient, admin_user: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """留痕设施坏了也不许改变认证结论 —— 这是 `record_standalone_event` 不抛异常的那条契约。

    没有这一条，最自然的"修复"就是给独立留痕包一层 try 然后让它冒到路由外面变成 500；
    那等于让审计系统因为自己的记录故障而拒绝说出"这次没通过"，
    而且 500 还会上限计数以外的路径（客户端会重试）。
    """
    async def _boom(self, session, **kwargs):  # noqa: ANN001, ARG001 - 故意做坏的实现
        raise RuntimeError("留痕写不进库（测试注入）")

    monkeypatch.setattr(ChainAuditLogger, "log", _boom)
    r = client.post("/api/v1/auth/login",
                    json={"username": admin_user["username"], "password": "Nope#123456"})
    assert r.status_code == 401, (r.status_code, r.text[:200])
    assert await _chain_rows() == [], "写失败时不该留下半截行"
