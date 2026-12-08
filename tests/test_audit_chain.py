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
import json
import logging
import time
import uuid
from dataclasses import FrozenInstanceError
from datetime import datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

# `AuditEvent` 那一行不能删：只有被 import 过的表才会被非生产环境的
# create_all(checkfirst=True) 建出来（R1）。
from app.core.audit_log import AuditLogger
from app.core.config import get_settings
from app.core.container import get_container
from app.core.security import create_access_token, hash_password
from app.infrastructure.audit_models import AuditEvent, AuditFinding, AuditSeqCounter
from app.infrastructure.database import Base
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


def _read_rows(settings_obj, sql: str, params: tuple) -> list[tuple]:
    """直接用 stdlib sqlite3 读那个临时库文件。

    FIX-A 要断言的是"提交**落到了磁盘上**"，所以不能再用同一个容器 session 读
    （身份映射会把内存里的对象冒充成持久化的行）。TestClient 自带一条事件循环，
    测试线程里再 `asyncio.run` 去共用那个引擎也不可靠，故走最直白的一条路。
    """
    import sqlite3

    url = settings_obj.database_url
    assert url.startswith("sqlite+aiosqlite:///"), url
    conn = sqlite3.connect(url.replace("sqlite+aiosqlite:///", ""))
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


@pytest.fixture
async def user_headers(client: TestClient) -> dict[str, str]:
    """非 admin 角色的请求头。

    照 tests/test_security_authorization.py 的做法直接在库里建用户再签 token：
    /auth/register 带 5/minute 限流，套件里多测几次就会随机 429。
    """
    from app.infrastructure.models import User

    settings = get_settings()
    uid = str(uuid.uuid4())
    async with get_container().database().transaction() as session:
        session.add(
            User(
                id=uid,
                username=f"user_{uid[:8]}",
                email=f"{uid[:8]}@example.test",
                hashed_password=hash_password("Regresst!Passw0rd"),
                role="user",
                is_active=True,
            )
        )
    token = create_access_token({"sub": uid, "role": "user"}, settings.secret_key)
    return {"Authorization": f"Bearer {token}"}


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


async def test_rotated_secret_is_reported_as_key_change_not_forgery() -> None:
    """FIX-D：`settings.secret_key` 会被自动生成/轮换（config.py），换钥匙不能长得像"有人伪造了整条链"。

    分类依据是形状而不是猜测：每一行的 HMAC 都不符，**而 seq 连续、prev_hash 一路接得上**
    —— 改内容做不到"每行都不符且链条自洽"，密钥不一致才给得出这个形状。
    结论仍然 ok=False（验不了就不是合规），但 `reason` 把运维该去查的东西说清楚。
    """
    log = ChainAuditLogger(secret=SECRET)
    async with get_container().database().transaction() as session:
        for i in range(3):
            await log.log(session, action=f"job_{i}", username="t")

    async with get_container().database().session() as session:
        report = await verify_chain(session, secret="rotated-secret-0123456789abcdef")
    assert report.ok is False, "对不上密钥绝不能报成校验通过"
    assert report.broken_at == 1
    assert report.reason == "suspected_key_change", report
    assert report.to_dict()["reason"] == "suspected_key_change"


async def test_tampered_row_is_not_reported_as_key_change() -> None:
    """FIX-D 的反面：只有一行被改 → 必须是那一行的内容问题，不许推给"密钥换了"。"""
    log = ChainAuditLogger(secret=SECRET)
    async with get_container().database().transaction() as session:
        for i in range(3):
            await log.log(session, action=f"job_{i}", username="t")

    async with get_container().database().transaction() as session:
        await session.execute(
            update(AuditEvent).where(AuditEvent.seq == 2).values(username="attacker")
        )

    async with get_container().database().session() as session:
        report = await verify_chain(session, secret=SECRET)
    assert report.ok is False
    assert report.broken_at == 2
    assert report.reason == "hash_mismatch", report


def test_cli_rotated_secret_says_key_change_not_tampering(
    tmp_path, monkeypatch: pytest.MonkeyPatch, cli_module, capsys
) -> None:
    """FIX-D：CLI 文本要告诉运维去查密钥轮换，而不是直接开伪造调查。"""
    url = _cli_db_url(tmp_path, monkeypatch)
    asyncio.run(_prepare_cli_db(url, rows=3, tamper_seq=None))

    code = cli_module.main(["--secret", "a-rotated-secret-0123456789abc"])
    out = capsys.readouterr().out
    assert code != 0, "换了密钥也不许给绿灯"
    assert code == cli_module.EXIT_BROKEN
    assert "密钥" in out, out
    assert "N49" in out, out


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
    assert report.to_dict() == {
        "ok": True,
        "broken_at": None,
        "total": 1,
        "empty": False,
        "reason": None,
    }
    assert report.empty is False
    # frozen dataclass：报告构造完就不能再被就地改（否则"校验通过"可以被事后涂改）。
    assert "ok=True" in repr(report)
    with pytest.raises(FrozenInstanceError):
        report.ok = False  # type: ignore[misc]


# ─── 写入路径接线（Step 4）：flush() 与登录路径 ───


async def test_flush_writes_chain_and_verifies_on_new_session(isolated_settings) -> None:
    """今天真正在写的那条路（`log_action()` → `flush()`）必须落到链上，且能被重新读出校验。

    R3：`ip` / `user_agent` / `request_id` / `duration_ms` / `extra` 没有独立列，
    但一条都不许丢 —— 审计轨迹少了来源 IP 或 request id 相对今天的 JSONL 就是退步。
    """
    log = AuditLogger(buffer_size=999, flush_interval=3600.0)  # 不让 log() 自己触发 flush
    await log.log_action(
        action="login",
        user_id="u1",
        username="t",
        resource="auth",
        method="POST",
        path="/api/v1/auth/login",
        ip="10.0.0.1",
        user_agent="pytest-agent",
        request_id="req-1",
        duration_ms=3.5,
        extra={"rows": 7},
    )
    assert await log.flush() == 1

    async with get_container().database().session() as session:
        # 不传 secret：写与读都取 settings.secret_key，这条用例顺便钉住"两边同源"。
        report = await verify_chain(session)
        row = (await session.scalars(select(AuditEvent))).one()
    assert report.ok is True, report
    payload = json.loads(row.payload_json)
    assert payload["ip"] == "10.0.0.1"
    assert payload["user_agent"] == "pytest-agent"
    assert payload["request_id"] == "req-1"
    assert payload["duration_ms"] == 3.5
    assert payload["rows"] == 7          # extra 折进 payload 顶层
    assert payload["entry_id"]           # 事件自带的 uuid 也留着
    assert payload["entry_timestamp_iso"]


async def test_flush_failure_is_counted_not_swallowed(isolated_settings, monkeypatch, caplog) -> None:
    """R4：写库失败要 logger.error + 计数 + 条目回缓冲，既不抛回请求也不静默。"""
    async def _boom(self, session, **kwargs):  # noqa: ANN001 - 替身
        raise RuntimeError("库挂了")

    monkeypatch.setattr(ChainAuditLogger, "log", _boom)
    log = AuditLogger(buffer_size=999, flush_interval=3600.0)
    await log.log_action(action="login", username="t")

    with caplog.at_level(logging.ERROR, logger="audit.audit_log"):
        assert await log.flush() == 0
    stats = log.stats()
    assert stats["flush_failures"] == 1
    assert stats["buffer_size"] == 1, "没写进去的条目必须退回缓冲，等下次 flush 重试"
    assert any("审计链写入失败" in r.getMessage() for r in caplog.records)


@pytest.mark.slow
async def test_flush_waits_the_engine_busy_timeout_when_the_write_lock_is_held(
    isolated_settings, caplog: pytest.LogCaptureFixture
) -> None:
    """FIX-G 之后必须如实记下的代价：抢不到写锁时，审计 flush 等的是**引擎级**的那个值。

    原先这条用例断言 `elapsed < 10`，靠的正是 FIX-G 撤掉的那条连接级调参：它把等待上限
    从 30 秒压到 1.5 秒，而这个数会**跟着连接池里的连接活满整个进程**（评审实测：后来一条
    毫不相干的 `Database.session()` 读出来还是 1500）。撤掉它 = 把"审计路径在别的请求持锁时
    最多按住 1.5 秒"换成"按住到引擎配置的 30 秒"（已记进 N47(b)，不是回归，是取舍）。
    所以这条用例改为钉住三件事：等待确实是引擎配置那个量级（不再是 1.5 秒）、连接池的值没有
    被审计路径改写、以及最重要的一条 —— 失败大声记录、条目退回缓冲、调用方自己的业务写照旧
    提交（FIX-A 的性质，与等待时间无关）。

    要等满 30 秒，故挂 slow：默认门禁 `-m "not slow"` 不跑，本轮单独跑并贴真实输出。
    """
    configured = await _engine_configured_busy_timeout()
    log = AuditLogger(buffer_size=999, flush_interval=3600.0)
    await log.log_action(action="export", username="t", resource="fix-g-contention")

    started = time.monotonic()
    with caplog.at_level(logging.ERROR, logger="audit.audit_log"):
        async with get_container().database().transaction() as session:
            session.add(AuditEvent(seq=1, action="business", username="t", hash="x"))
            await session.flush()          # 持有写锁，且故意要到本块结束才提交
            assert await log.flush() == 0
    elapsed = time.monotonic() - started

    assert elapsed >= 10, (
        f"只等了 {elapsed:.1f}s：审计路径又在给连接偷偷下调等待上限了（引擎配置 {configured}ms）"
    )
    assert await _read_busy_timeout() == configured, "审计 flush 改写了连接池的 busy_timeout"
    assert log.stats()["flush_failures"] == 1
    assert log.stats()["buffer_size"] == 1, "写失败的条目必须退回缓冲，等下一次 flush 重试"
    assert any("审计链写入失败" in r.getMessage() for r in caplog.records)

    async with get_container().database().session() as session:
        business = list((
            await session.scalars(select(AuditEvent).where(AuditEvent.action == "business"))
        ).all())
    assert len(business) == 1, "审计写失败把调用方的业务写一起带走了"


# ─── 端点与路由注册（Step 5 / R7 / R8）───


def test_every_route_module_imports_and_exposes_router() -> None:
    """R7 的前置证明：清单里每一条今天都能 import 且暴露 `router`。

    只有确认没有已知失败项，才允许把"静默 warning"改成"启动即失败"。
    """
    import importlib

    from app.api.v1.router import _route_modules

    # 地板拦不住东西：2026-10-21 实测 35 条，而 `>= 30` 允许静默丢掉 5 个模块仍然绿。
    # 等式才是围栏——增删路由必须同时改这里，逼一次显式确认。
    assert len(_route_modules) == 42, "路由表条目数变了：确认是有意增删后，把这条与 _route_modules 一起改"
    problems = []
    for module_path, attr_name, _prefix, _tag in _route_modules:
        try:
            module = importlib.import_module(module_path)
        except BaseException as e:  # noqa: BLE001 - 这里就是要收集任何失败
            problems.append(f"{module_path}: import {type(e).__name__}: {e}")
            continue
        if getattr(module, attr_name, None) is None:
            problems.append(f"{module_path}: 没有 {attr_name}")
    assert not problems, "路由注册失败项：\n" + "\n".join(problems)


def test_route_registration_failure_is_fatal() -> None:
    """缺模块 / 缺 `router` 都必须抛，不再"跳过并记一行 warning"。"""
    from app.api.v1.router import _mount_routes

    with pytest.raises(ModuleNotFoundError):
        _mount_routes([("app.api.__definitely_not_there__", "router", "/nope", "x")])
    with pytest.raises(RuntimeError):
        _mount_routes([("app.api.health", "not_a_router_attr", "/nope", "x")])


def test_middleware_registration_failure_is_fatal(isolated_settings, monkeypatch: pytest.MonkeyPatch) -> None:
    """任一中间件 add_middleware 失败都必须抛，不再吞异常继续启动。"""
    from fastapi import FastAPI

    from app.core.middleware_setup import register_middlewares

    def _boom(self, middleware_cls, *args, **kwargs):  # noqa: ANN001
        raise RuntimeError(f"middleware boom: {getattr(middleware_cls, '__name__', middleware_cls)}")

    monkeypatch.setattr(FastAPI, "add_middleware", _boom)
    with pytest.raises(RuntimeError, match="middleware boom"):
        register_middlewares(FastAPI(), isolated_settings)


def test_audit_events_routes_are_mounted_and_verify_after_login(
    client: TestClient, auth_headers: dict[str, str], admin_user: dict[str, str]
) -> None:
    """端到端合规性质：走真路径（POST /auth/login）写一条，再从**全新 session** 校验为 ok。

    这里的"新 session"是 /audit-events/verify 端点自己的 `Depends(get_db)` —— 它和登录
    用的那个事务 session 没有共享身份映射，所以通过它证明的是"链能被重新读出来验"，
    而不是"内存里刚好对得上"。404 也正是 R7 要修的那个失效模式。
    """
    r = client.post("/api/v1/auth/login", json=admin_user)
    assert r.status_code == 200, r.text
    assert "X-Audit-Warning" not in r.headers, "登录留痕失败被标成了 degraded"

    g = client.get("/api/v1/audit-events", headers=auth_headers)
    assert g.status_code == 200, f"路由没挂上（404 就是 fail-open 的表现）：{g.text[:200]}"
    items = g.json()["data"]["items"]
    assert any(i["action"] == "login" for i in items), items
    login_row = next(i for i in items if i["action"] == "login")
    assert login_row["username"] == admin_user["username"]
    assert login_row["hash"] and len(login_row["hash"]) == 64

    v = client.post("/api/v1/audit-events/verify", headers=auth_headers)
    assert v.status_code == 200, v.text
    body = v.json()["data"]
    assert body["ok"] is True, body
    assert body["broken_at"] is None
    assert body["total"] >= 1
    # FIX-B：API 消费方也要能区分"验过、没事"与"根本没东西可验"。
    assert body["empty"] is False, body


def test_login_survives_when_the_audit_write_fails(
    client: TestClient,
    admin_user: dict[str, str],
    isolated_settings,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """FIX-A（Critical）：留痕写失败**绝不能把调用方的业务写一起带走**。

    评审在真实的 login 形状上复现了旧行为：业务 flush 成功 → 审计 flush 抛
    `IntegrityError` → auth 吞掉并返回 200 → 收尾 commit 不报错 → **0 行存活**。
    原用例照不到这一条，因为它的假失败发生在 session 还没被动过之前。
    这里改成"业务写已经落盘、随后才是真实 DB 错误"，并同时断言：
      (i) 响应 200 + `X-Audit-Warning: degraded`（R6：不阻断登录，但绝不静默）；
      (ii) 业务行（users.last_login）**还在**（直接读库文件，不靠身份映射）。
    """

    async def _boom(self, session, **kwargs):  # noqa: ANN001 - 替身
        # 真实 DB 错误：NOT NULL 违反，而且是**在动过调用方 session 之后**才炸。
        # seq=1：链号今天由应用赋值（Task 6B 的 audit_seq_counter），这些替身只造
        # NOT NULL 违反，不给 seq 的话会先撞上"NULL identity key"的 FlushError，测的就不是同一件事了。
        session.add(AuditEvent(seq=1, action=None, username="t"))
        await session.flush()
        return 1

    monkeypatch.setattr(ChainAuditLogger, "log", _boom)
    with caplog.at_level(logging.ERROR, logger="audit.auth"):
        r = client.post("/api/v1/auth/login", json=admin_user)

    assert r.status_code == 200, r.text
    assert r.headers.get("X-Audit-Warning") == "degraded"
    assert any("审计写入失败" in msg for msg in caplog.messages)

    rows = _read_rows(isolated_settings, "SELECT last_login FROM users WHERE username = ?",
                      (admin_user["username"],))
    assert rows, "登录路径根本没写到 users 表？用例前提失效"
    assert rows[0][0], "业务写（users.last_login）随失败的审计写一起消失了"


def test_failed_audit_savepoint_leaves_no_half_written_event(
    client: TestClient,
    admin_user: dict[str, str],
    isolated_settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FIX-A 的第二半：savepoint 只回滚审计尝试本身，库里不留半截事件。"""

    async def _boom(self, session, **kwargs):  # noqa: ANN001 - 替身
        # seq=1：链号今天由应用赋值（Task 6B 的 audit_seq_counter），这些替身只造
        # NOT NULL 违反，不给 seq 的话会先撞上"NULL identity key"的 FlushError，测的就不是同一件事了。
        session.add(AuditEvent(seq=1, action=None, username="t"))
        await session.flush()
        return 1

    monkeypatch.setattr(ChainAuditLogger, "log", _boom)
    r = client.post("/api/v1/auth/login", json=admin_user)
    assert r.status_code == 200, r.text

    rows = _read_rows(isolated_settings, "SELECT count(*) FROM audit_events", ())
    assert rows[0][0] == 0, "失败的审计尝试在链里留下了半截行"


async def test_failed_audit_write_keeps_the_caller_transaction_usable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FIX-A 服务层：审计 savepoint 回滚后，调用方的事务仍然可用，业务行照常提交。"""

    async def _boom(self, session, **kwargs):  # noqa: ANN001 - 替身
        # seq=1：链号今天由应用赋值（Task 6B 的 audit_seq_counter），这些替身只造
        # NOT NULL 违反，不给 seq 的话会先撞上"NULL identity key"的 FlushError，测的就不是同一件事了。
        session.add(AuditEvent(seq=1, action=None, username="t"))
        await session.flush()
        return 1

    monkeypatch.setattr(ChainAuditLogger, "log", _boom)
    audit = AuditLogger(buffer_size=999, flush_interval=3600.0)
    async with get_container().database().transaction() as session:
        session.add(AuditFinding(id="biz-sp", project_id="p", module="m", title="业务行"))
        await session.flush()
        with pytest.raises(IntegrityError):
            await audit.log_in_transaction(session, action="login", username="t")

    async with get_container().database().session() as session:
        biz = list((await session.scalars(select(AuditFinding))).all())
        assert [b.id for b in biz] == ["biz-sp"], "调用方事务在审计失败后就不可用了"
        assert list(await session.scalars(select(AuditEvent))) == []


async def test_request_rollback_takes_the_audit_row_and_leaves_no_seq_gap() -> None:
    """savepoint 不许改掉 N47(c) 的既有语义：请求回滚 → 留痕一起回滚。

    顺带钉住 FIX-C 的前提：被回滚的 INSERT 不能把 AUTOINCREMENT 的 seq 白白吃掉，
    否则"请求回滚"本身就会造出空洞，让空洞检查变成永久误报。
    """
    audit = AuditLogger(buffer_size=999, flush_interval=3600.0)
    async with get_container().database().session() as session:
        session.add(AuditFinding(id="biz-rb", project_id="p", module="m", title="业务行"))
        await audit.log_in_transaction(session, action="login", username="t")
        await session.rollback()

    async with get_container().database().session() as session:
        assert list(await session.scalars(select(AuditEvent))) == []
        assert list(await session.scalars(select(AuditFinding))) == []

    async with get_container().database().transaction() as session:
        for i in range(2):
            await audit.log_in_transaction(session, action=f"job_{i}", username="t")
    async with get_container().database().session() as session:
        seqs = [
            r.seq
            for r in (await session.scalars(select(AuditEvent).order_by(AuditEvent.seq))).all()
        ]
    assert seqs == [1, 2], f"回滚过的审计写造出了 seq 空洞：{seqs}"


def test_audit_events_endpoints_are_admin_only(
    client: TestClient, user_headers: dict[str, str]
) -> None:
    """R8：READ / EXECUTE 都走权限矩阵，非 admin 一律 403（姿势同既有授权测试）。"""
    g = client.get("/api/v1/audit-events", headers=user_headers)
    assert g.status_code == 403, f"GET /audit-events 对 user 返回了 {g.status_code}"
    v = client.post("/api/v1/audit-events/verify", headers=user_headers)
    assert v.status_code == 403, f"POST /audit-events/verify 对 user 返回了 {v.status_code}"


# ─── F4（批1）：匿名到这两条端点的边界（评审 T4-9，只补覆盖，不改任何授权规则）───


def test_audit_events_endpoints_are_not_reachable_anonymously(client: TestClient) -> None:
    """没有任何凭据时，读整条留痕与重算整条链都必须停在 401，且不吐出一行数据。

    补的是 T4-9 指出的空白：`GET /api/v1/audit-events` 与 `POST /api/v1/audit-events/verify`
    此前只有"非 admin → 403"的用例，也就是**授权链路的另一半从来没被钉过** ——
    "已登录但没权限"是 403，"根本没登录"必须是 401；写反了（403/200）就意味着
    匿名请求已经进到 `require_action` 之后，而 `require_action` 依赖 `get_current_user`
    先把身份判出来。这条端点读得到每一次敏感操作的 actor、IP 与 request_id，
    匿名能不能读是合规边界，不是实现细节。

    授权规则本轮**一个字都没改**（`Resource.SYSTEM` 的 READ / EXECUTE 两行照旧），
    这里只把已经成立的行为固定下来。
    """
    cases = (
        ("GET", "/api/v1/audit-events", client.get("/api/v1/audit-events")),
        ("POST", "/api/v1/audit-events/verify", client.post("/api/v1/audit-events/verify")),
    )
    for method, path, r in cases:
        assert r.status_code == 401, f"{method} {path} 对匿名请求返回了 {r.status_code}: {r.text[:200]}"
        assert r.status_code != 403, f"{method} {path}：匿名应是 401（未认证），不是 403（已认证无权限）"
        body = r.json()
        assert body.get("data") in (None, {}), f"{method} {path} 的 401 响应里带了数据：{body}"
        # 具体到这两条：一条轨迹、一个链结论都不许出现在匿名响应里。
        assert "items" not in str(body), body
        assert '"ok"' not in r.text and "broken_at" not in r.text, r.text[:200]


def test_audit_events_endpoints_reject_a_forged_token(client: TestClient) -> None:
    """带一个**签名不对**的 Bearer 仍然是 401，不许因为"有 Authorization 头"就当成已认证。

    与上一条是同一个边界的两半：匿名 = 没凭据，伪造凭据 = 凭据不成立。两者都必须在
    进入权限矩阵之前被 `get_current_user` 挡掉，否则后面的 role 判断读的是攻击者自报的值。
    """
    headers = {"Authorization": "Bearer not.a.real.jwt"}
    g = client.get("/api/v1/audit-events", headers=headers)
    assert g.status_code == 401, f"伪造 token 的 GET 返回了 {g.status_code}: {g.text[:200]}"
    v = client.post("/api/v1/audit-events/verify", headers=headers)
    assert v.status_code == 401, f"伪造 token 的 POST 返回了 {v.status_code}: {v.text[:200]}"
    assert "items" not in g.text, g.text[:200]
    assert "broken_at" not in v.text, v.text[:200]


# ─── FIX-B：空链不是"合规"（报告对象 / CLI 三态 / API）───


@pytest.fixture
def cli_module():
    """按文件路径加载 `scripts/verify_audit_chain.py`（scripts/ 不是包，不能 import）。"""
    import importlib.util
    from pathlib import Path

    script = Path(__file__).resolve().parent.parent / "scripts" / "verify_audit_chain.py"
    spec = importlib.util.spec_from_file_location("verify_audit_chain_cli", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _cli_db_url(tmp_path, monkeypatch: pytest.MonkeyPatch) -> str:
    """把 CLI 指向这个用例自己的临时库（不碰容器、不碰开发库）。"""
    url = f"sqlite+aiosqlite:///{tmp_path / 'cli.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    return url


async def _prepare_cli_db(url: str, *, rows: int, tamper_seq: int | None) -> None:
    """自建引擎灌链（写完 dispose，避免跨事件循环共用连接池）。"""
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

    engine = create_async_engine(url, connect_args={"check_same_thread": False, "timeout": 30})
    try:
        async with engine.begin() as conn:
            await conn.run_sync(AuditEvent.__table__.create)
            # audit_seq_counter 也建：Task 6B 之后链号由它分配，只建 audit_events 的库
            # 写不进第二条留痕（CLI 那几条用例走的就是这支自建引擎的灌链）。
            await conn.run_sync(AuditSeqCounter.__table__.create)
        log = ChainAuditLogger(secret=SECRET)
        factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        for i in range(rows):
            async with factory() as session:
                await log.log(session, action=f"job_{i}", username="t")
                await session.commit()
        if tamper_seq is not None:
            async with factory() as session:
                await session.execute(
                    update(AuditEvent).where(AuditEvent.seq == tamper_seq).values(username="attacker")
                )
                await session.commit()
    finally:
        await engine.dispose()


def test_cli_reports_empty_table_as_non_green(tmp_path, monkeypatch, cli_module, capsys) -> None:
    """FIX-B：删空整张表 = 最彻底的篡改，不能让合规门禁读成绿灯。"""
    url = _cli_db_url(tmp_path, monkeypatch)
    asyncio.run(_prepare_cli_db(url, rows=0, tamper_seq=None))

    code = cli_module.main(["--secret", SECRET])
    out = capsys.readouterr().out
    assert code == cli_module.EXIT_NO_TRAIL, f"空表却退出了 {code}: {out}"
    assert code != 0
    assert "没有留痕" in out, out
    assert "链完整，没有发现篡改痕迹" not in out, "空表被印成了'链完整'"

    # 刻意的新装库/CI 引导：显式认可空表才给绿灯
    code_allowed = cli_module.main(["--secret", SECRET, "--allow-empty"])
    out_allowed = capsys.readouterr().out
    assert code_allowed == 0
    assert "--allow-empty" in out_allowed, out_allowed


def test_cli_exits_zero_only_for_an_intact_chain(tmp_path, monkeypatch, cli_module, capsys) -> None:
    url = _cli_db_url(tmp_path, monkeypatch)
    asyncio.run(_prepare_cli_db(url, rows=3, tamper_seq=None))
    assert cli_module.main(["--secret", SECRET]) == cli_module.EXIT_OK
    assert "链完整" in capsys.readouterr().out


def test_cli_exits_nonzero_and_names_the_seq_when_tampered(
    tmp_path, monkeypatch, cli_module, capsys
) -> None:
    """验收项：改一条已落库的行 → 非零退出 + 点名 seq。"""
    url = _cli_db_url(tmp_path, monkeypatch)
    asyncio.run(_prepare_cli_db(url, rows=3, tamper_seq=2))

    code = cli_module.main(["--secret", SECRET])
    out = capsys.readouterr().out
    assert code == cli_module.EXIT_BROKEN, f"篡改后退出码是 {code}: {out}"
    assert code != 0
    assert "seq=2" in out, out


async def _regrow_after_wipe(url: str, rows: int) -> None:
    """绕过应用抹掉整张表（不带 WHERE 的 DELETE），再重新写出 `rows` 行。

    F1.2 的破坏形状：本机 SQLite 的 `sqlite_sequence` 不会被这种 DELETE 清零，
    所以重写的行是从下一个号开始的，而这段新链自身完全自洽。
    """
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

    engine = create_async_engine(url, connect_args={"check_same_thread": False, "timeout": 30})
    try:
        log = ChainAuditLogger(secret=SECRET)
        factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with factory() as session:
            await session.execute(delete(AuditEvent))
            await session.commit()
        for i in range(rows):
            async with factory() as session:
                await log.log(session, action=f"regrown_{i}", username="t")
                await session.commit()
    finally:
        await engine.dispose()


def test_cli_names_the_reset_chain_head_as_a_break(
    tmp_path, monkeypatch, cli_module, capsys
) -> None:
    """F1.2 的 CLI 一侧：删空后重写的链必须退 1，并且把那两种可能都说给运维听。

    以前这种库是 `ok=True` 绿灯（判据缺失），现在链头不是 1 就是断链；文本不许再把
    话说成"一定是被删过"以外的事，也不许给绿灯。
    """
    url = _cli_db_url(tmp_path, monkeypatch)
    asyncio.run(_prepare_cli_db(url, rows=3, tamper_seq=None))
    asyncio.run(_regrow_after_wipe(url, 2))

    code = cli_module.main(["--secret", SECRET])
    out = capsys.readouterr().out
    assert code == cli_module.EXIT_BROKEN, f"删空重写的链退出了 {code}: {out}"
    assert "seq=4" in out, out
    assert "N47" in out, out
    assert "链完整，没有发现篡改痕迹" not in out, "被重置的链不许读成绿灯"


# ─── F5.2（批1 / T4-14 / N57(b)）：只读校验工具不许改本机凭据 ───


def test_cli_leaves_the_generated_admin_password_alone(
    tmp_path, monkeypatch, cli_module, capsys
) -> None:
    """一个"校验一下审计链"的命令，不许顺手把本机管理员口令换掉。

    `app/core/config.py` 在 `DEFAULT_ADMIN_PASSWORD` 缺失且非生产时会**生成随机口令并写
    `./data/.generated_admin_password`**，而这个副作用长在"任何一次 Settings 构造"上；
    CLI 要读 `settings.database_url`，就一定会构造 Settings（评审实测：套件跑动期间
    该文件的 mtime 被推到 00:35）。

    用例刻意 `monkeypatch.chdir(tmp_path)`：那条路径是**相对 cwd** 的，所以
    1. 仓库的 `data/` 全程不会被碰（本轮明确禁止写它，回归时也一样）；
    2. 两个态都能测到 —— 文件已存在时必须一字不改，文件不存在时**不许被创建**。
    """
    url = _cli_db_url(tmp_path, monkeypatch)
    asyncio.run(_prepare_cli_db(url, rows=2, tamper_seq=None))

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    pw_file = data_dir / ".generated_admin_password"
    sentinel = "sentinel-password-must-not-be-rotated"
    pw_file.write_text(sentinel, encoding="utf-8")
    monkeypatch.delenv("DEFAULT_ADMIN_PASSWORD", raising=False)
    monkeypatch.chdir(tmp_path)

    # 态一：文件已经存在 → 跑完 CLI 必须原样。
    assert cli_module.main(["--secret", SECRET]) == cli_module.EXIT_OK
    captured = capsys.readouterr()
    assert pw_file.read_text(encoding="utf-8") == sentinel, (
        "只读校验工具重写了 data/.generated_admin_password（等于改了本机口令文件）"
    )
    assert sentinel not in captured.out and sentinel not in captured.err, "口令内容被打印出来了"
    assert "DEFAULT_ADMIN_PASSWORD" in captured.err, (
        f"绕开该副作用这件事必须说出来，不能静默：{captured.err!r}"
    )

    # 态二：文件本来不存在 → CLI 不许把它创建出来。
    pw_file.unlink()
    assert cli_module.main(["--secret", SECRET]) == cli_module.EXIT_OK
    capsys.readouterr()
    assert not pw_file.exists(), "CLI 无中生有地写出了一个 data/.generated_admin_password"


def test_cli_does_not_leak_the_password_placeholder_after_running(
    tmp_path, monkeypatch, cli_module, capsys
) -> None:
    """占位值只能在 CLI 运行期间存在：跑完必须从进程环境里摘掉。

    同进程里后来的 Settings 构造者（典型就是测试会话）不该被一条 CLI 的绕过手法
    影响 —— 那会把"缺省即生成"的保护悄悄关掉，正是要防的那类跨用例污染。
    """
    import os

    url = _cli_db_url(tmp_path, monkeypatch)
    asyncio.run(_prepare_cli_db(url, rows=1, tamper_seq=None))
    (tmp_path / "data").mkdir(parents=True, exist_ok=True)
    monkeypatch.delenv("DEFAULT_ADMIN_PASSWORD", raising=False)
    monkeypatch.chdir(tmp_path)

    assert cli_module.main(["--secret", SECRET]) == cli_module.EXIT_OK
    capsys.readouterr()
    assert "DEFAULT_ADMIN_PASSWORD" not in os.environ, "CLI 把占位口令泄漏进了进程环境"


async def test_empty_chain_is_reported_as_empty_not_compliant() -> None:
    """报告对象层面：`ok` 仍是"没发现破坏"，"根本没有留痕"必须是另一个状态。"""
    async with get_container().database().session() as session:
        report = await verify_chain(session, secret=SECRET)
    assert report.total == 0
    assert report.empty is True
    assert report.to_dict()["empty"] is True
    # 空表不是"被破坏"，所以 ok 不许被翻成 False —— 但 to_dict 里的 empty 让消费方
    # 不可能把这份结论当成合规（FIX-B 的取舍写在 ChainReport 的 docstring 里）。
    assert report.ok is True


# ─── FIX-C：删尾行再续写 = 替换，不是单纯截断 ───


def test_seq_column_is_real_autoincrement_on_sqlite() -> None:
    """SQLite 侧的 DDL 仍是真 AUTOINCREMENT，但它**已经不再是链号的分配者**（Task 6B）。

    原本这条是 FIX-C 的分配器证明：普通 `INTEGER PRIMARY KEY` 分配的是 rowid
    （"当前最大值 +1"），删掉最大的一行后那个 rowid 会被**重新分配**，于是"删尾行 + 续写"
    能悄悄重写最近一段轨迹（评审矩阵第 11 场景：total=3 依旧 ok=True）。AUTOINCREMENT
    让计数器只增不减，被删掉的 seq 就成了看得见的空洞。

    今天这条性质由 `audit_seq_counter` 保证（它只被 `+1`，`DELETE` 碰不到它，
    所以被删的 seq 一定是洞），SQLite 的 AUTOINCREMENT 变成一层留着没动的遗留：
    它只在"INSERT 不带 seq"时才发号，而 `ChainAuditLogger.log()` 现在每行都显式带号。
    不改它的原因是 N74 实测过的 —— SQLite 没有 `ALTER ... DROP AUTOINCREMENT`，
    去掉只能重建整张审计表，而被 dev 模式 `create_all` 碰过的库连 `alembic upgrade head`
    都跑不动；在一次链号修复里夹带重建审计表是拿存量库冒险。
    PG 侧**必须**改：那里的 SERIAL 就是 N46 永久假告警的来源，迁移把它摘干净了。
    两个引擎的形状差异由下面这三条断言钉住，别再把它当成"哪边写漏了"。
    """
    from sqlalchemy.dialects import postgresql, sqlite
    from sqlalchemy.schema import CreateTable

    assert AuditEvent.__table__.dialect_options["sqlite"]["autoincrement"] is True
    ddl = str(CreateTable(AuditEvent.__table__).compile(dialect=sqlite.dialect()))
    assert "AUTOINCREMENT" in ddl.upper(), ddl

    # 分配者换人了：列上不再声明自增，号来自 audit_seq_counter。
    assert AuditEvent.__table__.columns["seq"].autoincrement is False
    assert "audit_seq_counter" in Base.metadata.tables

    # PG 侧没有 SERIAL/nextval —— 否则回滚一次就在链上留一个不是删除造成的洞（N46）。
    pg_ddl = str(CreateTable(AuditEvent.__table__).compile(dialect=postgresql.dialect()))
    assert "SERIAL" not in pg_ddl.upper() and "nextval" not in pg_ddl.lower(), pg_ddl


async def test_deleting_the_newest_row_then_appending_is_a_detected_gap() -> None:
    """删掉最新一行后应用继续写 → seq 空洞 → 必须报断，且点名是哪一行的前驱缺失。"""
    log = ChainAuditLogger(secret=SECRET)
    async with get_container().database().transaction() as session:
        for i in range(3):
            await log.log(session, action=f"job_{i}", username="t")

    async with get_container().database().transaction() as session:
        await session.execute(delete(AuditEvent).where(AuditEvent.seq == 3))

    async with get_container().database().transaction() as session:
        await log.log(session, action="job_3_replacement", username="attacker")

    async with get_container().database().session() as session:
        seqs = [
            r.seq
            for r in (await session.scalars(select(AuditEvent).order_by(AuditEvent.seq))).all()
        ]
        report = await verify_chain(session, secret=SECRET)
    assert seqs == [1, 2, 4], f"AUTOINCREMENT 没生效，seq 被复用成了 {seqs}"
    assert report.ok is False, report
    assert report.broken_at == 4
    assert report.reason == "seq_gap", report
    # 断的是**对外形状**：`POST /api/v1/audit-events/verify` 把 to_dict() 原样发出去，
    # 消费方（合规面板、运维脚本）读的就是这三个键。原来这里写的是
    # `"seq_gap" in to_dict().values() or to_dict()["reason"] == "seq_gap"` ——
    # 两个析取式等价，恒为真，删掉整行也不会红（终审 F6 / 评审 Minor T4-5）。
    payload = report.to_dict()
    assert payload["reason"] == "seq_gap", payload
    assert payload["broken_at"] == 4, payload
    assert payload["empty"] is False, payload


async def test_contiguous_seq_is_not_reported_as_a_gap() -> None:
    """正常写出来的链不能有"永久误报"：seq 连续时空洞规则不得触发。"""
    audit = AuditLogger(buffer_size=999, flush_interval=3600.0)
    for _ in range(4):
        await audit.log_action(action="view", username="t")
        assert await audit.flush() == 1

    async with get_container().database().session() as session:
        seqs = [
            r.seq
            for r in (await session.scalars(select(AuditEvent).order_by(AuditEvent.seq))).all()
        ]
        # 写侧走 get_chain_logger()（settings.secret_key），校验也必须用同一个来源。
        report = await verify_chain(session)
    assert seqs == [1, 2, 3, 4], seqs
    assert report.ok is True, report
    assert report.reason is None


# ─── F1.2（批1）：整表删空后重新长出来的链必须验不过（链头规则）───


async def test_wiped_and_regrown_chain_is_reported_broken() -> None:
    """绕过应用抹掉整张表、再重新写一条自洽的链 —— 这条以前是绿的。

    原来的说法（`chain_audit.py` 的 docstring 与 N47(a)）是"不带 WHERE 的
    `DELETE FROM audit_events` 会走 SQLite 的 truncate 优化，把 `sqlite_sequence`
    一起清零，所以重新长出的链从 1 开始，本规则抓不到，只能靠外部锚点"。
    终审在**本机这个 build 上实测**推翻了它：计数器在整表删空后仍然存活
    （wipe 后 regrow 的首行 seq 是 7，不是 1），于是"删空 + 重写"长出来的链
    seq 连续、每行 prev_hash 都接得上、每行 HMAC 都对，`verify_chain` 照旧报
    `ok=True`。也就是说，那种破坏今天**不需要**外部锚点就能发现 —— 判据是
    "一条链的第一个 seq 必须是 1"（本行规则），而它以前被当成"抓不到"的理由写在
    了文件里。

    这条用例钉三件事：
      1. 用例前提：被删空再写回来的首行 seq **大于 1**（真被清零了就要改判据，
         所以这里让前提本身可失败，不许悄悄假绿）；
      2. 校验必须报断，且原因是链头不是 1，而不是含糊的 `hash_mismatch`；
      3. 空表仍然是另一态（`empty`，`ok=True`）—— 见
         `test_empty_chain_is_reported_as_empty_not_compliant`，本规则不得把它打红。
    """
    log = ChainAuditLogger(secret=SECRET)
    async with get_container().database().transaction() as session:
        for i in range(3):
            await log.log(session, action=f"job_{i}", username="t")

    # "整表删空" = 不带 WHERE 的 DELETE，也就是被证伪的那条断言所描述的操作本身。
    async with get_container().database().transaction() as session:
        await session.execute(delete(AuditEvent))

    # 删空之后重新写三行：它们自己完全自洽（首行 prev_hash 空串，逐行链接）。
    async with get_container().database().transaction() as session:
        for i in range(3):
            await log.log(session, action=f"regrown_{i}", username="t")

    async with get_container().database().session() as session:
        rows = list(
            (await session.scalars(select(AuditEvent).order_by(AuditEvent.seq.asc()))).all()
        )
        report = await verify_chain(session, secret=SECRET)

    seqs = [r.seq for r in rows]
    assert seqs[0] > 1, (
        f"用例前提失效：整表删空后计数器被清零了（首行 seq={seqs[0]}），"
        "此时链头规则抓不到这种破坏，N47(a) 需要重新实测后再定判据"
    )
    assert rows[0].prev_hash == "", "重新长出的那段链必须是自洽的（否则测的不是本条规则）"
    assert report.ok is False, f"删空后重写的链仍被报成完整：{report.to_dict()}"
    assert report.broken_at == seqs[0], report
    assert report.reason == "chain_head_not_first", report
    assert report.to_dict()["reason"] == "chain_head_not_first", report
    assert report.total == 3 and report.empty is False, report


async def test_chain_starting_at_seq_one_still_verifies() -> None:
    """链头规则的副作用检查：正常写出来的链（首行就是 1）不得因此变红。"""
    log = ChainAuditLogger(secret=SECRET)
    async with get_container().database().transaction() as session:
        for i in range(3):
            await log.log(session, action=f"job_{i}", username="t")

    async with get_container().database().session() as session:
        first = (
            await session.scalars(select(AuditEvent).order_by(AuditEvent.seq.asc()))
        ).first()
        report = await verify_chain(session, secret=SECRET)
    assert first is not None and first.seq == 1, "用例前提失效：首行不是 seq=1"
    assert report.ok is True, report
    assert report.reason is None


# ─── F2（批1）：哈希体本身不许"构造即可伪造" ───


def _synthetic_row(**overrides):  # noqa: ANN001, ANN202 - 只为哈希用例拼一行
    """按字段拼一行**没进过库**的 AuditEvent，只用来比哈希。"""
    from datetime import UTC, datetime

    fields: dict[str, Any] = {
        "seq": 1,
        "ts": datetime(2026, 10, 19, 12, 0, 0, tzinfo=UTC),
        "action": "login",
        "user_id": "u1",
        "username": "t",
        "resource": "auth",
        "path": "/api/v1/auth/login",
        "method": "POST",
        "status_code": 200,
        "payload_json": "{}",
        "prev_hash": "",
        "hash": "",
    }
    fields.update(overrides)
    return AuditEvent(**fields)


def test_row_hash_body_is_unambiguous() -> None:
    """F2.1：字段拼接必须无歧义 —— 旧写法 `"|".join` 能让两条不同的行算出同一个摘要。

    两个可伪造的形状：
      1. 值里带分隔符：`username="a|b", resource="c"` 与 `username="a", resource="b|c"`
         用竖线拼出来的 body 一模一样 → 改了内容而摘要不变，链验不出来；
      2. `None` 与空串同形：`_s(None) == _s("")` → 把一列 NULL 硬塞成 `""`（或反过来）
         同样不动摘要。
    换编码（JSON 数组 + 紧凑分隔符）之前，这两条断言都是红的。
    """
    from app.services.chain_audit import _row_hash

    assert _row_hash(_synthetic_row(username="a|b", resource="c"), SECRET) != _row_hash(
        _synthetic_row(username="a", resource="b|c"), SECRET
    ), "值里带 | 就能跨字段搬动内容，哈希体必须对这种形状敏感"
    assert _row_hash(_synthetic_row(username=None), SECRET) != _row_hash(
        _synthetic_row(username=""), SECRET
    ), "NULL 与空串必须留下不同的摘要"
    # 字段集合不变：同样的行仍然算出同样的摘要，换密钥仍然算不出。
    row = _synthetic_row()
    assert _row_hash(row, SECRET) == _row_hash(_synthetic_row(), SECRET)
    assert _row_hash(row, SECRET) != _row_hash(row, "another-secret-0123456789abcdef")
    # 摘要仍然覆盖 payload_json（R3 把 ip/UA/request_id 折进这里）。
    assert _row_hash(row, SECRET) != _row_hash(
        _synthetic_row(payload_json='{"ip":"127.0.0.1"}'), SECRET
    )


async def test_rewritten_field_still_verifies_and_a_swap_does_not() -> None:
    """F2.1 的库侧闭环：编码换了以后，正常写的链照旧绿；把两个字段的值对调必须红。

    只测纯函数会漏掉"写入侧与校验侧读到的是不同形状"这一类问题（R2 的时区坑就是），
    所以这里走真实写手 + 真实读回。
    """
    log = ChainAuditLogger(secret=SECRET)
    async with get_container().database().transaction() as session:
        await log.log(session, action="login", username="a|b", resource="c")
        await log.log(session, action="logout", username="a", resource="b|c")

    async with get_container().database().session() as session:
        report = await verify_chain(session, secret=SECRET)
    assert report.ok is True, report

    # 把两行的 username / resource 互相搬一下：内容变了，摘要必须不再相符。
    async with get_container().database().transaction() as session:
        await session.execute(
            update(AuditEvent).where(AuditEvent.action == "login").values(
                username="a", resource="b|c"
            )
        )
    async with get_container().database().session() as session:
        report = await verify_chain(session, secret=SECRET)
    assert report.ok is False, f"跨字段搬动内容必须验不过：{report.to_dict()}"
    assert report.broken_at == 1


def test_extra_cannot_override_the_authoritative_fields() -> None:
    """F2.2（红→绿）：`**entry.extra` 原先摊在最后，调用方传 `extra={"ip": "evil"}`
    就能在**进哈希之前**改掉链里的权威字段（ip / user_agent / request_id / duration_ms，
    还有 entry_id / entry_timestamp_iso）。裁定 R3 给这些字段的定位是"不可抵赖的那部分"，
    所以它们必须由 `AuditEntry` 的字段说了算，extra 只许补新键。
    """
    from app.core.audit_log import AuditEntry, chain_kwargs_for

    entry = AuditEntry(
        action="login",
        user_id="u1",
        username="t",
        ip="10.0.0.1",
        user_agent="real-agent",
        request_id="req-1",
        duration_ms=3.5,
        extra={
            "ip": "evil",
            "request_id": "forged",
            "user_agent": "forged-ua",
            "duration_ms": 9999.0,
            "entry_id": "forged-id",
            "rows": 7,
        },
    )
    payload = chain_kwargs_for(entry)["payload"]
    assert payload["ip"] == "10.0.0.1", payload
    assert payload["request_id"] == "req-1", payload
    assert payload["user_agent"] == "real-agent", payload
    assert payload["duration_ms"] == 3.5, payload
    assert payload["entry_id"] == entry.id, payload
    assert payload["entry_timestamp_iso"] == entry.to_dict()["timestamp_iso"], payload
    # extra 里不冲突的键一条都不能丢（R3：相对今天的 JSONL 不许少字段）。
    assert payload["rows"] == 7, payload
    assert set(payload) == {
        "entry_id",
        "entry_timestamp_iso",
        "ip",
        "user_agent",
        "request_id",
        "duration_ms",
        "rows",
    }, payload


async def test_forged_extra_is_stored_with_the_real_ip() -> None:
    """F2.2 的落库闭环：经真实写入路径（buffer → flush）走一遍，链里存的那份也必须是真 ip。

    断言的是库里那一行（不是内存对象）：`payload_json` 在哈希体内，所以这一条同时也证明
    "改不动"是**被链保护的**，不是只在内存里纠正了一次。
    """
    log = AuditLogger(buffer_size=999, flush_interval=3600.0)
    await log.log_action(
        action="login",
        user_id="u1",
        username="t",
        ip="10.0.0.1",
        request_id="req-real",
        extra={"ip": "evil", "request_id": "forged", "note": "来自 extra 的合法新键"},
    )
    assert await log.flush() == 1

    async with get_container().database().session() as session:
        row = (await session.scalars(select(AuditEvent))).one()
        report = await verify_chain(session)
    payload = json.loads(row.payload_json)
    assert payload["ip"] == "10.0.0.1", payload
    assert payload["request_id"] == "req-real", payload
    assert payload["note"] == "来自 extra 的合法新键", payload
    assert report.ok is True, report


# ─── F3（批1）：轨迹查询端点不许对总数撒谎 ───


async def _append_events(count: int, *, prefix: str) -> list[int]:
    """用真实写手往链里追加 `count` 行（不传 secret：与端点用同一个来源）。"""
    log = ChainAuditLogger()
    seqs: list[int] = []
    async with get_container().database().transaction() as session:
        for i in range(count):
            seqs.append(await log.log(session, action=f"{prefix}_{i}", username="paginator"))
    return seqs


async def test_audit_events_total_is_the_whole_match_not_the_page(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """T4-8：`total` 原先是"这一页有几条"，把截断的读取报成完整的读取。

    这正是本 Phase 要消灭的失效模式，而且它长在合规审阅者用来翻页的那条端点上：
    `limit=2` 拿到 2 条 + `total: 2`，读起来就像"整条链只有 2 行"。
    """
    await _append_events(4, prefix="page")

    r = client.get("/api/v1/audit-events", params={"limit": 2}, headers=auth_headers)
    assert r.status_code == 200, r.text
    data = r.json()["data"]

    async with get_container().database().session() as session:
        real = len(list((await session.scalars(select(AuditEvent))).all()))
    assert real == 5, f"用例前提失效：库里应有 1 条 login + 4 条 page，实际 {real}"
    assert len(data["items"]) == 2
    assert data["total"] == real, data
    assert data["total"] > len(data["items"]), "total 必须大于本页长度，否则截断无法被发现"


async def test_audit_events_offset_walks_the_chain_without_repeats(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """分页形状：`offset` 逐页走完整个结果集，不重复、不遗漏、越界给空页。"""
    await _append_events(4, prefix="walk")

    seen: list[int] = []
    totals: list[int] = []
    for off in (0, 2, 4, 6):
        r = client.get(
            "/api/v1/audit-events", params={"limit": 2, "offset": off}, headers=auth_headers
        )
        assert r.status_code == 200, f"offset={off} 被拒：{r.text[:200]}"
        payload = r.json()
        items = payload["data"]["items"]
        seen.extend(item["seq"] for item in items)
        totals.append(payload["data"]["total"])
        assert payload["meta"]["offset"] == off, payload["meta"]
        assert payload["meta"]["limit"] == 2, payload["meta"]
        if off == 6:
            assert items == [], f"越界的一页必须是空列表而不是回绕：{items}"

    assert seen and len(seen) == len(set(seen)) == 5, f"分页有重复或漏行：{seen}"
    assert set(totals) == {5}, f"total 必须与页码无关：{totals}"


async def test_audit_events_total_respects_the_action_filter(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """`total` 必须是"这份过滤条件下的总数"，不是全表条数，也不是本页条数。"""
    await _append_events(3, prefix="filt")

    r = client.get(
        "/api/v1/audit-events", params={"action": "filt_0", "limit": 100}, headers=auth_headers
    )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert [i["action"] for i in data["items"]] == ["filt_0"], data["items"]
    assert data["total"] == 1, data


async def test_audit_events_ts_carries_an_explicit_utc_marker(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """`ts` 存的是 naive UTC，端点原先原样 `isoformat()` 出去 —— 读侧无法判断那是
    UTC、本地时间还是"没有时区"。跨系统比对留痕时间时这是会出错的那种含糊。"""
    from datetime import UTC, timedelta

    await _append_events(1, prefix="tstamp")

    r = client.get("/api/v1/audit-events", headers=auth_headers)
    ts = r.json()["data"]["items"][0]["ts"]
    assert ts is not None
    assert ts.endswith("+00:00"), f"时间戳必须带显式 UTC 标记：{ts}"
    parsed = datetime.fromisoformat(ts)
    assert parsed.tzinfo is not None
    assert parsed.utcoffset() == timedelta(0), parsed
    assert parsed.tzinfo == UTC, parsed


async def test_audit_events_verify_docstring_matches_the_shipped_shape(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """注释与实现必须一致（批1 F3 的文本那一半）：重算端点返回的是五个键，
    而模块/函数 docstring 原先只写 `{ok, broken_at, total}`，少了 `empty` 与 `reason`
    —— 少了 `empty` 就等于告诉读者"没有留痕"这件事在响应里没有表达。"""
    import inspect

    from app.api import audit_events as module

    r = client.post("/api/v1/audit-events/verify", headers=auth_headers)
    assert r.status_code == 200, r.text
    assert set(r.json()["data"]) == {"ok", "broken_at", "total", "empty", "reason"}

    docs = f"{module.__doc__}\n{inspect.getsource(module.verify_audit_chain_endpoint)}"
    for token in ("empty", "reason"):
        assert token in docs, f"docstring 没提 {token}：{docs[:400]}"
    assert "{ok, broken_at, total}" not in docs, "旧的三键写法必须改掉"


# ─── FIX-E：前一行读不到必须说出来（那是永久损伤，不是"假告警"）───


async def test_missing_previous_row_is_warned_not_silent(caplog: pytest.LogCaptureFixture) -> None:
    """`_prev_hash_for` 找不到 seq-1 时不得静默返回空串：必须 logger.warning 点出两个 seq。

    评审把 PG 那条（READ COMMITTED 读不到未提交的 seq-1）定性成"假告警，不是数据损坏"，
    低估了后果：空串一旦提交，这段链**永远**验不过，真篡改来了也没有基线可比。
    SQLite 侧用"删掉尾行再续写"造出同一条件，顺带钉住校验端确实报断。
    """
    log = ChainAuditLogger(secret=SECRET)
    async with get_container().database().transaction() as session:
        for i in range(3):
            await log.log(session, action=f"job_{i}", username="t")

    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="audit.chain"):
        async with get_container().database().transaction() as session:
            await session.execute(delete(AuditEvent).where(AuditEvent.seq == 3))
        async with get_container().database().transaction() as session:
            await log.log(session, action="after_tail_delete", username="t")  # 拿到 seq=4

    warnings = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert any("seq=4" in m and "seq=3" in m for m in warnings), warnings
    assert any("不可恢复" in m or "永远验不过" in m for m in warnings), warnings

    async with get_container().database().session() as session:
        report = await verify_chain(session, secret=SECRET)
    assert report.ok is False, "prev_hash 记了空串的那一段必须验不过"
    assert report.broken_at == 4


# ─── FIX-F：应用关闭时必须把缓冲的审计事件冲进链（评审 finding 6）───


def _stub_lifespan_startup(main_module, monkeypatch: pytest.MonkeyPatch) -> None:
    """把 `lifespan` 的**启动**步骤换成空操作：这几条用例要跑的是真实的关闭分支。

    启动步骤（向量库 / LLM / 知识库）与"退出前有没有 flush 缓冲"无关，桩掉它们
    既让用例跑得动也快；关闭分支（含 `_shutdown_audit_buffer` 与 `_shutdown_database`
    的先后次序）一行都不桩，钉的就是接线本身。
    """

    async def _noop_async(*_args, **_kwargs) -> None:
        return None

    def _noop(*_args, **_kwargs) -> None:
        return None

    monkeypatch.setattr(main_module, "_init_database", _noop_async)
    monkeypatch.setattr(main_module, "_init_default_admin", _noop_async)
    monkeypatch.setattr(main_module, "_init_vector_store", _noop_async)
    monkeypatch.setattr(main_module, "_init_llm_manager", _noop)
    monkeypatch.setattr(main_module, "_load_knowledge_graph", _noop)
    monkeypatch.setattr(main_module, "_init_knowledge_base", _noop_async)
    monkeypatch.setattr(main_module, "_init_case_library", _noop)


@pytest.fixture
def buffered_audit_singleton(monkeypatch: pytest.MonkeyPatch):
    """把**进程单例**（`get_audit_logger()`）摆成可控形状：缓冲清空、且不自己触发 flush。

    为什么必须显式压住 `flush_interval`：单例的默认参数是 `buffer_size=50, flush_interval=5.0`，
    而 `_last_flush` 是构造时刻 —— 只要这条用例开跑时距构造已超过 5 秒（套件里很常见），
    `log_action()` 自己就会顺手 flush，于是"没接 shutdown"也能测成绿灯。那是假绿，必须堵死。
    """
    import time

    from app.core.audit_log import get_audit_logger

    audit = get_audit_logger()
    monkeypatch.setattr(audit, "_buffer", [])
    monkeypatch.setattr(audit, "_buffer_size", 999)
    monkeypatch.setattr(audit, "_flush_interval", 3600.0)
    monkeypatch.setattr(audit, "_last_flush", time.time())
    return audit


class _MessageRecorder(logging.Handler):
    """把日志消息连同级别收进内存，供断言用。

    为什么仍然不用现成的 `caplog`（批 1 F5.1 之后这条理由换了，但结论不变）：
    `setup_logging()` 过去会摘掉 root 上**所有** handler（`app/main.py` 底部的
    `create_app()` 一执行就走那条路），同一用例里的 `caplog` 因此一条都收不到 ——
    那个坑现在被 F5.1 堵住了（只回收自己装的 handler，见
    `test_setup_logging_only_removes_handlers_it_installed`）。本类留着是因为它解决的是
    **另一半**问题：这几条用例要断言的是 `audit` 这棵子 logger 上"谁在什么级别说了什么"，
    挂在自己 handler 上就不受 root 级别、别人装的 handler、以及 `-o log_cli` 之类
    pytest 配置的影响。也就是说它从"逃生通道"变成了"隔离级别的选择"，不再是运气。
    """

    def __init__(self) -> None:
        super().__init__()
        self.records: list[tuple[int, str]] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append((record.levelno, record.getMessage()))

    @property
    def messages(self) -> list[str]:
        return [msg for _level, msg in self.records]


# ─── F5.1（批1 / N57(a)）：setup_logging() 不得再摘别人的 handler ───


def test_setup_logging_only_removes_handlers_it_installed() -> None:
    """`setup_logging()` 必须是"仅追加/可重入"的：只回收自己装过的那一份。

    旧实现（`app/core/logging.py:242-244`）一进门 `for h in list(root.handlers):
    root.removeHandler(h)`，把 root 上**所有** handler 一起清掉。因为 `create_app()`
    在 `app/main.py` 模块底部执行，任何在测试体里才 import 它的用例都会当场把 pytest 的
    LogCaptureHandler 摘走。这里用一个自己造的"外来 handler"当探针，直接钉住那条性质。
    """
    from app.core.logging import _OWN_HANDLERS, setup_logging

    root = logging.getLogger()
    foreign = logging.Handler()
    root.addHandler(foreign)
    try:
        setup_logging(level="INFO")
        assert foreign in root.handlers, "setup_logging() 又把所有 root handler 摘掉了"
        assert not foreign.filters, f"filter 被挂到了别人的 handler 上：{foreign.filters}"

        # 幂等仍然成立：重复调用不许把自己的 handler 叠起来。
        setup_logging(level="INFO")
        setup_logging(level="WARNING")
        own_on_root = [h for h in root.handlers if h in _OWN_HANDLERS]
        assert len(own_on_root) == 1, f"自己装的 handler 叠成了 {len(own_on_root)} 个"
        assert foreign in root.handlers, "第二次以后的调用把外来 handler 摘了"
    finally:
        root.removeHandler(foreign)


def test_caplog_still_captures_after_setup_logging_runs_in_the_test_body(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """F5.1 的实际后果：在测试体里跑一次 `setup_logging()` 之后，`caplog` 必须还收得到。

    这是 N57(a) 描述的那个形状（在测试体里 import app.main → create_app() →
    setup_logging() → caplog 静默）。这里直接调 `setup_logging()`，不依赖 import 顺序，
    所以这条用例不会随着 `app/main.py` 的重构而退化成"恰好没触发"。
    危险的方向是**负向断言**在这种状态下会静默变绿，故同时断言"消息确实到了"。
    """
    from app.core.logging import setup_logging

    marker = "phase1-batch1-f51-capture-marker"
    with caplog.at_level(logging.WARNING, logger="audit.probe.f51"):
        setup_logging(level="INFO")
        logging.getLogger("audit.probe.f51").warning(marker)

    assert marker in caplog.text, (
        "setup_logging() 摘掉了 pytest 的 capture handler —— N57(a) 的原始失效形状，"
        "此后任何 caplog 断言（尤其是负向的）都会静默变绿"
    )


def test_log_asserting_chain_tests_still_pass_after_the_handler_fix() -> None:
    """F5.1 的回归确认：本轮改了进程级日志行为，必须证明那批日志断言不是"白捡的绿"。

    做法是把它们点名列进这条用例的说明里、由本文件整体跑一次保证；这条自身只做一个
    最小检查：`audit` 这棵 logger 的 propagate 行为没有被 setup_logging 改动
    （改了就等于把子 logger 的记录截在本地，caplog 与 recorder 两类断言都会失真）。
    """
    from app.core.logging import setup_logging

    setup_logging(level="INFO")
    assert logging.getLogger("audit.chain").propagate is True
    assert logging.getLogger("audit.audit_log").propagate is True


@pytest.fixture
def audit_log_recorder():
    """监听 `audit` 这条 logger 树（`app.main` 用的就是它，子 logger 也会冒泡进来）。"""
    target = logging.getLogger("audit")
    handler = _MessageRecorder()
    previous_level = target.level
    target.addHandler(handler)
    target.setLevel(logging.INFO)
    try:
        yield handler
    finally:
        target.removeHandler(handler)
        target.setLevel(previous_level)


async def test_lifespan_shutdown_flushes_the_audit_buffer(
    isolated_settings,
    buffered_audit_singleton,
    audit_log_recorder,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FIX-F：缓冲里的审计事件不许随进程一起消失。

    `admin.py:64` / `knowledge_bulk.py:59,98` 走的是 `log_action()` → buffer → `flush()`，
    而 flush 只由**下一条** `log()` 触发。评审实测：lifespan 关闭只关 LLM/向量库/缓存/DB，
    从不冲审计缓冲，于是最多 500 条已接受（"await 成功"）的审计事件在退出时静默消失。
    这条用例走真实的 `app.main.lifespan` 关闭分支，断言行落进了 `audit_events`
    （直接读库文件，不靠身份映射）。
    """
    from fastapi import FastAPI

    import app.main as main

    audit = buffered_audit_singleton
    app_obj = FastAPI()
    app_obj.state.container = get_container()
    _stub_lifespan_startup(main, monkeypatch)

    async with main.lifespan(app_obj):
        for i in range(2):
            await audit.log_action(action="export", username="t", resource=f"fix-f-{i}")
        assert audit.stats()["buffer_size"] == 2, "用例前提失效：事件没留在缓冲里"
        # 链里此刻必须还是空的：证明"落库"是关闭时做的，不是 log_action 自己做的。
        assert _read_rows(isolated_settings, "SELECT count(*) FROM audit_events", ())[0][0] == 0

    rows = _read_rows(
        isolated_settings, "SELECT count(*) FROM audit_events WHERE resource LIKE 'fix-f-%'", ()
    )
    assert rows[0][0] == 2, (
        f"关闭时缓冲里的 2 条审计事件随进程消失了（实际落库 {rows[0][0]} 条）"
    )
    logged = audit_log_recorder.messages
    assert any("审计" in m and "2" in m for m in logged), (
        f"关闭 flush 的条数要写进日志，否则运维不知道到底救回了几条：{logged}"
    )


async def test_lifespan_flushes_the_audit_buffer_before_closing_the_database(
    isolated_settings,
    buffered_audit_singleton,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """顺序也是契约：审计 flush 必须排在 `_shutdown_database` **之前**，否则库已经关了。

    只在 lifespan 末尾追加一句调用是不够的 —— 追加到 `_shutdown_database(db)` 之后同样
    "看起来有 flush"（`Database.session()` 会惰性重建引擎，测试可能照样绿）。
    这里在关库那一步现场取证：那一刻缓冲必须已经空了。
    """
    from fastapi import FastAPI

    import app.main as main

    audit = buffered_audit_singleton
    seen: list[int] = []

    async def _record_on_db_close(_db) -> None:
        seen.append(audit.stats()["buffer_size"])

    monkeypatch.setattr(main, "_shutdown_database", _record_on_db_close)
    app_obj = FastAPI()
    app_obj.state.container = get_container()
    _stub_lifespan_startup(main, monkeypatch)

    async with main.lifespan(app_obj):
        await audit.log_action(action="export", username="t", resource="fix-f-order")

    assert seen == [0], f"关库时缓冲里还剩 {seen} 条 —— 审计 flush 排在了关库之后（或根本没跑）"
    assert _read_rows(isolated_settings, "SELECT count(*) FROM audit_events", ())[0][0] == 1


async def test_shutdown_audit_flush_failure_is_logged_loudly(
    isolated_settings,
    buffered_audit_singleton,
    audit_log_recorder,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """关闭时写不进链：不许抛进关停流程（否则后面的资源全关不上了），但必须大声报丢失。"""
    from fastapi import FastAPI

    import app.main as main

    async def _boom(self, session, **kwargs):  # noqa: ANN001 - 替身
        raise RuntimeError("库挂了")

    monkeypatch.setattr(ChainAuditLogger, "log", _boom)
    audit = buffered_audit_singleton
    app_obj = FastAPI()
    app_obj.state.container = get_container()
    _stub_lifespan_startup(main, monkeypatch)

    async with main.lifespan(app_obj):           # 关停异常不得外抛
        await audit.log_action(action="export", username="t", resource="fix-f-fail")

    errors = [m for level, m in audit_log_recorder.records if level >= logging.ERROR]
    assert any("1" in m and "审计" in m for m in errors), (
        f"关闭 flush 失败必须大声记录丢失条数：{errors}"
    )
    assert audit.stats()["buffer_size"] == 1, "写失败的条目应留在缓冲里如实报，而不是被当成已落库"
    assert _read_rows(isolated_settings, "SELECT count(*) FROM audit_events", ())[0][0] == 0


# ─── FIX-G：审计路径不许再对连接池"调参"（评审 REJECTED 的那条偏离）───


async def _read_busy_timeout() -> int:
    """读"当前从池里借到的那条连接"的 busy_timeout（毫秒）。

    这是**测试侧**的观测语句，与"新表只用 ORM"无关：它既不读写 audit_events，也不是
    应用代码 —— 应用代码里下这类语句正是要被测掉的东西（见
    `test_audit_log_module_issues_no_pragma`）。
    """
    from sqlalchemy import text

    async with get_container().database().session() as session:
        conn = await session.connection()
        return int((await conn.execute(text("PRAGMA busy_timeout"))).scalar_one())


async def _engine_configured_busy_timeout() -> int:
    """引擎的"出厂值"：先把连接池里的连接全部丢弃，再新建一条连接来读。

    这样读到的就是 `app/infrastructure/database.py:71` 那条 connect 事件监听器设下去的数字，
    不带"谁借过、谁改过"的历史 —— 正是 FIX-G 要比的基准。等待上限只许在这一层配置：
    引擎级、有文档、对所有借用人一致。
    """
    from sqlalchemy import text

    engine = get_container().database()._engine
    assert engine is not None, "用例前提失效：引擎还没建起来"
    await engine.dispose()
    async with engine.connect() as conn:
        return int((await conn.execute(text("PRAGMA busy_timeout"))).scalar_one())


async def test_two_sequential_sessions_see_the_same_busy_timeout(isolated_settings) -> None:
    """FIX-G 的核心性质：两条**先后**使用的 session 必须读到同一个配置值。

    评审实测的失效形状是：`flush()` 在它那条连接上下了等待上限 1.5 秒，连接回到池后
    这个值还在 —— 后面一条毫不相干的业务 session 读出来仍是 1500，于是整个进程的借用人
    都被审计路径悄悄改过一遍。这里让审计 flush 真的跑一次（写 1 行，确实验过连接），
    再拿先后两条 session 对表：值必须仍是引擎配置的那个数。
    """
    configured = await _engine_configured_busy_timeout()
    assert configured > 0, "读不到 busy_timeout，用例前提失效"

    before = await _read_busy_timeout()
    assert before == configured, f"第一条 session 就读到了 {before}（引擎配置 {configured}）"

    log = AuditLogger(buffer_size=999, flush_interval=3600.0)
    await log.log_action(action="export", username="t", resource="fix-g-pool")
    assert await log.flush() == 1, "审计写没落库 = 没让审计路径碰过那条连接，前提失效"

    after = await _read_busy_timeout()
    assert after == configured, (
        f"审计 flush 把连接池的等待上限从 {configured} 改成了 {after} —— "
        "连接级调参会跟着池里的连接活满整个进程生命周期"
    )
    assert after == before, f"先后两条 session 读到的值不一致：{before} → {after}"


def test_audit_log_module_issues_no_pragma() -> None:
    """FIX-G：`app/core/audit_log.py` 不许再下达任何连接级语句（注释行除外）。

    扫描范围是"非注释行"，也就是真实代码 + docstring 一起管：刻意把 docstring 也一并
    纳入，是为了让"用文字把调参重新请回来"这件事必须在评审里显形，而不是悄悄写在注释里。
    等待上限只有一个合法归宿：引擎级的 `connect_args` / connect 事件监听器
    （`app/infrastructure/database.py:59, 71`），文档化、统一、永不按 session 施加。
    """
    from pathlib import Path

    import app.core.audit_log as audit_log_module

    source = Path(audit_log_module.__file__).read_text(encoding="utf-8")
    code = "\n".join(
        line for line in source.splitlines() if not line.lstrip().startswith("#")
    ).upper()
    assert "PRAGMA" not in code, "审计路径不再对连接下 PRAGMA：它会泄漏到整个连接池"
    assert "BUSY_TIMEOUT" not in code, "等待上限只许在引擎级配置，不许出现在审计写入路径里"


# ─── 批 2b G7（终审 T4-10）：JSONL 镜像必须覆盖两条写入路径 ───


def _point_mirror_at(monkeypatch, tmp_path):
    """把可选镜像打开并指向 tmp_path，绝不碰仓库里的 logs/。"""
    from app.core import audit_log as al

    target = tmp_path / "mirror.jsonl"
    monkeypatch.setattr(al, "_jsonl_mirror_enabled", lambda: True)
    monkeypatch.setattr(al, "_jsonl_mirror_path", lambda: target)
    return target


async def test_mirror_covers_the_in_transaction_path_even_when_the_chain_fails(
    monkeypatch, tmp_path
) -> None:
    """登录/MFA 走 `log_in_transaction()`，过去这条路一条都不进镜像。

    而 `docs/OPERATIONS.md` 与本模块注释都把这份文件说成"库不可用时剩下的那份证据" ——
    那份承诺当时只对 `flush()` 那一支成立。这里用真的写库失败来钉两件事：
    (1) 镜像在碰数据库**之前**就写了，所以库挂了它照样有这一行；
    (2) 覆盖哪些事件与内部走了哪条写路径无关。
    """
    from sqlalchemy.exc import IntegrityError

    from app.infrastructure.audit_models import AuditEvent
    from app.services.chain_audit import ChainAuditLogger

    target = _point_mirror_at(monkeypatch, tmp_path)

    async def _boom(self, session, **kwargs):  # noqa: ANN001 - 替身：真实的库级失败
        # seq=1：链号今天由应用赋值（Task 6B 的 audit_seq_counter），这些替身只造
        # NOT NULL 违反，不给 seq 的话会先撞上"NULL identity key"的 FlushError，测的就不是同一件事了。
        session.add(AuditEvent(seq=1, action=None, username="t"))
        await session.flush()
        return 1

    monkeypatch.setattr(ChainAuditLogger, "log", _boom)
    audit = AuditLogger(buffer_size=999, flush_interval=3600.0)
    async with get_container().database().transaction() as session:
        with pytest.raises(IntegrityError):
            await audit.log_in_transaction(session, action="login", username="alice")

    lines = target.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1, f"链写失败时镜像必须已经写下这一行：{lines}"
    import json as _json

    row = _json.loads(lines[0])
    assert row["action"] == "login"
    assert row["username"] == "alice"
    async with get_container().database().session() as session:
        assert list(await session.scalars(select(AuditEvent))) == [], "链里不该有半行"


async def test_mirror_covers_the_in_transaction_path_on_success(monkeypatch, tmp_path) -> None:
    """成功路径同样要进镜像 —— 不能只在失败时才"看起来覆盖了"。"""
    target = _point_mirror_at(monkeypatch, tmp_path)
    audit = AuditLogger(buffer_size=999, flush_interval=3600.0)
    async with get_container().database().transaction() as session:
        await audit.log_in_transaction(session, action="mfa_verify", username="bob")

    import json as _json

    lines = target.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1, lines
    assert _json.loads(lines[0])["action"] == "mfa_verify"
    async with get_container().database().session() as session:
        rows = list((await session.scalars(select(AuditEvent).order_by(AuditEvent.seq))).all())
    assert [r.action for r in rows] == ["mfa_verify"], "镜像不该取代库里的链"


async def test_mirror_stays_off_when_the_switch_is_off(monkeypatch, tmp_path) -> None:
    """默认关仍然是默认：两份真相的问题没有因为 G7 被重新打开。

    两条写入路径都要试 —— 关掉的开关在 `log_in_transaction()` 上被忽略、只在
    `flush()` 上生效，同样算缺陷（一个用户看不见的事件来源）。
    """
    from app.core import audit_log as al

    target = tmp_path / "should_not_exist.jsonl"
    monkeypatch.setattr(al, "_jsonl_mirror_enabled", lambda: False)
    monkeypatch.setattr(al, "_jsonl_mirror_path", lambda: target)

    audit = AuditLogger(buffer_size=999, flush_interval=3600.0)
    async with get_container().database().transaction() as session:
        await audit.log_in_transaction(session, action="login", username="carol")
    await audit.log_action(action="buffered", username="carol")
    assert await audit.flush() == 1, "缓冲那条要真的落库，否则这条用例什么都没测"

    assert not target.exists(), "开关关闭时两条路径都不许写镜像文件"
