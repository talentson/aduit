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

**2026-10-20 修复轮 1 加的第二道门槛（评审 Important #2）**：PG 目标库还必须**由迁移建到
head**。在此之前，`_pg_database()` 用的是 `env="test"` → `Database.init()` 直接按模型
`create_all`，而模型侧 `autoincrement=False` 本来就渲染不出 SERIAL —— 于是一张**从没跑过
迁移**的库也能让本文件 10 passed，而 `column_default IS NULL` / `pg_get_serial_sequence`
为 NULL 那两句读的是模型形状，不是 `2026_10_20_audit_seq_allocation` 里
`ALTER COLUMN seq DROP DEFAULT` 与 `DROP SEQUENCE IF EXISTS` 的结果（那两句因此
**没有任何一条用例能红**）。现在模块级 autouse 的 `_pg_target_at_head` 先跑
`alembic upgrade head`（断退出码）再把 `alembic_version` 与 `alembic heads` 比对，
不满足直接 **fail**（不是 skip），守卫自己另有两条能红的用例。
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
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.engine.url import make_url
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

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
REPO_ROOT = Path(__file__).resolve().parent.parent
# alembic 子进程会构造 Settings；给它一个占位值，免得它去写 data/.generated_admin_password
# （N57(b) 那条副作用）。tests/conftest.py 已经把 DEFAULT_ADMIN_PASSWORD 设进环境，
# 这里只是保证**单独跑本文件**时也不产生那次副作用。
_ADMIN_PASSWORD_PLACEHOLDER = "chain-concurrency-placeholder-not-a-credential"

# 守卫文案里必须出现的这一句：它说的是"这条用例证明的是迁移的结果，不是模型的结果"。
# 用例与文档都按这个常量核对，改措辞要连着改 N46/OPERATIONS 8.4b。
GUARD_REASON = "这条用例证明的是**迁移的结果**，不是模型的结果"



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


def _sqlite_url(tmp_path, name: str = "chain_concurrency.db") -> str:
    """本文件自己在 tmp 里建的一次性 SQLite 库地址。

    路径必须是**绝对 Windows 路径**：评审在这轮踩过坑 —— 写成 `/tmp/x.sqlite` 时驱动按
    当前盘解析，静默新建一个空库，于是 `alembic upgrade head` 在**另一个文件**上跑成功、
    用例读到的还是那个空库（假绿形状）。这里交给 pytest 的 tmp_path，不给相对路径机会。
    """
    return f"sqlite+aiosqlite:///{tmp_path / name}"


def _sqlite_database(tmp_path, name: str = "chain_concurrency.db") -> Database:
    """本文件自己的 SQLite 目标库（临时目录里一个全新文件）。

    为什么不复用 `isolated_settings` + 容器：那样这三条对照用例的引擎**取决于容器指向**，
    CI 的 PG job（`DATABASE_URL=postgresql+…`）会把它们变成"在 PG 上跑 SQLite 对照"而当场红。
    自己建 Database 之后，两侧对照用例都是"自带目标库、自带口令形状"，跑什么引擎与
    环境变量无关，也不可能有碰 `data/audit.db` 的余地。

    注意 `env="test"` 意味着 `Database.init()` 会 `create_all(checkfirst=True)`：
    **这正是"没跑过迁移的库"的形状**（模型侧 `autoincrement=False` 渲染不出 SERIAL，
    库里也不会有 `alembic_version`）。所以要先跑迁移的用例一律先 `_run_alembic(..., "upgrade", "head")`
    再建 Database，顺序反了就变成 N74 那一族（`table … already exists`）。
    """
    settings = Settings(
        _env_file=None,
        env="test",
        database_url=_sqlite_url(tmp_path, name),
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
        # env="test" 会让 Database.init() 走 create_all(checkfirst=True) —— 空库能起、已有表不动。
        # 这一句同时是评审 Important #2 的成因：**从没跑过迁移的库也能被这套用例跑绿**，
        # 所以本模块有一条 autouse 的 head 守卫（`_pg_target_at_head`）先把目标库钉到
        # `alembic heads`，见 GUARD_REASON 那段。
        env="test",
        database_url=url,
        secret_key=SECRET,
        llm_provider="mock",
        debug=False,
        db_pool_size=CONCURRENCY + 2,
        db_max_overflow=0,
        db_pool_timeout=60,
    )
    return Database(settings)


# ─── 迁移 head 守卫：链上取证必须先证明"迁移跑过了" ───


def _mask(url: str) -> str:
    """库地址可以进断言消息，里面的口令不行（异步 PG URL 带着明文口令）。"""
    try:
        return make_url(url).render_as_string(hide_password=True)
    except Exception as exc:  # noqa: BLE001 - 拼不出合法 URL 时整体省略，绝不漏口令
        print(f"（库地址无法安全展示，已整体省略：{type(exc).__name__}）")
        return "<redacted>"


def _tail(proc: subprocess.CompletedProcess[str], limit: int = 3) -> str:
    lines = [ln.strip() for ln in (proc.stdout + "\n" + proc.stderr).splitlines() if ln.strip()]
    return " | ".join(lines[-limit:]) if lines else "(无输出)"


def _run_alembic(url: str, *argv: str) -> subprocess.CompletedProcess[str]:
    """在子进程里跑 alembic，目标库**显式**钉成 url。

    为什么不 import alembic 在进程内跑：`env.py` 会读 `get_settings()`，而本文件正在给
    `Settings` 传 `_env_file=None` 的临时 URL —— 进程内跑要么污染 lru_cache 里的全局
    settings（那就是"把 .env 的开发库当测试库"的 N71 机制），要么得手工搭 alembic config。
    子进程 + 显式 `DATABASE_URL` 两样都不碰，还顺带把 alembic 的退出码变成可断言的东西
    （评审原话：OPERATIONS 8.4b 那句"用例要 head 形状"不能只是对运维的口头要求）。
    """
    env = dict(os.environ)
    env["DATABASE_URL"] = url
    if not env.get("DEFAULT_ADMIN_PASSWORD", "").strip():
        env["DEFAULT_ADMIN_PASSWORD"] = _ADMIN_PASSWORD_PLACEHOLDER
    return subprocess.run(  # noqa: S603 - 命令是自己拼的，唯一的外部输入是已被显式钉住的 url
        [sys.executable, "-X", "utf8", "-m", "alembic", *argv],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=600,
    )


def _alembic_head(url: str) -> str:
    """`alembic heads` 的**唯一** head；多 head 直接判红（那时本文件的判据不成立）。"""
    proc = _run_alembic(url, "heads")
    if proc.returncode != 0:
        raise AssertionError(f"`alembic heads` 跑不动（exit={proc.returncode}）：{_tail(proc)}")
    heads = [
        line.split()[0]
        for line in proc.stdout.splitlines()
        if line.strip().endswith("(head)") or "(head)" in line
    ]
    if len(heads) != 1:
        raise AssertionError(f"期望唯一 head，实测 {heads}：本文件的 head 判据在多头仓库不成立，先解分叉")
    return heads[0]


async def _read_alembic_version(url: str) -> list[str]:
    engine = create_async_engine(url)
    try:
        async with engine.connect() as conn:
            rows = (await conn.execute(text("select version_num from alembic_version"))).scalars().all()
    finally:
        await engine.dispose()
    return list(rows)


async def _assert_database_is_at_migration_head(url: str) -> str:
    """目标库必须**由迁移建到 head**：有且只有一行 `alembic_version` 且等于 `alembic heads`。

    为什么这条守卫必须存在（评审 Important #2，实测，不是推理）：
    `_pg_database()` 用 `env="test"`，`Database.init()` 直接按模型 `create_all`，而模型
    `autoincrement=False` 本来就渲染不出 SERIAL —— 于是在一个**从没跑过迁移**的 PG 库上，
    只给 `TEST_PG_DATABASE_URL` 就能 10 passed，其中
    `test_rolled_back_audit_write_does_not_stick_the_pg_sequence` 那两句库端取证
    （`column_default IS NULL`、`pg_get_serial_sequence` 为 NULL）读的是**模型形状**，
    不是迁移的结果。后果是 `2026_10_20_audit_seq_allocation` 里
    `ALTER COLUMN seq DROP DEFAULT` 与 `DROP SEQUENCE IF EXISTS` 那两句
    **没有任何一条用例能红**。这条守卫就是把那句口头要求变成断言。
    """
    head = _alembic_head(url)
    try:
        rows = await _read_alembic_version(url)
    except (OperationalError, ProgrammingError) as exc:
        raise AssertionError(
            f"{GUARD_REASON}：目标库 {_mask(url)} 里没有 alembic_version"
            f"（{type(exc).__name__}: {str(exc).splitlines()[0][:160]}）—— "
            "这张库是 create_all 出来的形状，不是迁移建出来的。"
            "请指向一个从零 createdb 的一次性库（命令见 docs/OPERATIONS.md 8.4b），"
            "或先跑 `DATABASE_URL=… python -X utf8 -m alembic upgrade head`。"
        ) from exc
    if len(rows) != 1:
        raise AssertionError(f"{GUARD_REASON}：alembic_version 里有 {len(rows)} 行（应为 1 行）：{rows}")
    if rows[0] != head:
        raise AssertionError(
            f"{GUARD_REASON}：目标库 {_mask(url)} stamp 在 {rows[0]!r}，"
            f"而 `alembic heads` 是 {head!r} —— 不在 head 上时，链上取证"
            "（seq 无库端默认值、无序列）只能算模型形状，不算迁移结果。"
        )
    return head


@pytest.fixture(scope="module", autouse=True)
def _pg_target_at_head():
    """本模块跑任何一条用例之前，先把 PG 目标库钉到迁移 head（不满足就 **fail**，不是 skip）。

    两件事一起做：`alembic upgrade head`（检查退出码）+ 读回 `alembic_version` 与
    `alembic heads` 比对。评审实测过的那条"从没跑过迁移的库上 10 passed"从这里开始红。

    没给 PG 目标时这里什么都不做（`needs_pg` 是 skipif，PG 用例根本不会 setup）；
    SQLite 对照用例照跑，它们各自在 tmp 里新建库。
    刻意写成**同步** fixture + `asyncio.run`：本仓 pytest-asyncio 0.26 的配置是
    `asyncio_default_test_loop_scope=function`，module 作用域的 async fixture 与它不匹配。
    """
    url = _pg_url()
    if url is None:
        yield None
        return
    proc = _run_alembic(url, "upgrade", "head")
    assert proc.returncode == 0, (
        f"{GUARD_REASON}：目标库 {_mask(url)} 连 `alembic upgrade head` 都跑不动"
        f"（exit={proc.returncode}）。最常见的原因是这张库里已经有 create_all 建出来的表"
        "而 alembic_version 又不在 head 上（N74 那一族：table … already exists）—— "
        f"换一个从零 createdb 的一次性库。\n输出尾部：{_tail(proc, 6)}"
    )
    yield asyncio.run(_assert_database_is_at_migration_head(url))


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


# ─── 守卫自己必须能红（评审 Important #2 第 2 条）───


async def test_migration_head_guard_rejects_a_create_all_database(tmp_path) -> None:
    """`create_all` 出来、没 stamp 的库，守卫必须拦得住 —— 而且拦的是形状不是环境。

    这就是评审那一测的常驻版：他只给了 `TEST_PG_DATABASE_URL` 指着一张**从没跑过迁移**的库，
    本文件就 10 passed。同样的库形状在 SQLite 上随手就能造出来（`env="test"` 的
    `Database.init()` 就是那条路），所以这条守卫用例**不需要 PG 也能红**，进得了默认套件。
    断言取两段：

      * 反例：create_all 出来的库 → 必须 AssertionError，且文案点名 `alembic_version`
        与"迁移的结果"（文案不达标等于没说清这条用例证的是什么）；
      * 正例：同一 tmp 目录里另一张**先跑过 `upgrade head`** 的库 → 必须给出 head。
        没有这一半，"守卫"就退化成"永远红"，那不是防线是噪声。
    """
    created_only = _sqlite_database(tmp_path, name="create_all_only.db")
    await created_only.init()  # 只按模型建表：这张库里永远不会出现 alembic_version
    await created_only.close()
    created_url = _sqlite_url(tmp_path, "create_all_only.db")

    with pytest.raises(AssertionError) as excinfo:
        await _assert_database_is_at_migration_head(created_url)
    message = str(excinfo.value)
    assert "alembic_version" in message, message
    assert GUARD_REASON in message, message

    migrated_url = _sqlite_url(tmp_path, "migrated_ok.db")
    proc = _run_alembic(migrated_url, "upgrade", "head")
    assert proc.returncode == 0, _tail(proc, 6)
    head = await _assert_database_is_at_migration_head(migrated_url)
    assert head == _alembic_head(migrated_url), (head, _alembic_head(migrated_url))


@needs_pg
async def test_migration_head_guard_rejects_an_unstamped_pg_database() -> None:
    """同一条守卫在 **PG** 上也拦得住：把 `alembic_version` 摘掉 → 红；补回 stamp → 绿。

    为什么不只测 SQLite 那一半：被证伪的性质是"PG 上的库端默认值/序列是迁移摘掉的"，
    守卫必须能在它要保护的那个引擎上红。做法上刻意只 drop `alembic_version` 这一张记账表
    —— 那正是"库是 create_all 出来的、没 stamp"在 PG 上唯一可见的痕迹；
    `finally` 里用 `alembic stamp head` 复位，后面每条 PG 用例依赖的还是 head 形状。
    """
    url = _pg_url()
    assert url is not None
    head_before = await _assert_database_is_at_migration_head(url)

    engine = create_async_engine(url)
    try:
        async with engine.begin() as conn:
            await conn.execute(text("drop table alembic_version"))
        with pytest.raises(AssertionError) as excinfo:
            await _assert_database_is_at_migration_head(url)
        assert GUARD_REASON in str(excinfo.value), str(excinfo.value)
    finally:
        await engine.dispose()
        proc = _run_alembic(url, "stamp", "head")
        assert proc.returncode == 0, _tail(proc, 6)

    assert await _assert_database_is_at_migration_head(url) == head_before


# ─── 评审补出来的两个数字 → 常驻用例（评审 Important #2 第 3 条）───


async def _run_reseed_probe(url: str, db_factory) -> dict[str, object]:
    """写 3 行 → `downgrade -1` → `upgrade head` → 计数器读回几个、下一号是几、链还好不好。

    迁移的播种语句是 `INSERT … SELECT 'audit_events', COALESCE(MAX(seq), 0) FROM audit_events`，
    所以**有数据的链**上降级再升回来，计数器应当落在 `MAX(seq)` 而不是 0：
    期望 `(counter, next, seqs, ok) == (3, 4, [1, 2, 3], True)`。
    这两个数字（3 与 4）此前只活在评审报告的散文里，而本任务丢过东西的那一族正是
    "报告了但没登记"，所以转成用例而不是抄进文档。
    """
    log = ChainAuditLogger(secret=SECRET)
    db = db_factory()
    try:
        await _wipe(db)
        async with db.transaction() as session:
            for i in range(3):
                await log.log(session, action=f"reseed_{i}", username="u")
    finally:
        await db.close()

    assert _run_alembic(url, "downgrade", "-1").returncode == 0, "downgrade -1 就跑不动"
    assert _run_alembic(url, "upgrade", "head").returncode == 0, "upgrade head 就跑不动"

    db = db_factory()
    try:
        async with db.session() as session:
            counter = (
                await session.execute(
                    text("select value from audit_seq_counter where name = 'audit_events'")
                )
            ).scalar()
        # 顺序在这一版调过（2026-10-24 D1 守卫落地时撞出来的）：**先验链，再取号**。
        # 原来先 `next_event_seq()` 会真的把水位推到 4，而表里只有 3 行 —— 于是
        # `verify_chain` 的新判据报 `tail_below_counter`，测的就不是"迁移之后链好不好"，
        # 而是"探针自己消耗过一个号之后链好不好"。四个断言值一个没动（3/4/[1,2,3]/True），
        # 只是把它本来要量的那个状态搬到扰动之前去读。
        async with db.session() as session:
            seqs, report = await _read_chain(session)
        async with db.transaction() as session:
            nxt = await next_event_seq(session)
    finally:
        await db.close()
    return {
        "counter": int(counter or -1),
        "next": nxt,
        "seqs": seqs,
        "ok": report["ok"],
        "reason": report["reason"],
    }


async def test_counter_reseeds_from_max_seq_after_downgrade_and_upgrade_on_sqlite(tmp_path) -> None:
    """SQLite：先 `upgrade head` 建库（顺序要紧，反过来就是 N74 的 already exists），再走探针。"""
    url = _sqlite_url(tmp_path, "chain_reseed.db")
    proc = _run_alembic(url, "upgrade", "head")
    assert proc.returncode == 0, _tail(proc, 6)
    result = await _run_reseed_probe(url, lambda: _sqlite_database(tmp_path, "chain_reseed.db"))
    assert result == {
        "counter": 3,
        "next": 4,
        "seqs": [1, 2, 3],
        "ok": True,
        "reason": None,
    }, result


@needs_pg
async def test_counter_reseeds_from_max_seq_after_downgrade_and_upgrade_on_pg() -> None:
    """PG：同一条探针（评审在真库上补的就是这两个数字，这里把它钉成用例）。

    与 SQLite 那条的差别只在目标库：这里的库由模块级 `_pg_target_at_head` 保证在 head 上，
    探针中途 `downgrade -1 → upgrade head` 之后仍回到 head，后面的用例不受影响
    （每条 PG 用例开头都有 `_wipe`）。
    """
    url = _pg_url()
    assert url is not None
    result = await _run_reseed_probe(url, _pg_database)
    assert result == {
        "counter": 3,
        "next": 4,
        "seqs": [1, 2, 3],
        "ok": True,
        "reason": None,
    }, result


async def _run_counter_loss_probe(db: Database) -> dict[str, object]:
    """链上有数据时把 `audit_seq_counter` 那一行删掉 —— 分配器补行的行为是什么。

    `next_event_seq()` 的第 2 步是 `INSERT … ON CONFLICT DO NOTHING` 补一行 `value=0`，
    于是下一次取号是 **1**，而 1 号早被链上的第一行占着。两件事都要钉住：

      * 号确实从 1 重新开始（**与迁移按 `MAX(seq)` 播种不一致** —— 这是分配器与迁移的
        真实分歧，不写成"哪都一样"）；
      * 紧接着的审计写**响亮失败**（`IntegrityError`，duplicate key），不会静默造出
        一个重复号或半个洞；库里已有的 `[1, 2]` 一字未动，链仍验得过。
    """
    log = ChainAuditLogger(secret=SECRET)
    await _wipe(db)  # PG 那条走的是模块共用的一次性库，不清链就拿到别的用例留下的行（实测踩过）
    async with db.transaction() as session:
        for i in range(2):
            await log.log(session, action=f"kept_{i}", username="u")
    async with db.transaction() as session:
        await session.execute(text("delete from audit_seq_counter"))

    async with db.session() as session:
        reassigned = await next_event_seq(session)
        await session.rollback()  # 不把补出来的那一行留在库里，下一步要测的是"写"

    error: str | None = None
    async with db.session() as session:
        try:
            await log.log(session, action="after-counter-loss", username="u")
            await session.commit()
        except IntegrityError as exc:
            await session.rollback()
            error = f"{type(exc).__module__}.{type(exc).__name__}"

    async with db.session() as session:
        seqs, report = await _read_chain(session)
    return {"reassigned": reassigned, "error": error, "seqs": seqs, "ok": report["ok"]}


async def test_losing_the_counter_row_on_a_populated_chain_is_a_loud_failure_on_sqlite(
    tmp_path,
) -> None:
    """SQLite：计数器行丢了 → 补出来的行从 1 开始 → 下一条审计写撞 PK（不是静默）。"""
    db = _sqlite_database(tmp_path, name="counter_lost.db")
    try:
        result = await _run_counter_loss_probe(db)
    finally:
        await db.close()
    assert result["reassigned"] == 1, result
    assert result["error"] == "sqlalchemy.exc.IntegrityError", result
    assert result["seqs"] == [1, 2], result
    assert result["ok"] is True, result


@needs_pg
async def test_losing_the_counter_row_on_a_populated_chain_is_a_loud_failure_on_pg() -> None:
    """PG：同一支探针（评审原话"响亮失败，但和迁移按 MAX(seq) 播种不一致"）。

    恢复办法见 docs/OPERATIONS.md 的链运维段：要么 `downgrade -1 → upgrade head`
    （就是上面那条 reseed 用例走的路），要么在持锁的空档里按
    `COALESCE(MAX(seq),0)` 把水位补回一行。绝不允许手填一个比 `MAX(seq)` 小的数 ——
    那正好把这里测的撞号事故变成生产事故。
    """
    db = _pg_database()
    try:
        result = await _run_counter_loss_probe(db)
    finally:
        await db.close()
    assert result["reassigned"] == 1, result
    assert result["error"] == "sqlalchemy.exc.IntegrityError", result
    assert result["seqs"] == [1, 2], result
    assert result["ok"] is True, result
