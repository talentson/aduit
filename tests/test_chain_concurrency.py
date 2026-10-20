"""审计链在多连接/并发下的行为（Phase 2 Task 6B，docs/KNOWN_GAPS.md N46）。

为什么这个文件存在：Phase 1 的全部链上结论都是在 SQLite 上测的，PG 侧只有推理。
2026-10-20 Task 6A 在真 PostgreSQL 17.11 上第一次做了那个实验，结果是**更坏**：
一次性库里按 `[a1, a2, (a3 真回滚), a4]` 写四条，读回 `seqs = [1, 2, 4]`、
`verify_chain() → ok=False / broken_at=4 / reason=seq_gap`，而且 logger 自己就报了
`本行 seq=4 的前一行 seq=3 不在库里，prev_hash 只能记空串` —— 空串一旦提交，这段链
**永远**验不回来（除非法庭级伪造）。原因有两条，各自独立：

1. `audit_events.seq` 在 PG 上是 **SERIAL**（`alembic check` 的原话：
   `Detected sequence named 'audit_events_seq_seq' as owned by integer column
   'audit_events(seq)', assuming SERIAL`），而 SERIAL 发出的号**不随事务回滚回收**
   → 一次回滚就留下一个不是删除造成的空洞，而 `verify_chain` 见洞即报断（FIX-C 的规则）。
2. `chain_audit._write_lock()` 只是**进程内、按事件循环分桶**的 asyncio.Lock，
   多连接/多 worker 下不管用；PG 的 READ COMMITTED 又读不到尚未提交的 `seq-1`，
   于是并发写会把 `prev_hash` 写成空串（不是假告警，是写坏）。

本文件钉住修法之后的两条性质，**PG 与 SQLite 两侧各有用例**：

* 回滚掉的审计写**不吃号** → 链上不留洞（PG 侧改号由 `audit_seq_counter` 在同一事务里
  `UPDATE … RETURNING` 分配；SQLite 侧原来是 `sqlite_autoincrement` 的事务性计数器，
  改后同样由行内计数器分配，回滚一起退回）。
* 8 路并发写完之后 `verify_chain()` 必须 `ok=True / total=8`、seq 连续、每行 prev_hash
  接得上（PG 侧靠 `pg_advisory_xact_lock`：在读 `prev_hash` 之前拿到、覆盖到 INSERT 完成）。

PG 专属用例只在给了 PG 目标库时跑（见 `_pg_url()`），SQLite 上跳过 —— 跳过的理由与
"SQLite 侧已被哪条用例覆盖"写在 `needs_pg` 的 reason 里，不在这里重复。

目标库：**只允许一次性库**。用例会把 `audit_events`（以及有 `audit_seq_counter` 时连它
一起）清空后重写，所以 `TEST_PG_DATABASE_URL` 指向的库必须是可丢弃的，绝不要指向
`data/audit.db` 或任何有真实留痕的库（本仓的 dev 库 md5 门禁见 docs/KNOWN_GAPS.md N71）。
两侧用例**都自带目标库**（`_pg_database()` / `_sqlite_database(tmp_path)`），不读容器：
容器今天指向哪一边，取决于谁来跑套件、CI 的 job 是哪一种，把这层不确定性引进来就会出现
"在 CI 的 PG job 上跑 SQLite 对照用例"这种当场红的形状。
另：brief Step 3 给的 `_is_pg()` 片段是 `get_settings(_env_file=None)`，实测
`TypeError: get_settings() got an unexpected keyword argument '_env_file'`
（`app/core/config.py:627` 是 `@lru_cache` 包住的零参函数，构造参数透传到不到里面那层
`Settings()`）—— 本文件不需要这个判断，所以那段替代品也没留。
"""

from __future__ import annotations

import asyncio
import os

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.infrastructure.audit_models import AuditEvent
from app.infrastructure.database import Base, Database
from app.services.chain_audit import (
    CHAIN_ADVISORY_LOCK_KEY,
    REASON_CHAIN_HEAD_NOT_FIRST,
    ChainAuditLogger,
    next_event_seq,
    verify_chain,
)

# 仓库的 pytest 配置是 asyncio_mode=auto，异步用例自动识别，不要再加 pytest.mark.asyncio。

SECRET = "chain-concurrency-secret-value-long-enough"
CONCURRENCY = 8


def _pg_url() -> str | None:
    """PG 目标库只从环境变量取，取不到就 None（用例随之跳过，绝不退回到开发库）。

    优先 `TEST_PG_DATABASE_URL`（一次性库）；其次允许 `DATABASE_URL` 本身就是 PG
    （CI 的 PG job 就是这种形状）。前缀必须是 `postgresql+asyncpg://` —— 与
    `app/core/config.py` 的白名单一致，写 `postgresql://` 会被 Settings 当场拒掉。
    """
    for env_name in ("TEST_PG_DATABASE_URL", "DATABASE_URL"):
        value = os.environ.get(env_name, "").strip()
        if value.startswith("postgresql+asyncpg://"):
            return value
    return None


def _sqlite_database(tmp_path) -> Database:
    """本文件自己的 SQLite 目标库（临时目录里一个全新文件）。

    为什么不复用 `isolated_settings` + 容器：那样这三条对照用例的引擎**取决于容器指向**，
    CI 的 PG job（`DATABASE_URL=postgresql+…`）会把它们变成"在 PG 上跑 SQLite 对照"而当场红。
    自己建 Database 之后，两侧对照用例都是"自带目标库、自带口令形状"，跑什么引擎与
    环境变量无关，也不可能有碰 `data/audit.db` 的余地。
    """
    settings = Settings(
        _env_file=None,
        env="test",
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'chain_concurrency.db'}",
        secret_key=SECRET,
        llm_provider="mock",
        debug=False,
    )
    return Database(settings)


needs_pg = pytest.mark.skipif(
    _pg_url() is None,
    reason=(
        "本条测的是 PG 的 SERIAL 不回收号 + 多连接下 prev_hash 读不到未提交的前驱，"
        "这两件事 SQLite 上都不存在，所以只能拿真 PG 验（缺 TEST_PG_DATABASE_URL 即跳过）。"
        "SQLite 侧的同性质由本文件的 test_rolled_back_audit_write_leaves_no_seq_gap_on_sqlite"
        "（同一支四步脚本）与 tests/test_audit_chain.py 的 "
        "::test_request_rollback_takes_the_audit_row_and_leaves_no_seq_gap、"
        "::test_deleting_the_newest_row_then_appending_is_a_detected_gap 守住；"
        "并发那侧由 ::test_concurrent_chain_writes_verify_ok_on_sqlite 守住。"
    ),
)


def _pg_database() -> Database:
    """一次性 PG 库上的 Database 实例（自己建，不走容器 —— 容器的 URL 可能是 SQLite）。

    pool_size=CONCURRENCY+2：8 路并发就是要 8 条**真实连接**，默认 5+2 会在拿连接时
    排队超时，那样测的是连接池不是链。
    """
    url = _pg_url()
    assert url is not None, "到这里就该被 needs_pg 跳过了"
    settings = Settings(
        _env_file=None,
        env="test",  # dev/test 走 create_all(checkfirst=True)：空库能起，已有表不动
        database_url=url,
        secret_key=SECRET,
        llm_provider="mock",
        debug=False,
        db_pool_size=CONCURRENCY + 2,
        db_max_overflow=0,
        db_pool_timeout=60,
    )
    return Database(settings)


async def _wipe(db: Database) -> None:
    """清链（以及链号分配器本身，若它已经在模型里）。

    `audit_seq_counter` 是链状态的一部分：只清 `audit_events` 而留着计数器，
    重长的链会从中间某个号开始，用例断言的 `[1, 2, 3]` 就成了假命题。
    用 `Base.metadata.tables` 查表而不是 import 类：本文件在实现之前要先跑出红。
    """
    async with db.transaction() as session:
        await session.execute(delete(AuditEvent))
        counter = Base.metadata.tables.get("audit_seq_counter")
        if counter is not None:
            await session.execute(delete(counter))


async def _read_chain(session: AsyncSession, secret: str = SECRET) -> tuple[list[int], dict[str, object]]:
    rows = (
        await session.scalars(select(AuditEvent).order_by(AuditEvent.seq.asc()))
    ).all()
    report = await verify_chain(session, secret=secret)
    return [row.seq for row in rows], report.to_dict()


# ─── 分配器本身：号是事务内取的，回滚就退回去 ───


async def _allocate_three_then_rollback_one(db: Database) -> tuple[list[int], int]:
    """连取三个号 → 第四个放在一个真回滚的事务里 → 第五个号是多少。

    期望 `(前三个, 第五个) == ([1, 2, 3], 4)`：那一次被回滚的 +1 必须一起退回去，
    否则链上就会出现 N46 说的"不是删除造成的空洞"。
    """
    got: list[int] = []
    async with db.transaction() as session:
        got.append(await next_event_seq(session))
        got.append(await next_event_seq(session))
        got.append(await next_event_seq(session))

    async with db.session() as session:
        burned = await next_event_seq(session)
        await session.rollback()
    # 被回滚的那一次确实把 4 号拿在手里过（否则"号回来了"就是空话）。
    assert burned == 4, f"回滚前拿到的号不是 4：{burned}"

    async with db.transaction() as session:
        after = await next_event_seq(session)
    return got, after


@needs_pg
async def test_next_event_seq_rollback_returns_the_number_on_pg() -> None:
    """PG 上 `UPDATE … RETURNING` 的 +1 跟着事务回滚 —— 这正是 SERIAL 做不到的那件事。"""
    db = _pg_database()
    try:
        await _wipe(db)
        got, after = await _allocate_three_then_rollback_one(db)
    finally:
        await db.close()

    assert got == [1, 2, 3], got
    assert after == 4, f"被回滚的那次分配把号吃掉了：下一个号是 {after}（应为 4）"


async def test_next_event_seq_rollback_returns_the_number_on_sqlite(tmp_path) -> None:
    """同一条分配语句在 SQLite 上必须给出同样的数字（两引擎共用一支脚本）。"""
    db = _sqlite_database(tmp_path)
    try:
        await _wipe(db)
        got, after = await _allocate_three_then_rollback_one(db)
    finally:
        await db.close()

    assert got == [1, 2, 3], got
    assert after == 4, f"被回滚的那次分配把号吃掉了：下一个号是 {after}（应为 4）"


async def test_next_event_seq_creates_its_own_counter_row(tmp_path) -> None:
    """计数器行不存在时自己补一行（`create_all` 建的新库没有迁移里那句 INSERT）。

    这一条刻意把 `next_event_seq()` 与迁移解耦：库里只有一张**空的** `audit_seq_counter`
    时也必须从 1 开始，而不是 `scalar_one()` 找不到行而炸。
    """
    db = _sqlite_database(tmp_path)
    try:
        await _wipe(db)
        async with db.transaction() as session:
            first = await next_event_seq(session)
            second = await next_event_seq(session)
            stored = (
                await session.execute(
                    text("select value from audit_seq_counter where name = 'audit_events'")
                )
            ).scalar()
    finally:
        await db.close()

    assert (first, second) == (1, 2), (first, second)
    assert int(stored) == 2, stored


# ─── N46 的核心判据：回滚掉的审计写不许在链上留洞 ───


@needs_pg
async def test_rolled_back_audit_write_leaves_no_seq_gap_on_pg() -> None:
    """写两条 → 第三条真实回滚 → 第四条落库，seq 必须正好是 [1, 2, 3] 且链验得过。

    改前必然红（6A 实测 `[1, 2, 4]` / `ok=False` / `seq_gap`）：PG 的 SERIAL 发出去的号
    不回来，回滚只是把行撤走、号留下了，于是 `verify_chain` 把一个不是删除造成的洞读成
    "尾部被删过" —— 永久假告警，真出篡改时也没有基线。
    改后：号由 `audit_seq_counter` 在同一事务里 `UPDATE … RETURNING` 分配，那一次 +1
    跟着事务一起回滚，号就回来了。
    """
    db = _pg_database()
    try:
        await _wipe(db)
        log = ChainAuditLogger(secret=SECRET)

        async with db.transaction() as session:
            await log.log(session, action="a1", username="u")
            await log.log(session, action="a2", username="u")

        # 第三条**真的**回滚：业务写完了，事务没提交。
        async with db.session() as session:
            await log.log(session, action="a3-rolled-back", username="u")
            await session.rollback()

        async with db.transaction() as session:
            await log.log(session, action="a4", username="u")

        async with db.session() as session:
            seqs, report = await _read_chain(session)
    finally:
        await db.close()

    assert seqs == [1, 2, 3], f"回滚消费掉了号，链上留下空洞：{seqs}"
    assert report["ok"] is True, report


@needs_pg
async def test_rolled_back_audit_write_does_not_stick_the_pg_sequence() -> None:
    """取证用：PG 上号到底是谁发的。

    分配走计数器时，`audit_events` 的序列（若还存在）不该被消费；这条把
    `pg_get_serial_sequence` 与 `last_value` 的真实值钉在测试里，
    这样"SERIAL 不回收"这件事不再是文档里的一句转述。
    """
    db = _pg_database()
    try:
        await _wipe(db)
        log = ChainAuditLogger(secret=SECRET)
        async with db.transaction() as session:
            await log.log(session, action="b1", username="u")
            await log.log(session, action="b2", username="u")
        async with db.session() as session:
            await log.log(session, action="b3-rolled-back", username="u")
            await session.rollback()
        async with db.transaction() as session:
            await log.log(session, action="b4", username="u")

        async with db.session() as session:
            seqs, report = await _read_chain(session)
            conn = await session.connection()
            seq_name = (
                await conn.exec_driver_sql(
                    "select pg_get_serial_sequence('audit_events', 'seq')"
                )
            ).scalar()
            default = (
                await conn.exec_driver_sql(
                    "select column_default from information_schema.columns "
                    "where table_name='audit_events' and column_name='seq'"
                )
            ).scalar()
    finally:
        await db.close()

    assert seqs == [1, 2, 3], f"回滚消费掉了号，链上留下空洞：{seqs}"
    assert report["ok"] is True, report
    # 应用赋值之后，seq 不该再带着 nextval 默认值（号由计数器发，与序列无关）。
    assert default is None, f"seq 仍带库端默认值 {default!r}（号还是库在发）"
    assert seq_name is None, f"seq 仍挂着序列 {seq_name!r}"


async def test_rolled_back_audit_write_leaves_no_seq_gap_on_sqlite(tmp_path) -> None:
    """同一支四步脚本在 SQLite 上必须同样成立（不得因为改到 PG 而把 SQLite 做差）。

    SQLite 侧这条不是"对照着好看"：改完之后两个引擎走的是**同一条**分配语句
    （`UPDATE … RETURNING`），所以它是新实现的主要回归防线，而不是旧行为的存档。
    `needs_pg` 的跳过理由指向的就是这里。
    """
    db = _sqlite_database(tmp_path)
    try:
        await _wipe(db)
        log = ChainAuditLogger(secret=SECRET)

        async with db.transaction() as session:
            await log.log(session, action="a1", username="u")
            await log.log(session, action="a2", username="u")

        async with db.session() as session:
            await log.log(session, action="a3-rolled-back", username="u")
            await session.rollback()

        async with db.transaction() as session:
            await log.log(session, action="a4", username="u")

        async with db.session() as session:
            seqs, report = await _read_chain(session)
    finally:
        await db.close()

    assert seqs == [1, 2, 3], f"SQLite 上回滚消费掉了号：{seqs}"
    assert report["ok"] is True, report


# ─── 并发写链：串行化必须由数据库负责，不能是进程内的 asyncio.Lock ───


async def _write_one(db: Database, index: int) -> int:
    """在**自己的事务/自己的连接**里写一条留痕（这正是进程内锁管不到的形状）。"""
    log = ChainAuditLogger(secret=SECRET)
    async with db.transaction() as session:
        return await log.log(session, action=f"concurrent_{index}", username="u")


@needs_pg
async def test_concurrent_chain_writes_verify_ok_on_pg() -> None:
    """8 路并发写链之后：total=8、seq 连续、每行 prev_hash 接得上、verify_chain 全绿。

    锁若拿错位置（在读 prev_hash 之后，或只盖住 INSERT 而没盖到提交），PG 上会出现两种
    坏形状之一：两个事务拿到同一个号（主键冲突），或者后一条读不到前一条而把
    `prev_hash` 写成空串 —— 后者当场看不出来，要等 verify_chain 全量重算才报
    `prev_hash_mismatch`，而且已经提交进库、不可恢复。
    """
    db = _pg_database()
    try:
        await _wipe(db)
        seqs_written = await asyncio.gather(*(_write_one(db, i) for i in range(CONCURRENCY)))
        async with db.session() as session:
            seqs, report = await _read_chain(session)
    finally:
        await db.close()

    assert sorted(seqs_written) == list(range(1, CONCURRENCY + 1)), seqs_written
    assert seqs == list(range(1, CONCURRENCY + 1)), f"链上不连续：{seqs}"
    assert report["ok"] is True, report
    assert report["total"] == CONCURRENCY, report


@needs_pg
async def test_advisory_xact_lock_covers_the_previous_row_read_on_pg() -> None:
    """锁的**范围**取证：holder 事务没提交时，第二条连接拿不到同一把 key。

    这条测的是"锁买的是哪一段"，而不是"链好不好看"：
      * `log()` 之后再从另一条连接 `pg_try_advisory_xact_lock(key)` → 必须 False，
        说明锁在写链那次事务里已经拿到、并且**盖到了 INSERT 之后**（否则这里会拿到 True，
        并发写就有机会把 `prev_hash` 写成空串 —— N46 的坏形状）；
      * `pg_locks` 里同时必须有 1 条 `locktype='advisory'` 且 `objsubid=1`
        （PG 把 64 位 key 拆成 `classid`/`objid`，`objsubid=1` 表示事务级、2 表示会话级；
        单 key 形式**不是** database-local，按 `database=` 过滤会一条都查不到
        —— 这个错法本任务踩过，改前输出在 task-6b-report.md 工作项 3）；
      * holder 提交之后两者翻回 True / 0：事务级锁随提交释放，不会跟着连接留在池里。

    顺带把一条不好听的实测结论钉在这里：**把这把锁换成 no-op，8 路并发仍然全绿**
    （`seqs=[1..8]`、`ok=True`），因为 `UPDATE audit_seq_counter … RETURNING` 的行锁
    本来就持有到提交、且正好排在"读 seq-1"之前。这把锁买的是"不变量写在明面上 +
    覆盖不走计数器的写链路径 + 范围可断言"，不是"目前唯一在起作用的那道闸"。
    详见 `chain_audit.acquire_chain_write_lock()` 的 docstring。
    """
    db = _pg_database()
    key = CHAIN_ADVISORY_LOCK_KEY
    # PG 在 pg_locks 里把单 key advisory 锁存成 classid=高32位 / objid=低32位 / objsubid=1(事务级)。
    probe = (
        f"select count(*) from pg_locks where locktype='advisory' "
        f"and objid=({key} & 4294967295)::int4 and objsubid=1"
    )
    try:
        await _wipe(db)
        log = ChainAuditLogger(secret=SECRET)
        async with db.session() as holder:
            async with holder.begin():
                written = await log.log(holder, action="lock-holder", username="u")
                async with db.session() as second:
                    got_while_held = await second.scalar(
                        text(f"select pg_try_advisory_xact_lock({key})")
                    )
                    held_rows = (await second.execute(text(probe))).scalar()
                    await second.commit()
                # 离开 begin() 即提交，锁应当随之释放。
                # 顺序要紧：先查 pg_locks 再 try-lock —— 反过来 `third` 自己就成了
                # pg_locks 里那条 advisory 记录的持有者，计数永远减不到 0（本任务踩过）。
            async with db.session() as third:
                rows_after_commit = (await third.execute(text(probe))).scalar()
                got_after_commit = await third.scalar(text(f"select pg_try_advisory_xact_lock({key})"))
                await third.commit()
    finally:
        await db.close()

    assert written == 1, written
    assert got_while_held is False, "holder 事务还开着，第二条连接竟然拿到了同一把锁"
    assert int(held_rows) == 1, f"pg_locks 里没有那条事务级 advisory 锁：{held_rows}"
    assert got_after_commit is True, "提交后锁没释放，它会跟着连接一直留在池里"
    assert int(rows_after_commit) == 0, rows_after_commit


@needs_pg
async def test_wiping_rows_but_keeping_the_counter_is_a_reportable_chain_head_on_pg() -> None:
    """整表删空但**留着**计数器 → 重长的链首行不是 1 → 必须报 `chain_head_not_first`。

    链头规则（批 1 F1.2 加在 SQLite 上）此前在 PG 上从没实测过：那里当时的证据是
    "SERIAL 清表后也不会归零"（改前实测 `[5,6,8]`、`[9,10,…]`）。改后分配器是
    `audit_seq_counter`，`DELETE FROM audit_events` 同样碰不到它，所以这条性质应当
    **换库不换形**成立 —— 这一条就是把它从推理变成数字。
    """
    db = _pg_database()
    try:
        await _wipe(db)
        log = ChainAuditLogger(secret=SECRET)
        async with db.transaction() as session:
            for i in range(2):
                await log.log(session, action=f"w{i}", username="u")
        async with db.transaction() as session:
            await session.execute(delete(AuditEvent))  # 只删行，不动分配器
        async with db.transaction() as session:
            await log.log(session, action="after-wipe", username="u")

        async with db.session() as session:
            seqs, report = await _read_chain(session)
    finally:
        await db.close()

    assert seqs == [3], f"删空后重长的首行应当是下一个号：{seqs}"
    assert report["ok"] is False, report
    assert report["reason"] == REASON_CHAIN_HEAD_NOT_FIRST, report
    assert report["broken_at"] == 3, report


async def test_concurrent_chain_writes_verify_ok_on_sqlite(tmp_path) -> None:
    """同一支 8 路并发脚本在 SQLite 上也要全绿（新分配器不能把 SQLite 做差）。

    要说清楚它**证明不了**什么：SQLite 是单写者库，并发写由库自己排成一条队，
    进程内的 asyncio.Lock 又替同一事件循环排了一次队，所以这里看不出 advisory lock
    的作用；它守的是"分配语句与两趟 flush 在 SQLite 上同样成立、且不比改前差"。
    数据库级串行化那一半只能由上面那条 PG 用例证明。
    """
    db = _sqlite_database(tmp_path)
    try:
        await _wipe(db)
        seqs_written = await asyncio.gather(*(_write_one(db, i) for i in range(CONCURRENCY)))
        async with db.session() as session:
            seqs, report = await _read_chain(session)
    finally:
        await db.close()

    assert sorted(seqs_written) == list(range(1, CONCURRENCY + 1)), seqs_written
    assert seqs == list(range(1, CONCURRENCY + 1)), f"链上不连续：{seqs}"
    assert report["ok"] is True, report
    assert report["total"] == CONCURRENCY, report
