"""尾部截断的守卫（D1 / 2026-10-24）。

守的是一条以前**整组判据都看不见**的破坏：删掉链的末行。末行的 hash 不被任何存活行引用，
所以 HMAC 与 prev_hash 两道检查都惊不动它，也不需要持密钥 —— 2026-10-24 的 D1 实验室
实测 `ok=True`（`.superpowers/evidence/d1_lab_run2.txt` 的 Q6）。

能抓住它的只有分配器水位：`next_event_seq()` 把 `value = value + 1` 与插入行放在同一个事务里，
而 `DELETE` 碰不到 `audit_seq_counter`（N46 的实测原话是"清空再写，首行拿到的仍是上一个水位
之后的号"）。所以 `counter.value == MAX(seq)` 是实现与迁移**已经在维护**的等式，
`verify_chain` 以前只是没去读它。

隔离姿势照 `tests/test_audit_chain.py`：`isolated_settings` → 临时 sqlite → `reset_container`，
绝不碰 `data/audit.db`。
"""
from __future__ import annotations

import pytest
from sqlalchemy import delete, select

from app.core.container import get_container
from app.infrastructure.audit_models import AuditEvent, AuditSeqCounter
from app.services.chain_audit import (
    COUNTER_NAME_AUDIT_EVENTS,
    REASON_SEQ_GAP,
    REASON_TAIL_BELOW_COUNTER,
    ChainAuditLogger,
    _row_hash,
    resolve_secret,
    verify_chain,
)

SECRET = "truncation-guard-secret-0123456789abcdef"


@pytest.fixture(autouse=True)
async def _isolated_db(isolated_settings):  # noqa: B008 - pytest 依赖注入写法
    async with get_container().database().transaction() as session:
        await session.execute(delete(AuditEvent))
        await session.execute(delete(AuditSeqCounter))
    yield


async def _write_chain(n: int) -> None:
    log = ChainAuditLogger(secret=SECRET)
    async with get_container().database().transaction() as session:
        for i in range(n):
            await log.log(session, action=f"job_{i}", username="t")


async def _counter_value() -> int | None:
    async with get_container().database().session() as session:
        row = (await session.scalars(
            select(AuditSeqCounter).where(AuditSeqCounter.name == COUNTER_NAME_AUDIT_EVENTS)
        )).one_or_none()
        return None if row is None else int(row.value)


async def test_deleting_the_tail_row_is_reported_below_counter() -> None:
    """三行链删掉末行 ⇒ 报断，且**唯一**能报它的就是水位（存活行的签名逐个验都是对的）。"""
    await _write_chain(3)
    async with get_container().database().session() as session:
        base = await verify_chain(session, secret=SECRET)
    assert base.ok is True and base.total == 3, base
    assert await _counter_value() == 3, "水位应当等于链尾，这是这条守卫的前提"

    async with get_container().database().transaction() as session:
        await session.execute(delete(AuditEvent).where(AuditEvent.seq == 3))

    async with get_container().database().session() as session:
        rows = (await session.scalars(select(AuditEvent).order_by(AuditEvent.seq))).all()
        # 判别性的一段：余下每一行的 HMAC 都仍然自洽 ⇒ 老判据一条都不会红。
        # 没有这一句，"守卫抓住了"就可能是"守卫顺手抓了个本来就红的东西"。
        # 注意这里比的是 `resolve_secret(SECRET)` 而不是 `SECRET`：D1-A 之后链密钥是母密钥的
        # **派生值**，写侧存的就是派生值算出来的摘要（这一句改错，本用例会以
        # "每一行都不符"的形状红掉 —— 是它替我抓到了那次过期的假设）。
        chain_key = resolve_secret(SECRET)
        assert all(_row_hash(r, chain_key) == r.hash for r in rows), [r.seq for r in rows]
        assert rows[0].prev_hash == "" and rows[1].prev_hash == rows[0].hash
        rep = await verify_chain(session, secret=SECRET)
    assert rep.ok is False, rep
    assert rep.reason == REASON_TAIL_BELOW_COUNTER, rep
    assert rep.broken_at == 3, rep
    assert rep.total == 2, rep


async def test_equal_water_level_does_not_fire() -> None:
    """反面对照（没有删东西时不许报）：守卫不能把正常链判成断链。"""
    await _write_chain(4)
    async with get_container().database().session() as session:
        rep = await verify_chain(session, secret=SECRET)
    assert rep.ok is True and rep.reason is None, rep
    assert await _counter_value() == 4


async def test_middle_deletion_still_reports_seq_gap_not_the_counter() -> None:
    """更确定的结构缺陷不许被新判据抢走结论：删中间一行仍是 `seq_gap`。"""
    await _write_chain(3)
    async with get_container().database().transaction() as session:
        await session.execute(delete(AuditEvent).where(AuditEvent.seq == 2))
    async with get_container().database().session() as session:
        rep = await verify_chain(session, secret=SECRET)
    assert rep.ok is False, rep
    assert rep.reason == REASON_SEQ_GAP, rep


async def test_counter_ahead_with_empty_table_is_still_not_ok_true_without_empty_flag() -> None:
    """整表删空：`empty` 承载"没有留痕"，水位这条不许把它冒充成"发现了篡改"。

    钉这一条是因为两边都可能写错：如果 0 行也走水位比较，`counter.value=3 > 空链` 会给出
    `tail_below_counter`，而 `empty=True` 同时为真 —— 结论就成了"既没有证据又被人改了"。
    这里量的是实际形状。
    """
    await _write_chain(3)
    async with get_container().database().transaction() as session:
        await session.execute(delete(AuditEvent))
    async with get_container().database().session() as session:
        rep = await verify_chain(session, secret=SECRET)
    assert rep.empty is True, rep
    assert rep.total == 0, rep
    assert rep.reason is None, rep
    assert rep.ok is True, rep


async def test_counter_moved_backwards_only_warns_and_is_declared_not_covered(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """反方向（水位比链尾小）**只告警不报断** —— 这一条是把局限钉在测试里，不是假装覆盖。

    合法成因不止一种（手插过 seq 的行、计数器被重建），做成硬门禁的下一次一定是被放宽。
    所以这里断言的是"它响了但没有判死"。
    """
    await _write_chain(3)
    async with get_container().database().transaction() as session:
        counter = (await session.scalars(
            select(AuditSeqCounter).where(AuditSeqCounter.name == COUNTER_NAME_AUDIT_EVENTS)
        )).one()
        counter.value = 1
    async with get_container().database().session() as session:
        with caplog.at_level("WARNING"):
            rep = await verify_chain(session, secret=SECRET)
    assert rep.reason != REASON_TAIL_BELOW_COUNTER, rep
    assert any("水位反常" in r.message or "水位反常" in str(r.args) for r in caplog.records), [
        r.message for r in caplog.records
    ]
