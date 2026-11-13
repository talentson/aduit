"""R61-R67: 审计日志模块。

记录所有敏感操作用于合规审计、问题追踪、安全取证。

设计原则:
  - 同步写入:操作完成后立即持久化(避免丢失)
  - 异步刷新:批量插入,降低 I/O 开销
  - 不可变:记录创建后不修改
  - TTL 自动清理:默认 90 天

Phase 1 Task 4 改了"持久化"的**去处与性质**（docs/KNOWN_GAPS.md P1-1）：
  - 权威记录是数据库里的哈希链 `audit_events`
    （写算法与约定见 `app/services/chain_audit.py`），因为明文 JSONL 谁都能改而不留痕迹。
  - `./logs/audit.log.jsonl` 退化为**可选镜像**（`settings.audit_log_jsonl_mirror`，默认关），
    避免同一事件两份真相。
  - 批 2b G7（终审 §(F) T4-10）：镜像改由**一个** `_write_jsonl()` 出口写，`flush()` 与
    `log_in_transaction()` **两条**写入路径都调它。过去只有 `flush()` 调，于是
    登录/MFA（走 `log_in_transaction`）从来进不了这份文件，而 `docs/OPERATIONS.md`
    与这里的注释把它说成"库不可用时剩下的那份证据" —— 那份承诺当时是假的。
    现在镜像覆盖的事件集合与内部走了哪条写路径无关。
  - 名字提醒（R11）：本模块的 `AuditLogger` 是**活的**那个；`app/security/audit.py` 里还有
    一个同名 `AuditLogger`（链内存事件列表、`secret=""`、`verify_hash_chain` 零调用点）。
    要区分就靠显式的模块路径，别 `from app.security.audit import *`。
"""
from __future__ import annotations

import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger

logger = get_logger("audit.audit_log")

# FIX-G（评审 REJECTED 的那条偏离）：这里原先在 flush 借到的连接上下过一条
# "PRAGMA busy_timeout=1500"。它不是"这条语句跑完就作废"的 —— SQLite 的连接是
# AsyncAdaptedQueuePool 里长期存活的对象，值会跟着连接回到池子继续生效（评审实测：
# 后来一条毫不相干的 Database.session() 读出来仍是 1500），于是审计写入路径把整个进程
# 里每一个借用人的等待上限都悄悄重排了一遍。
# 现在等待上限只有一个合法归宿：引擎级的 connect_args / connect 事件监听器
# （app/infrastructure/database.py:59 与 :71），有文档、全库统一、永不按 session 施加。
# 撤掉它的代价也如实记下：别的请求持有 WAL 写锁时，这条自取 session 的缓冲路径最多按
# 引擎配置的 30 秒才失败（KNOWN_GAPS N47(b)；FIX-A 的 SAVEPOINT 已经保住登录
# 与业务写，短的等待上限不再是为了保护请求而存在的东西）。

# 回缓冲的上限：DB 长时间不可用时不能让审计条目无限吃内存（进程会被 OOM 杀掉，
# 那时候丢的就不是几条日志而是整个服务）。超出上限会 logger.error 说明丢了多少条。
_MAX_PENDING_ENTRIES = 500

ActionType = Literal[
    "login", "logout", "login_failed",
    "create", "update", "delete",
    "view", "export", "download",
    "permission_denied", "suspicious",
    # N114: 自助面（改密 / 换邮箱 / MFA 启停）的成功与拒绝。
    # 链上 `action` 列是一个字符串，这里加上只是为了把"允许写哪些动作"写在类型里，
    # 免得下次再往这个文件里塞一个拼写各异的同义词。
    "password_change", "password_change_denied",
    "profile_update", "profile_update_denied",
    "mfa_enabled", "mfa_disabled",
    "mfa_enable_denied", "mfa_disable_denied",
]


@dataclass
class AuditEntry:
    """单条审计记录。"""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: float = field(default_factory=time.time)
    user_id: str | None = None
    username: str | None = None
    action: ActionType = "view"
    resource: str = ""  # e.g. "project:abc-123"
    method: str = "GET"
    path: str = ""
    status_code: int = 200
    ip: str | None = None
    user_agent: str | None = None
    request_id: str | None = None
    duration_ms: float = 0.0
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["timestamp_iso"] = datetime.fromtimestamp(self.timestamp, tz=UTC).isoformat()
        return d


def chain_kwargs_for(entry: AuditEntry) -> dict[str, Any]:
    """AuditEntry → `ChainAuditLogger.log()` 的关键字参数（裁定 R3）。

    今天写进 JSONL 的 `ip` / `user_agent` / `request_id` / `duration_ms` / `extra`
    在 `audit_events` 里没有独立列 —— 但**一个都不许丢**：审计轨迹少掉来源 IP 或
    request id 相对今天就是退步。它们全部折进 `payload_json`，而那列本来就在哈希体内，
    改一个字符就断链。

    `entry.id` 与 `entry.timestamp` 也一起带上：`AuditEvent.ts` 记录的是"这一行被写入
    的瞬间"（批处理时可能晚于事件本身若干秒），事件时间只有留在 payload 里才不丢。

    **`extra` 先展开，权威字段后写**（批 1 F2.2，改的是原先"extra 摊在最后"的顺序）：
    这七个键（`entry_id` / `entry_timestamp_iso` / `ip` / `user_agent` / `request_id` /
    `duration_ms`）是 R3 定位成"不可抵赖的那部分"的字段，而 `payload_json` 整个在哈希体内 ——
    旧写法下任何调用方（或任何把用户输入原样塞进 `extra` 的端点）传一个 `extra={"ip": "evil"}`
    就能在**进哈希之前**把链里的来源 IP 改掉，且改完还是一条自洽的链，事后谁也看不出这行
    被写过（终审 §F T4-11）。现在键冲突时以 `AuditEntry` 自己的字段为准，`extra` 只许补新键；
    被丢弃的冲突键会按 warning 说清楚，绝不静默吞掉调用方以为写进去的东西。
    """
    authoritative: dict[str, Any] = {
        "entry_id": entry.id,
        "entry_timestamp_iso": datetime.fromtimestamp(entry.timestamp, tz=UTC).isoformat(),
        "ip": entry.ip,
        "user_agent": entry.user_agent,
        "request_id": entry.request_id,
        "duration_ms": entry.duration_ms,
    }
    shadowed = sorted(set(entry.extra) & set(authoritative))
    if shadowed:
        logger.warning(
            "审计条目 %s 的 extra 里有 %s 与权威字段同名，已按权威值入库"
            "（extra 不许覆盖链里的 ip / user_agent / request_id / duration_ms / entry_*）",
            entry.id,
            shadowed,
        )
    payload: dict[str, Any] = {**entry.extra, **authoritative}
    return {
        "action": entry.action,
        "user_id": entry.user_id,
        "username": entry.username,
        "resource": entry.resource,
        "path": entry.path,
        "method": entry.method,
        "status_code": entry.status_code,
        "payload": payload,
    }


def _make_entry(
    action: ActionType,
    user_id: str | None = None,
    username: str | None = None,
    resource: str = "",
    method: str = "GET",
    path: str = "",
    status_code: int = 200,
    ip: str | None = None,
    user_agent: str | None = None,
    request_id: str | None = None,
    duration_ms: float = 0.0,
    extra: dict | None = None,
) -> AuditEntry:
    """两条写入路径共用同一个构造器，避免"链里的字段"和"缓冲里的字段"各写一份。"""
    return AuditEntry(
        action=action,
        user_id=user_id,
        username=username,
        resource=resource,
        method=method,
        path=path,
        status_code=status_code,
        ip=ip,
        user_agent=user_agent,
        request_id=request_id,
        duration_ms=duration_ms,
        extra=extra or {},
    )


if TYPE_CHECKING:
    # 只为类型标注：core 不在导入期依赖 services（依赖方向，也避免循环导入）。
    from app.services.chain_audit import ChainAuditLogger

_chain_logger: ChainAuditLogger | None = None


def get_chain_logger() -> ChainAuditLogger:
    """链写入器的进程内单例。

    密钥取 `settings.secret_key`（生产侧已有长度与弱模式的 fail-close 校验）；空密钥在
    `ChainAuditLogger.__init__` 里就 ValueError（R9）—— 绝不再出现 app/security/audit.py
    那种 `secret=""` 把自己废掉的写法。
    """
    global _chain_logger
    if _chain_logger is None:
        from app.services.chain_audit import ChainAuditLogger

        _chain_logger = ChainAuditLogger()
    return _chain_logger


class AuditLogger:
    """R61: 审计日志记录器(进程内批处理 + 异步落盘)。

    用法:
        audit_log = AuditLogger()
        await audit_log.log(AuditEntry(action="login", user_id="..."))

    两条写入路径，一个链（R11：别再引出第三套实现）：
      - `log_in_transaction(session, ...)`：调用方已经有 session 时**必须**用这条，
        审计行与业务写在同一事务里提交。登录路径走的就是它。
      - `log_action(...)` → buffer → `flush()`：调用方没有 session（admin.py /
        knowledge_bulk.py 今天就是这么调的），由 `flush()` 自取 session（R4）。
    """

    def __init__(self, buffer_size: int = 50, flush_interval: float = 5.0):
        self._buffer: list[AuditEntry] = []
        self._buffer_size = buffer_size
        self._flush_interval = flush_interval
        self._last_flush = time.time()
        # 指标
        self._total_logged = 0
        self._total_flushed = 0
        self._flush_failures = 0
        self._mirror_failures = 0

    async def log(self, entry: AuditEntry) -> None:
        """记录一条审计事件(立即入 buffer,达到阈值自动 flush)。"""
        self._buffer.append(entry)
        self._total_logged += 1
        if (
            len(self._buffer) >= self._buffer_size
            or time.time() - self._last_flush > self._flush_interval
        ):
            await self.flush()

    async def log_action(
        self,
        action: ActionType,
        user_id: str | None = None,
        username: str | None = None,
        resource: str = "",
        method: str = "GET",
        path: str = "",
        status_code: int = 200,
        ip: str | None = None,
        user_agent: str | None = None,
        request_id: str | None = None,
        duration_ms: float = 0.0,
        extra: dict | None = None,
    ) -> None:
        """便捷方法:创建并记录一条审计事件（进 buffer，由 flush() 落库）。"""
        await self.log(_make_entry(
            action,
            user_id=user_id,
            username=username,
            resource=resource,
            method=method,
            path=path,
            status_code=status_code,
            ip=ip,
            user_agent=user_agent,
            request_id=request_id,
            duration_ms=duration_ms,
            extra=extra,
        ))

    async def log_in_transaction(
        self,
        session: AsyncSession,
        action: ActionType,
        user_id: str | None = None,
        username: str | None = None,
        resource: str = "",
        method: str = "GET",
        path: str = "",
        status_code: int = 200,
        ip: str | None = None,
        user_agent: str | None = None,
        request_id: str | None = None,
        duration_ms: float = 0.0,
        extra: dict | None = None,
    ) -> int:
        """用**调用方的 session** 直接写进链，返回落库的 seq。

        请求里已经有 session 就必须走这条：从第二个连接提交审计行，会让调用方那个
        "先读后写"的事务立刻 `database is locked`（SQLite WAL 快照冲突，实测见
        task-4-report.md 发现 A）。同事务写入既没有这个冲突，语义上也更硬 ——
        "这次登录成功"与"这次登录的留痕"要么一起提交，要么一起回滚。

        审计行写在调用方事务的 **SAVEPOINT** 里（修复轮 FIX-A）。为什么必须有：
        留痕写失败（SQLITE_BUSY / 约束 / 磁盘）时，SQLAlchemy 会把整笔事务标成
        "需要回滚"，调用方 catch 住异常继续返回 200 —— 于是**业务写跟着审计行一起
        消失**，而客户端以为请求成功了（评审在真实 login 形状上复现：0 行存活）。
        有了 savepoint，失败只回滚留痕这一子写入，外层事务照常可用，业务写活下来。
        异常仍然原样抛给调用方，由调用方记 `logger.error` + 打 degraded 响应头（R6），
        本方法绝不吞掉、也绝不把异常"降级"成成功。

        两个必须知道的实现约定：

        1. **进 savepoint 前先 flush 一次**。pysqlite/aiosqlite 只在 DML 之前隐式发
           BEGIN（实测语句序列：会话刚打开就 `begin_nested()` 时，发出的是
           `SAVEPOINT …` / `INSERT …` / `RELEASE SAVEPOINT …`，而 RELEASE 最外层
           savepoint 等同于提交 —— 那会让"请求回滚 → 留痕一起回滚"这条既有语义
           （N47(c)）悄悄变成"留痕独立提交"。先 flush 调用方自己的待写变更，外层事务
           就确实已经存在，savepoint 才是真正的嵌套。
        2. **调用方要保证业务写已经 flush 在本 savepoint 之前**（login/MFA 就是这样，
           mfa_verify 这一版也补上了）。业务写如果被推迟到 savepoint 内部才发出，
           留痕失败回滚时它会一起消失。

        这里**不**进 buffer：buffer 是"调用方没有 session"时的退路，两份真相会让人
        搞不清某条事件到底落在哪一边。

        JSONL 镜像（批 2b G7）在这条路径上**也写**，而且写在碰数据库之前：
        这份文件的用途就是"库不可用时还剩什么"，如果只有链写成功才落镜像，
        它就在唯一需要它的时刻缺席。与 `flush()` 那一条完全同口径 ——
        镜像记的是"尝试记录的全集"，与本次落库成没成无关；镜像本身失败只
        `logger.error` + `_mirror_failures`，绝不改变本方法的返回值，也绝不静默。
        """
        entry = _make_entry(
            action,
            user_id=user_id,
            username=username,
            resource=resource,
            method=method,
            path=path,
            status_code=status_code,
            ip=ip,
            user_agent=user_agent,
            request_id=request_id,
            duration_ms=duration_ms,
            extra=extra,
        )
        self._total_logged += 1
        # JSONL 镜像写在碰数据库之前（批 2b G7）：这份文件的用途就是"库不可用时还剩什么"，
        # 只有链写成功才落镜像，它就在唯一需要它的时刻缺席。开关判断收在出口里。
        self._write_jsonl([entry])
        await session.flush()          # 见上面约定 1
        async with session.begin_nested():
            return await get_chain_logger().log(session, **chain_kwargs_for(entry))

    async def flush(self) -> int:
        """将 buffer 持久化。Phase 1 Task 4: 写进 `audit_events` 哈希链。

        契约（裁定 R4）：
          - 签名与返回含义不变（返回本次**真正写入库**的条数），session 在这里自取 ——
            admin.py / knowledge_bulk.py 是直接调 `log_action()` 的，没有 session 可给；
          - DB 异常绝不抛回请求路径，也绝不静默：`logger.error` + `exc_info` +
            `_flush_failures` 计数（经 `stats()` 暴露给 /api/v1/dashboard/v2），
            没写进去的条目退回 buffer 等下次重试；
          - 一批必须**串行**按同一顺序写入（R4），不 gather —— 并发写会把链写乱；
          - 修复轮 FIX-G：本方法**绝不**对借到的连接做任何调参。连接属于
            `AsyncAdaptedQueuePool`，在这里设的东西会跟着它回到池子继续被别人的请求借走，
            等于用一条审计写入重排全进程的数据库行为。等待上限一类的设置只在引擎级
            （`app/infrastructure/database.py`）配置一次，对所有借用人统一生效。
        """
        if not self._buffer:
            return 0
        entries = self._buffer
        self._buffer = []
        self._last_flush = time.time()
        written = 0
        try:
            from app.core.container import get_container

            chain = get_chain_logger()
            # FIX-G：这里**不再**对借到的连接下任何语句级调参（原因见文件顶部
            # _MAX_PENDING_ENTRIES 之前那段注释）。这条路径只用容器给的引擎、给它的
            # 连接池、给它的事件监听器配置出来的等待上限 —— 与任何业务请求完全一致。
            async with get_container().database().session() as session:
                for entry in entries:
                    await chain.log(session, **chain_kwargs_for(entry))
                    written += 1
                # database.session() 只管开关 session、不自带提交；链要落库必须显式
                # commit（用 transaction() 反而会在中途报错时把已写的整批一起回滚）。
                await session.commit()
            self._total_flushed += written
        except Exception as e:
            self._flush_failures += 1
            # commit 没跑成 = 本批一条都没落库，整批退回重试，返回值如实报 0。
            self._requeue(entries)
            written = 0
            logger.error(
                "审计链写入失败: %s（本批 %d 条已退回缓冲等待重试）",
                e,
                len(entries),
                exc_info=True,
            )
        # 镜像永远按"尝试写入的全集"来写：DB 挂掉的时候，这份文件反而是唯一留下的证据。
        # 这条口径与 `log_in_transaction()` 那一支完全一致（批 2b G7）—— 覆盖哪些事件不能
        # 取决于内部走了哪条写路径。开关判断只在 `_write_jsonl()` 里做一次。
        self._write_jsonl(entries)
        return written

    def _requeue(self, entries: list[AuditEntry]) -> None:
        """写库失败后把条目放回 buffer；超出上限时如实报丢了多少条。"""
        pending = list(entries) + self._buffer
        dropped = max(0, len(pending) - _MAX_PENDING_ENTRIES)
        if dropped:
            # 保新丢旧：留住最近的至少说明服务还在写审计，最老的那些已经重试过一轮了。
            pending = pending[-_MAX_PENDING_ENTRIES:]
            logger.error(
                "审计缓冲溢出，丢弃 %d 条待写入事件（上限 %d）",
                dropped,
                _MAX_PENDING_ENTRIES,
            )
        self._buffer = pending

    def _write_jsonl(self, entries: list[AuditEntry]) -> None:
        """可选镜像（`settings.audit_log_jsonl_mirror`）：**两条**写入路径共用的唯一出口。

        批 2b G7 之前这里只被 `flush()` 调用，于是 `log_in_transaction()` 那条路径
        （登录/MFA 走的就是它）一条都不进这份文件，而 `docs/OPERATIONS.md` 与这里的
        注释都把它说成"库不可用时剩下的那份证据" —— 那份承诺只对一半的事件成立。
        现在覆盖哪些事件与内部走了哪条写路径无关，`_jsonl_mirror_enabled()` 也收进
        这个出口里：调用点不再有"忘记判断"或"判断口径不一致"的可能。

        记的是**尝试记录的全集**（与 `flush()` 一贯的口径一致）：权威记录是数据库里的链，
        所以这里的失败不改变任何一条写入路径的返回值；但也绝不静默 ——
        `logger.error` + `exc_info` + `_mirror_failures`（经 `stats()` 暴露给
        /api/v1/dashboard/v2）。代价如实说：这份文件里可能出现最终没有落库的行
        （留痕写在调用方事务的 SAVEPOINT 里，请求回滚它就一起没了），
        反过来库挂了的时候它是唯一还在长的那份 —— 两个方向都不该被读成"链"。
        """
        if not _jsonl_mirror_enabled():
            return
        try:
            log_path = _jsonl_mirror_path()
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as f:
                for e in entries:
                    f.write(json.dumps(e.to_dict(), ensure_ascii=False) + "\n")
        except Exception as e:
            self._mirror_failures += 1
            logger.error("审计 JSONL 镜像写入失败: %s（%d 条）", e, len(entries), exc_info=True)

    def stats(self) -> dict:
        return {
            "total_logged": self._total_logged,
            "total_flushed": self._total_flushed,
            "flush_failures": self._flush_failures,
            "mirror_failures": self._mirror_failures,
            "buffer_size": len(self._buffer),
        }


def _jsonl_mirror_path() -> Path:
    """镜像文件落在哪里，只有这一个地方说得上话（批 2b G7 抽出来的 seam）。

    仍是 Task 4 定的那个相对路径 `./logs/audit.log.jsonl`：本函数不引入新的配置项
    （`Settings` 里没有路径字段，`config.py` 也不在本轮允许改动的文件里），
    存在的意义是让"写到哪"与"要不要写"这两个判断都有单一的出处、都可被用例指着。
    """
    return Path("./logs/audit.log.jsonl")


def _jsonl_mirror_enabled() -> bool:
    """读设置失败时按"关"处理，但要说出来，不要假装什么都没发生。"""
    try:
        from app.core.config import get_settings

        return bool(get_settings().audit_log_jsonl_mirror)
    except Exception as e:
        logger.error("读取 audit_log_jsonl_mirror 失败，本次不写镜像: %s", e, exc_info=True)
        return False


# 模块级单例
_audit_logger: AuditLogger | None = None


def get_audit_logger() -> AuditLogger:
    global _audit_logger
    if _audit_logger is None:
        _audit_logger = AuditLogger()
    return _audit_logger


__all__ = [
    "AuditEntry",
    "AuditLogger",
    "chain_kwargs_for",
    "get_audit_logger",
    "get_chain_logger",
]
