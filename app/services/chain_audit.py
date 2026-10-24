"""防篡改审计链：SHA-256 + prev_hash + HMAC，链的是**已落库的行**（docs/KNOWN_GAPS.md P1-1）。

为什么又"写一套链"（R11）：`app/security/audit.py` 里那套实现（`AuditEvent.compute_hash`
/ `AuditLogger` / `verify_hash_chain`）链的是**内存中的事件列表**——进程一重启，被链的东西
就没了，哈希也就无从校验，证明不了任何事；它的 `AuditLogger.default()` 还直接用
`secret=""`，HMAC 形同虚设，`verify_hash_chain` 至今零调用点。本模块链的是数据库里按
`seq` 排序的行：只要库还在，任何人都能离线重算整条链。这才是政府审计场景要的"留痕不可
悄悄改"。两套链并存本身是债，已记进 docs/KNOWN_GAPS.md（Phase 3 归并或下线旧实现）。

三条设计约定（都有对应的回归测试，见 tests/test_audit_chain.py）：

1. **时间戳只在一个地方规范化**（`_ts_canonical`）。列类型是不带时区的 `DateTime`，
   写入侧拿到的是 tz-aware、从库里读回来是 naive，两个 `isoformat()` 不相等，
   哈希体只要混进这个差别就会把**每一条正常的链**判成篡改（Task 4 裁定的 R2）。
   存储继续用 UTC，规范化只服务于哈希。
2. **`prev_hash` 指向"`seq-1` 那一行"，不是"写入时读到的最后一行"**。后者在"提交发生在
   进程锁之外"时必然分叉：A 读 prev → A 插入(未提交) → 释放锁 → B 读到同一个 prev →
   两条链。按 seq 相对定位后，顺序由**取号的那一刻**决定；而"取号 → 读 `seq-1` → INSERT"
   这一段现在整体在同一个事务里、被同一把**数据库级**锁罩住（PG 是
   `pg_advisory_xact_lock`，见 `acquire_chain_write_lock()`；SQLite 是单写者库 + 引擎级
   `busy_timeout`），`_write_lock()` 只负责同批内的写入顺序（R4）。它按事件循环分桶、
   跨连接与跨进程都不管事，所以不能拿它当串行化 —— 这正是 N46 在 PG 上实测到的坏形状。
3. **`hash` 列 NOT NULL 但先落空串再回填**：brief 的实现是 `add → flush → 算 hash →
   flush`，第一趟 INSERT 时 `hash` 还是 None，NOT NULL 直接报
   `IntegrityError: NOT NULL constraint failed`（实测踩过）。列给 `default=""` 才能两趟
   flush；回填和插入在同一个事务里完成，落库后不存在空 hash 的行。
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import threading
import weakref
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.security import PURPOSE_AUDIT_CHAIN, derive_purpose_key
from app.infrastructure.audit_models import AuditEvent, AuditSeqCounter

logger = get_logger("audit.chain")

# 进程内串行：一批审计必须按同一顺序写入（R4）。锁**按事件循环分桶**——
# 3.12 的 asyncio.Lock 一旦被某条循环里发生过争用的 acquire/release 绑定，
# 换一条循环再争用就抛 `RuntimeError: ... is bound to a different event loop`
# （实测），而 pytest-asyncio 默认每条用例一个新循环。生产是 workers=1 单循环，
# 分桶不改变语义；多进程放开时必须换成数据库级建议锁（见 KNOWN_GAPS，
# PG 已有 pg_advisory_lock 先例，见 alembic/env.py）。
_LOCKS: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = (
    weakref.WeakKeyDictionary()
)
_LOCKS_GUARD = threading.Lock()


def _write_lock() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    with _LOCKS_GUARD:
        lock = _LOCKS.get(loop)
        if lock is None:
            lock = asyncio.Lock()
            _LOCKS[loop] = lock
        return lock


def _ts_canonical(ts: datetime | None) -> str:
    """时间戳唯一的哈希表示：丢掉时区信息，只留 naive UTC 的 isoformat。

    写入侧（tz-aware）与读回侧（naive）必须算出同一个串，否则校验必然全红（R2）。
    """
    if ts is None:
        return ""
    return ts.replace(tzinfo=None).isoformat() if ts.tzinfo else ts.isoformat()


def _hash_field(value: Any) -> str | None:
    """单个字段进哈希体的表示：`None` 保持 `None`（JSON `null`），其余一律字符串化。

    它取代了原来的 `_s()`（批 1 F2.1，连同 `_s` 一起删掉，不留一个"看着能用"的旧助手）。
    被替掉的原因是 `_s(None) == _s("")` —— 旧写法让"把一列改成 NULL"和"把一列改成空串"
    算出同一个摘要（终审 §F 第 6 条）。

    全函数的性质必须保住：校验器对任意脏数据（有人把 NOT NULL 列硬塞成 NULL、或读回来
    多了个时区）都要能给出"这一行断了"的结论，绝不能自己抛 —— 所以除 `None`/`str`/
    `datetime` 之外的东西仍然走 `str()`。
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        return _ts_canonical(value)
    return value if isinstance(value, str) else str(value)


def _row_hash(row: AuditEvent, secret: str) -> str:
    """一行的 HMAC 摘要。

    **字段集合是这条链的契约**（顺序与数量都算）：`seq, ts, action, user_id, username,
    resource, path, method, status_code, payload_json, prev_hash` —— 少一个字段就有
    一列不受保护，多一个字段就等于换了一次编码。要动它必须连带一次全量重签与版本化
    哈希（见 docs/KNOWN_GAPS.md N49 的同源讨论）。

    编码用 **JSON 数组 + 紧凑分隔符**（批 1 F2.1）而不是竖线拼接：`"|".join` 的 body 对
    "值里带分隔符"是歧义的，`username="a|b", resource="c"` 与 `username="a",
    resource="b|c"` 拼出**同一个串**（实测同一个摘要 `eb373bae…`），也就是"不改摘要地
    搬内容"在防篡改原语内部就能做到；JSON 会把引号转义、把边界结构化，同时 `null` 与
    `""` 也不再同形（`_hash_field`）。回归见
    `tests/test_audit_chain.py::test_row_hash_body_is_unambiguous` 与
    `::test_rewritten_field_still_verifies_and_a_swap_does_not`。

    **现在换编码是免费的，以后不是**：`audit_events` 还没上线（迁移
    `2026_10_18_audit_events_chain` 未随任何发布版本出去，库里现存的都是本机测试写的行），
    所以这次改摘要格式不改变**任何已有已存行的含义**。一旦上线，行里的 `hash` 就是按旧
    body 算出来的，换编码 = 把整条历史链判成 `hash_mismatch` 且无法自证 —— 那时只能加
    `hash_version` 列并保留旧算法做迁移期双算，属另一笔账。
    """
    body = json.dumps(
        [
            _hash_field(row.seq), _hash_field(row.ts), _hash_field(row.action),
            _hash_field(row.user_id), _hash_field(row.username), _hash_field(row.resource),
            _hash_field(row.path), _hash_field(row.method), _hash_field(row.status_code),
            _hash_field(row.payload_json), _hash_field(row.prev_hash),
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hmac.new(secret.encode(), body.encode("utf-8"), hashlib.sha256).hexdigest()


def _col_width(name: str) -> int:
    """从模型列定义取宽度，避免这里的常量与 schema 各写一份、改一漏一。"""
    length = getattr(AuditEvent.__table__.columns[name].type, "length", None)
    return length if isinstance(length, int) and length > 0 else 0


_CLIP_WIDTHS: dict[str, int] = {
    name: _col_width(name)
    for name in ("action", "user_id", "username", "resource", "path", "method")
}


def _clip(value: str | None, field: str) -> str | None:
    """定长列超长就截断并留警告。

    为什么不在这里报错：审计行的价值在于"留下了痕迹"。SQLite 会静默截断、
    PostgreSQL 会直接 raise 让整条审计写入失败（评审对 Task 3 的同类问题见 FIX-6），
    两种结果都比"少几位字符的字段"糟。变长的 payload 走 payload_json（Text），不截断。
    """
    if value is None:
        return None
    width = _CLIP_WIDTHS.get(field, 0)
    if width <= 0 or len(value) <= width:
        return value
    logger.warning("审计字段 %s 超长（%d>%d），已截断入库", field, len(value), width)
    return value[:width]


# `ChainReport.reason` 的取值（只用于把断链的原因说清楚，不改变 ok 的含义）。
REASON_SEQ_GAP = "seq_gap"                        # seq 不连续：有行被删掉后又被续写
REASON_PREV_MISMATCH = "prev_hash_mismatch"       # prev_hash 接不上（含被截头）
REASON_HASH_MISMATCH = "hash_mismatch"            # 这一行的 HMAC 与内容不符
REASON_SUSPECTED_KEY_CHANGE = "suspected_key_change"  # 每行 HMAC 都不符而链是连续的
REASON_CHAIN_HEAD_NOT_FIRST = "chain_head_not_first"  # 链头的 seq 不是 1（整表被删空过）
REASON_TAIL_BELOW_COUNTER = "tail_below_counter"  # 分配器水位比链尾高：尾部有行被删掉了


@dataclass(frozen=True)
class ChainReport:
    """一次全量重算的结论。

    三个字状各有分工，混起来就会造假（修复轮 FIX-B）：

      - `ok`：**只表示"没有发现被破坏的痕迹"**。它不等于"这份轨迹可用"。
      - `total`：验了多少行。
      - `empty`（由 `total` 派生，不是构造参数 —— 省得有人传错）：整张表一行都没有。
        "留痕被删空"是破坏力最大的篡改，而它在 `audit_events` 里和"刚装好、还没写过
        审计"长得一模一样；把 `total=0` 印成"链完整"等于让这种破坏把门禁点成绿灯。
        所以这里把它单独成态，由 CLI / `POST /audit-events/verify` 的消费方按
        **非绿**处理（CLI 默认非零退出，只有显式 `--allow-empty` 才放行）。

    为什么不顺手把 `ok` 在空表时翻成 False：`ok=False` 在别处意味着"验出了断点"，
    而空表**什么都没验出来**——把"没有证据"和"有罪证据"塞进同一个布尔，运维读不出
    区别，`broken_at` 也无处可指。诚实的做法是多给一个状态，而不是改老状态的含义。

    `reason` 是断链那一态的细分（`seq_gap` / `prev_hash_mismatch` / `hash_mismatch` /
    `suspected_key_change`），只用于把话说明白，不改变 `ok`。
    """

    ok: bool
    broken_at: int | None
    total: int
    reason: str | None = None

    @property
    def empty(self) -> bool:
        """没有任何可校验的留痕（与"链完整"是两件事）。"""
        return self.total == 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "broken_at": self.broken_at,
            "total": self.total,
            "empty": self.empty,
            "reason": self.reason,
        }


def resolve_secret(secret: str | None = None) -> str:
    """链用的密钥 = 母密钥按 `PURPOSE_AUDIT_CHAIN` **派生**出来的那把（不是母密钥本身）。

    为什么必须派生（D1 复审实测到的耦合）：改之前这里直接返回 `settings.secret_key`，
    而那同一个值又签 JWT（HS256）、又是 Fernet 的派生种子 —— 于是泄漏 JWT 签名密钥就等于
    "能重签整条审计链 + 能解出所有人存库的 TOTP 种子"。域分离之后，任何一条子密钥泄漏
    都只放开它自己那一件事。母密钥的可读性仍然要紧（`data/.secret_key` 的 ACL 那条账没消），
    消掉的是"一次泄漏三种能力"。

    空密钥一律拒绝（R9）——`secret=""` 正是 app/security/audit.py 那条链形同虚设的原因。
    本函数**绝不打印密钥**（母密钥或子密钥都不打印）。

    这次改动等价于"换了签名密钥"，所以已存行会全行 `suspected_key_change`。本机实测过人群：
    三个带 `audit_events` 表的库（`data/audit.db` + `backups/` 两个恢复点）**都是 0 行**，
    184MB 的 5 月备份根本没有这张表 ⇒ 今天不使任何已存行失效。已经在跑的实例如果链上有行，
    需要一次整链重签 —— 那属 N49（`hash_version` / 密钥指纹）那笔账，不在本次范围。
    """
    resolved = (get_settings().secret_key if secret is None else secret) or ""
    if not resolved.strip():
        raise ValueError("审计链密钥不能为空，否则 HMAC 形同虚设")
    return derive_purpose_key(resolved, PURPOSE_AUDIT_CHAIN)


class UnsupportedDatabaseDialect(RuntimeError):
    """链号分配器认识的方言之外的情况。**响亮地失败**，不静默退回自增。

    退回库端自增就是把 N46 的账原样留着（PG 上回滚吃号 → 永久假告警），
    所以这里宁可报错。config.py 的白名单只放 `sqlite+aiosqlite:///` 与
    `postgresql+asyncpg://` 两种前缀，本异常在今天的部署形状里不可达。
    """


# `audit_seq_counter.name` 的取值：今天只有一个分配器，就是审计链本身。
COUNTER_NAME_AUDIT_EVENTS = "audit_events"

# PG 上把"取号 + 读 prev_hash + INSERT"这一对动作钉在数据库级的串行化里。
# key **刻意与 `alembic/env.py:79` 的 48271953 不同**，三条理由：
#   1. 两把锁保护的是不同的不变量：那把排的是"同一批 DDL 不许被两个容器并发执行"，
#      这把排的是"链上相邻两行的写入顺序"；混用同一个 key 会把每一次审计写和每一次
#      迁移串行绑在一起（迁移期间正在跑 `alembic upgrade` 时，热审计写会把 DDL 排在
#      自己后面，反之亦然 —— 迁移可能持续数十秒，审计写在每个请求上）。
#   2. 那把是**会话级** `pg_advisory_lock` + 显式 unlock（env.py:81,94 成对），本把必须是
#      **事务级** `pg_advisory_xact_lock`：事务级在提交/回滚时自动释放，正好覆盖到
#      INSERT 完成，也不会因为异常路径漏 unlock 而在连接归还池后继续被别的事务持有。
#   3. 会话级锁跨事务，事务级锁不跨事务 —— 这两个语义不能共用一个标识符，否则任何人
#      读到一个 key 就以为读到了另一处的锁行为。
CHAIN_ADVISORY_LOCK_KEY = 72631549


def _dialect_name(session: AsyncSession) -> str:
    return str(session.get_bind().dialect.name)


async def acquire_chain_write_lock(session: AsyncSession) -> None:
    """拿到"写链"的数据库级串行化；PG 之外没有这条原语，见 docstring 里的方言分支。

    **必须在读 `prev_hash` 之前调用**，并且要盖到 INSERT 完成。`pg_advisory_xact_lock`
    是事务级的：拿到之后直到本事务结束都不会有第二个事务拿到它，于是
      * 取号（`UPDATE … RETURNING`）
      * 读 `seq-1` 那一行的 hash
      * 本行的 INSERT
    三步之间不可能被另一个写链的事务插进来 —— 而这正是 N46 记的那个坏形状：PG 的
    READ COMMITTED 读不到尚未提交的前驱，`prev_hash` 会被写成空串并提交，那段链从此
    永远验不过（`verify_chain` 报 `prev_hash_mismatch`，只有伪造才能"修好"）。
    SQLite 侧这条是 no-op：单写者库由引擎的写锁 + `busy_timeout` 串行化
    （`app/infrastructure/database.py:52-82` 注册的 PRAGMA，`busy_timeout=30000`），
    且本函数的 no-op 不是推理 —— `_write_lock()` 之外还有
    `tests/test_chain_concurrency.py::test_concurrent_chain_writes_verify_ok_on_sqlite`
    在跑同支 8 路并发脚本。

    **这把锁在今天的代码形状下不是唯一的串行化来源，这是实测出来的**（一次性 PG 库
    `audit_6b_mig`，8 路 `asyncio.gather`，每路自己的事务与连接）：把它换成 no-op 之后
    仍然得到 `seqs=[1..8]`、`verify_chain ok=True`。原因是第 2 步那条
    `UPDATE audit_seq_counter … RETURNING` 会在计数器行上持有**行锁直到提交**，
    而它正好排在"读 `seq-1` 与 INSERT"之前 —— 于是它顺带把整段也串行了。
    那为什么还要留这把 advisory lock：
      1. 不变量要**写在一句一眼能读懂的话里**，而不是藏在"UPDATE 恰好先于 SELECT 执行、
         且 RETURNING 的行锁语义不变、且没人把计数器改成别的形状"这三层巧合里；
      2. 它保护的是**不走计数器的写链路径**（DBA 手工补行、将来任何直接 INSERT
         `audit_events` 的代码），行锁对后者一文不值；
      3. 范围可测：holder 事务未提交时第二条连接 `pg_try_advisory_xact_lock(key)` 返回
         `False`、`pg_locks` 里有 1 条 `locktype='advisory' … objsubid=1`（事务级），
         提交后两者翻回 `True` / 0 —— 由
         `tests/test_chain_concurrency.py::test_advisory_xact_lock_covers_the_previous_row_read_on_pg`
         钉住。行锁没有这种"范围可断言"的性质。
    """
    if _dialect_name(session) == "postgresql":
        # key 是模块常量、不是拼接进来的外部输入，所以照 `alembic/env.py:81` 的写法
        # 直接内联字面量（绑成参数会让 PG 去重载决议里猜 int4/int8）。
        await session.execute(text(f"SELECT pg_advisory_xact_lock({CHAIN_ADVISORY_LOCK_KEY})"))


async def next_event_seq(session: AsyncSession) -> int:
    """在**当前事务内**取下一个链号；事务回滚则这次 +1 一起退回去。

    这是 N46 的修法本体。为什么不能靠库端自增：
      * PG 上是 SERIAL（`alembic check` 实测点名 `audit_events_seq_seq`），
        号发出去就不回来 —— 一次回滚留一个"不是删除造成"的空洞，而
        `verify_chain` 见洞即报断（FIX-C 的规则），于是变成**永久假告警**；
        6A 与本报告都实测过（`seqs=[1,2,4]`；清表后重长仍从旧水位继续，`[5,6,8]`）。
      * SQLite 的 `sqlite_sequence` 是事务性的，回滚会把号退回去 —— 那条性质由
        `tests/test_chain_concurrency.py::test_rolled_back_audit_write_leaves_no_seq_gap_on_sqlite`
        与 `tests/test_audit_chain.py::test_request_rollback_takes_the_audit_row_and_leaves_no_seq_gap`
        守着。但"只在 SQLite 上成立"正是本任务要消掉的东西：两个引擎现在走**同一条**
        分配语句，性质不再依赖方言内部实现。

    顺序是有意义的，别重排：
      1. `acquire_chain_write_lock()` —— PG 上先拿锁，后面的"补行 + 取号"才是一整段；
      2. `INSERT … ON CONFLICT DO NOTHING` —— 计数器行可能不存在（`create_all` 建出来的
         新库、以及只 drop 过表的老库），补一行比假设迁移跑过更诚实；
      3. `UPDATE … SET value = value + 1 … RETURNING value` —— 行锁天然串行，
         而在 PG 上第 1 步已经把整段写链串起来了。

    `scalar_one()` 找不到行会直接抛，不返回 0 —— 分配器丢了行是事故，不能当成"链是空的"。
    """
    dialect = _dialect_name(session)
    await acquire_chain_write_lock(session)

    # 两个方言各走各的 INSERT … ON CONFLICT DO NOTHING（不合并成一个变量：
    # pg 的 Insert 与 sqlite 的 Insert 是两个不同类型，mypy 会把 else 分支的赋值判成
    # `Incompatible types in assignment`，而这里的分支就是"两条语句"本身）。
    if dialect == "postgresql":
        await session.execute(
            pg_insert(AuditSeqCounter)
            .values(name=COUNTER_NAME_AUDIT_EVENTS, value=0)
            .on_conflict_do_nothing(index_elements=["name"])
        )
    elif dialect == "sqlite":
        await session.execute(
            sqlite_insert(AuditSeqCounter)
            .values(name=COUNTER_NAME_AUDIT_EVENTS, value=0)
            .on_conflict_do_nothing(index_elements=["name"])
        )
    else:
        raise UnsupportedDatabaseDialect(
            f"链号分配器不支持方言 {dialect!r}：它只会用事务内的行内计数器取号，"
            "不会退回到库端自增（那等于把 N46 的永久假告警留在原地）。"
        )

    stmt = (
        update(AuditSeqCounter)
        .where(AuditSeqCounter.name == COUNTER_NAME_AUDIT_EVENTS)
        .values(value=AuditSeqCounter.value + 1)
        .returning(AuditSeqCounter.value)
    )
    return int((await session.execute(stmt)).scalar_one())


class ChainAuditLogger:
    """把审计事件写成一条链上的行。

    `log()` 用**调用方的 session**：审计行与业务写在同一事务里提交。这既是语义上想要的
    （"这次登录成功了"与"这次登录的留痕"要么都在、要么都不在），也是 SQLite 上唯一可行
    的做法——从第二个连接提交会让调用方已建立读快照的事务在随后写入时立刻
    `database is locked`（实测，见 task-4-report.md 发现 A）。
    """

    def __init__(self, secret: str | None = None) -> None:
        self._secret = resolve_secret(secret)

    async def log(
        self,
        session: AsyncSession,
        *,
        action: str,
        user_id: str | None = None,
        username: str | None = None,
        resource: str = "",
        path: str = "",
        method: str = "",
        status_code: int = 200,
        payload: dict[str, Any] | None = None,
    ) -> int:
        async with _write_lock():
            # 链号由**本事务**向 audit_seq_counter 取（N46 的修法，见 next_event_seq 的
            # docstring）：PG 上那一步会先拿 pg_advisory_xact_lock，把"取号 → 读 seq-1 →
            # INSERT"整段钉成串行；号在这里就已经确定，不靠库端自增。
            seq = await next_event_seq(session)
            row = AuditEvent(
                seq=seq,
                action=_clip(action, "action") or "",
                user_id=_clip(user_id, "user_id"),
                username=_clip(username, "username"),
                resource=_clip(resource, "resource") or "",
                path=_clip(path, "path") or "",
                method=_clip(method, "method") or "",
                status_code=status_code,
                # default=str：extra 里塞了 datetime/UUID 之类的东西时，
                # 宁可存成字符串，也不能让序列化失败把整条审计弄丢。
                payload_json=json.dumps(payload or {}, ensure_ascii=False, default=str),
            )
            session.add(row)
            await session.flush()          # 拿到 ts 默认值（seq 已经是我们自己赋的）
            row.prev_hash = await _prev_hash_for(session, row.seq)
            row.hash = _row_hash(row, self._secret)
            await session.flush()
            return row.seq


async def _prev_hash_for(session: AsyncSession, seq: int) -> str:
    """本行的 prev_hash := `seq-1` 那一行的 hash；上一行不在库里就记空串**并告警**。

    与 `verify_chain()` 里的连续性规则是同一件事的两种写法，两处必须一致。

    `seq > 1` 而 `seq-1` 读不到，只有两种可能，两种都要说出来（修复轮 FIX-E）：

      1. **SQLite**：那一行被人删了（带 WHERE 的 DELETE 不会清 `sqlite_sequence`，
         所以计数器已经走到 seq-1，而那一行不在了）。本行按"新链头"写 prev_hash=""，
         `verify_chain` 会用 `seq_gap` 报出来。
      2. **PostgreSQL**：READ COMMITTED 下"上一行还没提交"就看不见它 —— 于是本行与
         它的前驱**在 seq 上是连续的**，`prev_hash` 却记了空串。

    第 2 种必须说清楚：它**不是"一次假告警"，而是把这段链写坏了，且不可恢复**
    （Task 4 报告原先把它记成"假告警，不是数据损坏"，评估在修复轮里更正）。
    空串一旦提交进库，只有改这一行及其后每一行的 prev_hash/hash 才能"修好"，而那正是
    伪造。后果比红灯更糟：这条链从这一刻起永远验不过，真出篡改时也没有基线可对比，
    证据属性已经没了。

    根治不是"再宽容一点"，而是把"读 seq-1 + 写本行"这一对动作放进数据库级的串行化里 ——
    **这一条已经在 Phase 2 Task 6B 落地并实测过**（PG 17.11 一次性库，8 路并发各自事务/连接）：
    `next_event_seq()` 在读 `prev_hash` 之前先拿 `pg_advisory_xact_lock`（事务级，覆盖到提交），
    号由同一事务里的 `audit_seq_counter` 发。改后 `test_concurrent_chain_writes_verify_ok_on_pg`
    给出 `seqs=[1..8]`、每行 prev_hash 都接得上、`verify_chain ok=True`；
    本函数的"前驱不在库里"告警在并发场景里**不再可能**被触发 —— 现在它只剩第 1 种含义：
    那一行被删过。上面第 2 种的成因仍然写在这里，因为它是这段代码为什么长成这样的那笔账
    （改前的实测形状：`seqs=[1,2,4]` + 本告警 + 空串已提交，见 docs/KNOWN_GAPS.md **N46**
    与 task-6b-report.md 工作项 1/3）。
    """
    if seq <= 1:
        return ""
    prev = (await session.scalars(
        select(AuditEvent).where(AuditEvent.seq == seq - 1)
    )).one_or_none()
    if prev is None:
        logger.warning(
            "审计链写入：本行 seq=%d 的前一行 seq=%d 不在库里，prev_hash 只能记空串。"
            "SQLite 上这意味着那一行被删过（校验会以 seq_gap 报断）；PostgreSQL 上是"
            "读不到尚未提交的前一行，这段链将从此永远验不过、不可恢复 —— 见 "
            "docs/KNOWN_GAPS.md N46。",
            seq,
            seq - 1,
        )
        return ""
    return prev.hash or ""


async def verify_chain(session: AsyncSession, secret: str | None = None) -> ChainReport:
    """全量重算校验：seq 连续性 + prev_hash 连续性 + 每行 HMAC。

    只依赖从库里读出来的行，不碰任何写会话的 identity map —— 否则"重启后再也验不过"
    这类问题根本测不出来。成本是 O(全表)，见 docs/KNOWN_GAPS.md（要上 checkpoint）。

    空表：`ok=True / total=0 / empty=True`。库里没有行就没有"被破坏的痕迹"，所以 ok
    不翻 False；但**结论不能当成合规**，"没有留痕"这件事由 `empty` 承载，CLI 与 API
    都必须把它单独显示、单独给非零退出码（FIX-B）。

    seq 空洞 = 断链（修复轮 FIX-C）。以前这里对不连续是"宽容"的（`expected_prev` 直接
    退化成空串），于是"删掉最新一行、应用接着往下写"能把最近一段轨迹换掉而整条链仍然
    `ok=True`（评审篡改矩阵第 11 场景）：`seq` 是普通 rowid 时那个号会被下一条复用。
    现在号由 `audit_seq_counter` 在同一事务里发（Task 6B），它只被 `+1`、`DELETE` 碰不到它，
    `verify_chain` 见洞就报断，`broken_at` 指向**前驱缺失的那一行**（洞在它前面）。

    链头规则（批 1 F1.2，与 FIX-C 是同一条性质的两半）：`seq` 由事务内计数器分配，
    只会往前走，所以一条从没被删空过的链**必然从 seq=1 开始**。首行的 seq 大于 1 就报断
    （`reason="chain_head_not_first"`，`broken_at` 指向那个首行）—— 它补上了"整表删空后
    重新写入"这个此前被误判成"只能靠外部锚点"的形状：删空 `audit_events` 不会清零分配器
    （SQLite 侧"删空不清零"是 Phase 1 终审在 `sqlite_sequence` 上实测的（wipe 后 regrow
    首行 seq=7）；改后两个引擎都由 `audit_seq_counter` 记水位，PG 侧今天第一次实测到同一个
    形状：写两条 → 整表删空 → 再写一条，库里只剩 `seq=3`，`verify_chain` 报
    `ok=False / reason=chain_head_not_first / broken_at=3`
    （`tests/test_chain_concurrency.py::test_wiping_rows_but_keeping_the_counter_is_a_reportable_chain_head_on_pg`）。
    改前那种"SERIAL 把整张表清空也拨不回去"的形状也在同一批实验里取到过：`[5,6,8]`、`[9,10,…]`），
    重写的行是从下一个号开始的，因此链头自己就暴露了"前面的号用过"。
    空表（0 行）不进这条规则，它由 `empty` 承载。

    为什么这样不会造出"永久误报"——合法的空洞来源，逐个查过。这些结论**两个引擎都由仓库里
    的用例守着**（改之前只有 SQLite 侧有，PG 侧全是推理），不依赖任何机器本地的探针
    （批 1 F2.3：这里原先引用的是
    写这份实现时放在本机 scratch 目录的一个脚本路径，它不在仓库里、别人复查不到，
    所以把"证据"换成能被重跑的那一条）：

      * **回滚掉的 INSERT 不吃 seq**：号是 `audit_seq_counter` 那一行上的 `+1`，
        它和普通数据一样是事务性的，整笔事务回滚、或 FIX-A 那种审计 SAVEPOINT 回滚，
        计数器一起退回去，下一条复用同一个号 → 没有洞（由
        `tests/test_audit_chain.py::test_request_rollback_takes_the_audit_row_and_leaves_no_seq_gap`
        钉住：先回滚一次审计写，随后写两行必须正好是 `[1, 2]`；两个引擎各一条同形状脚本在
        `tests/test_chain_concurrency.py`，PG 侧那条就是 Task 6B 改前的红）。
        改之前这条只对 SQLite 成立（`sqlite_sequence` 恰好也是事务性的），
        PG 的 SERIAL 反过来 —— 那正是 N46 的账本体。
      * **失败/中断的请求**：登录留痕与业务写同事务，请求回滚 → 留痕也回滚 → 同样不吃号
        （同上那条用例，另有 `::test_failed_audit_savepoint_leaves_no_half_written_event`
        证明回滚后库里一行都不剩）。
      * **`SQLITE_BUSY` 之类写失败**：整批 INSERT 回滚 → 不产生洞
        （`::test_flush_waits_the_engine_busy_timeout_when_the_write_lock_is_held`，挂 slow）。
      * 分配器不是"取当前最大值 +1"那种会被复用出去的 rowid：
        `::test_seq_column_is_real_autoincrement_on_sqlite` 直接读两个引擎的 DDL 断言形状
        （SQLite 侧 AUTOINCREMENT 仍在、PG 侧无 SERIAL/nextval），
        `tests/test_chain_concurrency.py::test_next_event_seq_creates_its_own_counter_row`
        再从库里读那张表的 `value` 确号确实是它发的。
      * 唯一的"非人为"来源是**有人绕过应用直接 `DELETE`**，那正是要报的东西。
      * **整表删空之后重新写入不是合法形状，本规则现在就抓得住它**（批 1 F1.2 更正）：
        这里原先写的是"不带 WHERE 的 `DELETE FROM audit_events` 会走 SQLite 的 truncate
        优化把 `sqlite_sequence` 一起清零，所以重长的链从 1 开始、只能靠外部锚点发现"——
        Phase 1 终审在**本机这个 build 上实测推翻了那个前提**：整表删空后计数器仍然存活，
        重新写入的第一行拿到的是下一个号（实测 wipe 后 regrow 的首行 seq=7），于是那段
        新链 seq 连续、prev_hash 一路接得上、每行 HMAC 都对，`verify_chain` 会报 `ok=True`。
        也就是说"删空重写"这种破坏力最大的动作本来就不需要外部锚点：判据是
        **一条链必须从 seq=1 开始**（见下面 `REASON_CHAIN_HEAD_NOT_FIRST`），
        首行不是 1 就报断。空表是另一种状态（`empty=True`、`ok=True`），不受本规则影响；
        真的被清零并重写成一条从 1 开始的链，仍然是本规则看不见的（那才需要 N47(a) 的
        外部锚点）。残余局限与这条更正都记在 docs/KNOWN_GAPS.md **N47(a)**。

    PostgreSQL 侧**已经在真 PG 17.11 上实测过**（Phase 2 Task 6B，一次性库；改前的原文输出
    在 task-6b-report.md 工作项 1，改后在 工作项 2/3）：`serial` 发出的号确实不随回滚回收，
    所以改前"回滚掉一条留痕"在这里会造出一个**不是删除造成**的洞，本规则把它报成断链，
    而且是永久报不回来的那种（6A 与本任务各测到一次：`seqs=[1,2,4]`；`DELETE` 清表之后
    重新写入仍然从旧水位继续，实测 `[5,6,8]` / `[9,10,…]`）。
    现在号由 `audit_seq_counter` 在同一事务里发（`next_event_seq()`），那次 +1 跟着事务一起
    回滚，于是"洞 == 有行被删掉"这条推理在两个引擎上都成立 —— 本规则**没有**按方言放宽过分
    （"放宽后就没证据了"和"误报"同样糟），PG 侧的误报是靠让空洞不再可能被合法制造出来的方式
    消掉的，实测：同一支四步脚本在 PG 上给出 `seqs=[1,2,3]` 且 `ok=True`。
    删中间一行仍然报断（实测：`[1,3,4]` → `ok=False / broken_at=3 / reason=seq_gap`）。

    换密钥 ≠ 篡改（修复轮 FIX-D）：`settings.secret_key` 在 `data/.secret_key` 缺失时
    会自动重新生成（`app/core/config.py`），所以"密钥和写入时不是同一个"是常规运维事件。
    它的形状很有辨识度：**每一行**的 HMAC 都不符，而 seq 连续、prev_hash 一路接得上。
    命中这个形状时 `reason="suspected_key_change"`，让运维先去核对密钥来源与轮换记录，
    而不是直接按"有人伪造了整条链"开调查。要真正在历史上区分"轮换"与"伪造"，得每行存
    一个密钥指纹（key fingerprint / key_id），那是 schema 改动，已记 docs/KNOWN_GAPS.md
    **N49**；本轮只做分类，不改表。

    这一版新增的锚点与它**看不见**的东西（D1 / 2026-10-24，写在这里而不是只写在 commit 里）：
      * 新增：`reason="tail_below_counter"` —— 分配器水位比链尾的 seq 高，说明尾部有行被删。
        它补的是以前整条判据都看不见的形状（删末行不动任何存活行的 HMAC/prev_hash，
        也不需要密钥）。
      * 看不见 1：**同时改 `audit_seq_counter` 的人**。这一锚点的强度只到"数据库写权限
        是否覆盖那张表"为止，它不是外部锚点；要防住持密钥 + 全库写权限的对手，仍然只有
        N47(a) 说的那件事（把 Merkle root 定期外发到链写不了的地方）。
      * 看不见 2：水位**反方向**不一致（value < 链尾）。它只告警不报断，理由见代码里那段
        —— 这一向的合法成因不止一种，做成硬门禁换来的会是下一次被放宽。
      * 会误报的一种形状（2026-10-24 实测到，不是推理）：**只取号不插行**。
        `next_event_seq()` 单独调用一次，水位就比链尾高 1，本判据报 `tail_below_counter`。
        产品路径上造不出这个状态 —— 取号在 `ChainAuditLogger.log()` 里，而 `log_in_transaction()`
        把整个 `log()` 罩在 `session.begin_nested()` 内（`app/core/audit_log.py:326`），
        留痕写失败连号一起回滚（由 `test_request_rollback_takes_the_audit_row_and_leaves_no_seq_gap`
        守着）。但任何直接调分配器的脚本/测试都会造出来：`tests/test_chain_concurrency.py`
        的迁移探针原来就是先取号再验链，被这一条挡下过一次，现已改成先验再取。
        ⇒ 所以这条判据的前提是"库里每一行都由 next_event_seq() 发过号"，不是"水位高就等于有人删了行"。
      * 不改变 `empty` 的语义：0 行仍然走 `empty=True`，不进这条规则。
    """
    key = resolve_secret(secret)
    rows = list((await session.scalars(
        select(AuditEvent).order_by(AuditEvent.seq.asc())
    )).all())
    broken_at: int | None = None
    reason: str | None = None
    hmac_failures = 0
    continuity_ok = True          # seq 连续 + 每行 prev_hash 都接得上前一行
    last_seq: int | None = None
    last_hash = ""
    # 链头规则（批 1 F1.2）：分配器（audit_seq_counter）发的号只会往前走，所以一条**没有被删空过**
    # 的链必然从 seq=1 开始。首行不是 1 = 前面那些号已经被用过、而那些行现在不在表里，
    # 正是"整表删空后重新写入"留下的形状（本机 SQLite 实测计数器不会被清零，见上面
    # docstring 的更正）。空表不进这里：`total=0` 由 `empty` 承载，不是断链。
    if rows and rows[0].seq != 1:
        broken_at = rows[0].seq
        reason = REASON_CHAIN_HEAD_NOT_FIRST
    for row in rows:
        # 洞：上一行的 seq 不是 row.seq-1（首行没有前驱，谈不上洞）。
        gap = last_seq is not None and row.seq != last_seq + 1
        expected_prev = last_hash if (last_seq is not None and not gap) else ""
        prev_ok = (not gap) and row.prev_hash == expected_prev
        hash_ok = _row_hash(row, key) == row.hash
        if not hash_ok:
            hmac_failures += 1
        if not prev_ok:
            continuity_ok = False
        if broken_at is None and not (prev_ok and hash_ok):
            broken_at = row.seq
            if gap:
                reason = REASON_SEQ_GAP
            elif not prev_ok:
                reason = REASON_PREV_MISMATCH
            else:
                reason = REASON_HASH_MISMATCH
        last_seq, last_hash = row.seq, row.hash
    if (
        broken_at is not None
        and rows
        and rows[0].seq == 1
        and hmac_failures == len(rows)
        and continuity_ok
    ):
        # FIX-D：整表每行的 HMAC 都不符，而 seq 连续、prev_hash 一路接得上。
        # 这个形状有两种来源，说清两种（批 1 F1.3 在 CLI 侧已经更正过，这段注释当时漏改：
        # 原话"改内容给不出这个形状"只对**改一行**成立 —— 逐行重写整表内容、或用一个
        # 走样的编码重算过，留下的就是这个形状）：签名密钥与写入时不是同一个（常规运维），
        # 或者整表被逐行重写（破坏）。而 settings.secret_key 在文件缺失时会自动重新生成
        # （app/core/config.py），所以这是常规运维事件，不是伪造事件。
        # 结论仍然 ok=False：验不了就是没有证据，绝不能报成合规；但 reason 要说清
        # 该去查什么，别把换钥匙直接写成"内部人改历史"。根治（每行存密钥指纹）见 N49。
        # `rows[0].seq == 1` 这个条件是刻意加的：链头不是 1 是一个**确定的结构缺陷**
        # （F1.2），不能被"多半是换钥匙"这种推断盖过去。
        reason = REASON_SUSPECTED_KEY_CHANGE
    if broken_at is None and rows:
        # 分配器水位 == 链尾的 seq，是这条链**唯一现成的内部锚点**：
        # `next_event_seq()` 在同一个事务里 `value = value + 1`，而 `DELETE` 碰不到那张表
        # （N46 的实测原话是"把 audit_events 清空再写，首行拿到的仍是上一个水位之后的号"），
        # 迁移的播种语句也写成 `COALESCE(MAX(seq), 0)` —— 也就是说这个等式今天已经被实现
        # 与迁移共同维护着，只是 `verify_chain` 以前从来不读它。
        # 它补的正是以前看不见的形状：**删掉链的末行**。末行的 hash 不被任何存活行引用，
        # 所以那一行怎么改、重签与否、要不要密钥都惊动不了 HMAC 与 prev_hash 两道检查
        # （2026-10-24 D1 实测：只删末行、不重签、不重排、**不需要密钥** → `ok=True`，
        #  而水位仍是 4 / 行数 3，见 `.superpowers/evidence/d1_lab_run2.txt`）。
        counter = (await session.scalars(
            select(AuditSeqCounter).where(AuditSeqCounter.name == COUNTER_NAME_AUDIT_EVENTS)
        )).one_or_none()
        if counter is not None:
            tail_seq = rows[-1].seq
            if counter.value > tail_seq:
                broken_at = tail_seq + 1          # 第一个"被用过但现在不在表里"的号
                reason = REASON_TAIL_BELOW_COUNTER
            elif counter.value < tail_seq:
                # 反方向**不报断**，只告警：它的成因不止篡改一种（有人手插过 seq 的行、
                # 计数器行被重建过、迁移与播种顺序不同都可能）。把一个会误报的判断做成
                # 硬门禁，下一步一定是"放宽它"，那比没有门禁更坏 —— 见技能里的镜像陷阱。
                logger.warning(
                    "审计链水位反常：audit_seq_counter.value=%d 比链尾 seq=%d 还小，"
                    "说明有行绕过了 next_event_seq() 进表（手插/重建）。这一向不当断链报。",
                    counter.value, tail_seq,
                )
    return ChainReport(
        ok=broken_at is None,
        broken_at=broken_at,
        total=len(rows),
        reason=reason,
    )

_STANDALONE_ATTEMPTS = 3  # 见 record_standalone_event 的 docstring：重试只是缩小窗口


async def record_standalone_event(
    *,
    action: str,
    status_code: int,
    reason: str,
    user_id: str | None = None,
    username: str | None = None,
    resource: str = "auth",
    path: str = "",
    method: str = "",
    payload: dict[str, Any] | None = None,
) -> bool:
    """用**自己的一小节事务**往链上写一条事件，专供"这笔请求马上就要以异常结束"的路径。

    为什么蹭不上请求的 session（这是 D1-B 的全部起因）：登录失败分支上，`raise
    HTTPException(401, ...)` 就发生在成功分支那一句 `audit_logger.log_in_transaction()` 之前，
    而留痕与请求同事务 —— 请求以异常收尾时整笔回滚，留痕跟着一起消失。D1 实验室实测：
    3 轮错口令之后链上 **0 行**关于失败的记录，只有 `login/200`
    （`.superpowers/evidence/d1_lab_run2.txt` 的 Q1）。
    而"有人拿错口令试了三次"恰恰是审计取证最需要留下的那一类事件。

    为什么这里**绝不向调用方抛**：认证结论（"这次没通过"）比留痕成功更重要。写失败就
    响亮记 error + 返回 False，由调用方决定要不要给响应打 degraded 标记；把它升级成 500，
    等于让审计系统因为自己的记录设施出故障而拒绝说出"这次认证失败了"。

    锁的安全性（⚠️ 这句在 2026-10-25 被 D5 复审核倒过一次，现在是实测口径）：
    这里**不是**"读者不挡写者所以安全"。挡住它的从来不是本请求的读事务，而是
    **另一个写者**：每一次链上留痕（含并发那趟被**接受**的复核）都要先
    `UPDATE/INSERT audit_seq_counter` 取号，那把行锁持到对方提交为止。
    于是本门在并发下会排队等锁，等过 `busy_timeout=30000`
    （`app/infrastructure/database.py:71`）就整窗失败。D5 复审的读数：12 轮 accept×deny
    并发里 12 次 403 全部返回，但链上只有 **7** 行 `finding_review_denied`，
    丢的那 5 次每次让请求挂 32.5-32.6 秒（`verify/scratch/review_R1c-*/out_review_R1c.txt`
    E.2/E.3 与 server.log 里 5 条 `链上独立留痕失败`）。
    所以下面那层**有界重试**只是缩小窗口，真正闭合"静默"的是调用方：
    拿到 False 必须在响应上说出来（`X-Audit-Trail: degraded`），
    因为在审计产品里"记录设施写不上"降级成"没人知道少了一条"，等于新的无痕。
    成功路径仍然必须用 `log_in_transaction()`（同事务、要么都在要么都不在），
    别把它也改成这条 —— 那会把"这次登录成功"与它的留痕拆成两次提交。
    """
    from app.core.container import get_container  # 延迟导入：core 不在导入期依赖 services

    body: dict[str, Any] = dict(payload or {})
    body["outcome"] = reason
    last: Exception | None = None
    # 有界重试：并发写者的行锁窗口通常以毫秒计，撞上的那一次隔一下大概率就写得上。
    # 上限刻意保守（3 次 / 150ms 退避）—— 这不是"总能成功"的保证，只是把
    # "静默丢失率"压下去；压不掉的那部分必须靠调用方把 False 说出去。
    for attempt in range(_STANDALONE_ATTEMPTS):
        try:
            async with get_container().database().transaction() as session:
                await ChainAuditLogger().log(
                    session,
                    action=action,
                    user_id=user_id,
                    username=username,
                    resource=resource,
                    path=path,
                    method=method,
                    status_code=status_code,
                    payload=body,
                )
            return True
        except Exception as e:  # noqa: BLE001 - 这一支就是要兜住一切，理由见上面 docstring
            last = e
            if attempt + 1 < _STANDALONE_ATTEMPTS:
                await asyncio.sleep(0.15 * (attempt + 1))
    logger.error(
        "链上独立留痕失败（已试 %d 次）：action=%s status=%s —— %s（响应结论不受影响，"
        "但这条痕迹没写上：调用方必须把它说出来）",
        _STANDALONE_ATTEMPTS, action, status_code, last, exc_info=True,
    )
    return False


__all__ = [
    "REASON_CHAIN_HEAD_NOT_FIRST",
    "REASON_HASH_MISMATCH",
    "REASON_PREV_MISMATCH",
    "REASON_SEQ_GAP",
    "REASON_SUSPECTED_KEY_CHANGE",
    "REASON_TAIL_BELOW_COUNTER",
    "ChainAuditLogger",
    "ChainReport",
    "record_standalone_event",
    "resolve_secret",
    "verify_chain",
]
