"""防篡改审计链（Phase 1 Task 4 / docs/KNOWN_GAPS.md P1-1）。

守的是一条硬性质：审计轨迹落库之后**不能被悄悄改**。今天真正在写的路径
`app/core/audit_log.py:115-136` 只追加明文 JSONL，谁都能编辑那行文件而不留痕迹；
`app/security/audit.py` 里那套链式哈希则绑在内存事件列表上，重启即失效，且
`verify_hash_chain` 零调用点（R11）。本文件钉住新链的三条不变量：

1. 每行的 HMAC 覆盖它自己的全部字段 + 上一行的 hash；
2. 校验只依赖**从库里重新读出来的行**，不依赖写会话的身份映射；
3. 改内容 / 删中间行 / 换密钥 都必须让 `verify_chain` 报出 broken_at。

R1：全部用例走 `isolated_settings`（临时 sqlite + reset_container），绝不碰开发库
`data/audit.db`；`AuditEvent` 在模块顶层导入，非生产环境的 `create_all(checkfirst=True)`
才会建出这张表。
"""
from __future__ import annotations

import asyncio
from dataclasses import FrozenInstanceError

import pytest
from sqlalchemy import delete, select, update

# `AuditEvent` 那一行不能删：只有被 import 过的表才会被非生产环境的
# create_all(checkfirst=True) 建出来（R1）。
from app.core.container import get_container
from app.infrastructure.audit_models import AuditEvent
from app.services.chain_audit import ChainAuditLogger, verify_chain

SECRET = "unit-test-chain-secret-0123456789abcdef"


@pytest.fixture(autouse=True)
async def _isolated_db_and_clean_events(isolated_settings):  # noqa: B008 - pytest 依赖注入写法
    """R1：先要隔离库（临时 sqlite），再清空全局表。

    顺序不能反：`isolated_settings` 换掉 DATABASE_URL 并 reset_container()，
    不依赖它就有可能连到开发库 data/audit.db 去 DELETE。
    """
    async with get_container().database().transaction() as session:
        await session.execute(delete(AuditEvent))
    yield


async def test_chain_links_and_verifies() -> None:
    """brief 的 happy path：写两条 → 新 session 校验 → ok=True。"""
    log = ChainAuditLogger(secret=SECRET)
    async with get_container().database().transaction() as session:
        await log.log(session, action="login", user_id="u1", username="t", resource="auth")
        await log.log(session, action="logout", user_id="u1", username="t", resource="auth")

    # 必须换 session：用写事务的 identity map 校验等于什么都没测（R2）。
    async with get_container().database().session() as session:
        report = await verify_chain(session, secret=SECRET)
    assert report.ok is True, report
    assert report.total == 2


async def test_tampering_is_detected() -> None:
    log = ChainAuditLogger(secret=SECRET)
    async with get_container().database().transaction() as session:
        await log.log(session, action="login", user_id="u1", username="t", resource="auth")
        await log.log(session, action="mfa_enable", user_id="u1", username="t", resource="auth")

    async with get_container().database().transaction() as session:
        await session.execute(
            update(AuditEvent).where(AuditEvent.action == "mfa_enable").values(username="attacker")
        )

    async with get_container().database().session() as session:
        report = await verify_chain(session, secret=SECRET)
    assert report.ok is False
    assert report.broken_at is not None


async def test_hash_survives_the_db_round_trip() -> None:
    """R2 的时区陷阱，单独钉一条。

    写入侧 `_utcnow()` 给的是 tz-aware（`datetime.now(UTC)`），而列类型是 `DateTime`
    （不带 timezone=True），SQLite 读回是 **naive**。两个 `isoformat()` 一个是
    `...+00:00`、一个不是，哈希体只要混进这个差别，**每一条链都会被判成篡改**——
    包括上面那条 happy path。所以这里断言读回是 naive，并且重新读出来仍然校验通过。
    """
    log = ChainAuditLogger(secret=SECRET)
    async with get_container().database().transaction() as session:
        await log.log(session, action="login", user_id="u1", username="t")

    async with get_container().database().session() as session:
        row = (await session.scalars(select(AuditEvent))).one()
        assert row.ts.tzinfo is None, "ts 读回必须是 naive UTC，否则哈希体不稳定"
        report = await verify_chain(session, secret=SECRET)
    assert report.ok is True, report


async def test_prev_hash_links_rows_in_seq_order() -> None:
    """首行 prev_hash 为空串，其余每行的 prev_hash 必须等于前一行的 hash。"""
    log = ChainAuditLogger(secret=SECRET)
    async with get_container().database().transaction() as session:
        for i in range(3):
            seq = await log.log(session, action=f"job_{i}", username="t")
            assert isinstance(seq, int)

    async with get_container().database().session() as session:
        rows = list(
            (await session.scalars(select(AuditEvent).order_by(AuditEvent.seq.asc()))).all()
        )
    assert [r.seq for r in rows] == [1, 2, 3]
    assert rows[0].prev_hash == ""
    assert rows[1].prev_hash == rows[0].hash
    assert rows[2].prev_hash == rows[1].hash
    assert all(len(r.hash) == 64 for r in rows)


async def test_deleting_a_middle_row_breaks_the_chain() -> None:
    """删行也是篡改：中间行被删掉后要补上不可能，连续性会断。"""
    log = ChainAuditLogger(secret=SECRET)
    async with get_container().database().transaction() as session:
        for i in range(3):
            await log.log(session, action=f"job_{i}", username="t")

    async with get_container().database().transaction() as session:
        await session.execute(delete(AuditEvent).where(AuditEvent.action == "job_1"))

    async with get_container().database().session() as session:
        report = await verify_chain(session, secret=SECRET)
    assert report.ok is False
    assert report.broken_at == 3
    assert report.total == 2


async def test_wrong_secret_reports_broken_chain() -> None:
    """密钥不对就一条都验不过——HMAC 的意义所在。"""
    log = ChainAuditLogger(secret=SECRET)
    async with get_container().database().transaction() as session:
        await log.log(session, action="login", username="t")

    async with get_container().database().session() as session:
        report = await verify_chain(session, secret="another-secret-0123456789")
    assert report.ok is False
    assert report.broken_at == 1


async def test_payload_json_is_covered_by_the_hash() -> None:
    """payload_json 在哈希体内：偷改 payload（R3 用它装 ip/UA/request_id）必须被发现。"""
    log = ChainAuditLogger(secret=SECRET)
    async with get_container().database().transaction() as session:
        await log.log(session, action="export", username="t", payload={"ip": "10.0.0.1"})

    async with get_container().database().transaction() as session:
        await session.execute(
            update(AuditEvent).where(AuditEvent.action == "export").values(
                payload_json='{"ip": "127.0.0.1"}'
            )
        )

    async with get_container().database().session() as session:
        report = await verify_chain(session, secret=SECRET)
    assert report.ok is False


async def test_empty_secret_is_rejected() -> None:
    """R9：绝不允许 secret=""（死代码 AuditLogger.default() 就是这么废掉的）。"""
    with pytest.raises(ValueError):
        ChainAuditLogger(secret="")
    with pytest.raises(ValueError):
        ChainAuditLogger(secret="   ")


async def test_default_secret_comes_from_settings() -> None:
    """不显式传密钥时，写与验都取 settings.secret_key，两边必须对得上。"""
    log = ChainAuditLogger()
    async with get_container().database().transaction() as session:
        await log.log(session, action="login", username="t")

    async with get_container().database().session() as session:
        report = await verify_chain(session)
    assert report.ok is True, report


async def test_oversized_fields_are_clipped_not_lost() -> None:
    """定长列超长时截断并留警告，而不是让整条审计写入报错（PG 会直接 raise）。"""
    log = ChainAuditLogger(secret=SECRET)
    async with get_container().database().transaction() as session:
        await log.log(
            session,
            action="login",
            username="u" * 200,
            resource="r" * 400,
            path="/p" * 400,
        )

    async with get_container().database().session() as session:
        row = (await session.scalars(select(AuditEvent))).one()
        report = await verify_chain(session, secret=SECRET)
    assert len(row.username) == 100
    assert len(row.resource) == 200
    assert len(row.path) == 300
    assert report.ok is True, report


async def test_concurrent_writes_do_not_fork_the_chain() -> None:
    """并发写必须只有一条链：顺序由"seq-1 那一行"的定义 + 数据库写锁共同保证。

    这正是不能沿用 brief 里"读最后一行"写法的原因——提交发生在进程锁之外时，
    两个并发事务会读到同一个 prev_hash，链当场分叉，而分叉在合规眼里等同篡改。
    """
    log = ChainAuditLogger(secret=SECRET)

    async def _write(idx: int) -> None:
        async with get_container().database().transaction() as session:
            await log.log(session, action=f"job_{idx}", username="t")

    await asyncio.gather(*(_write(i) for i in range(5)))

    async with get_container().database().session() as session:
        report = await verify_chain(session, secret=SECRET)
        rows = list(
            (await session.scalars(select(AuditEvent).order_by(AuditEvent.seq.asc()))).all()
        )
    assert report.ok is True, report
    assert report.total == 5
    assert [r.seq for r in rows] == [1, 2, 3, 4, 5]
    assert rows[0].prev_hash == ""


async def test_verify_report_shape() -> None:
    log = ChainAuditLogger(secret=SECRET)
    async with get_container().database().transaction() as session:
        await log.log(session, action="login", username="t")

    async with get_container().database().session() as session:
        report = await verify_chain(session, secret=SECRET)
    assert report.to_dict() == {"ok": True, "broken_at": None, "total": 1}
    # frozen dataclass：报告构造完就不能再被就地改（否则"校验通过"可以被事后涂改）。
    assert "ok=True" in repr(report)
    with pytest.raises(FrozenInstanceError):
        report.ok = False  # type: ignore[misc]
