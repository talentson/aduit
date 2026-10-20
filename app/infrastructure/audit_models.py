"""审计结论与审计轨迹的持久化模型。

与 app/infrastructure/models.py 分文件：那个文件已 700+ 行，且这两张表写多读少、
生命周期独立。注意二者必须共用 app.infrastructure.database.Base，
并在 alembic/env.py 里显式 import 才会进入迁移元数据。

为什么需要这张表（Phase 1 Task 3）：围标串标 / 合规 / 检测结论此前只活在
app/api/bid_review.py 的模块级 dict 里，进程重启或崩溃即静默清零。审计结论是要
被追责的证据，必须可追溯，所以落库。

`project_id` 目前承载两种语义（docs/KNOWN_GAPS.md N42）：
  1. 调用方给了项目上下文时，它是真实项目 ID；
  2. 没有项目上下文时（bid_review 的历史 payload 就没有），它退化为
     **该运行/记录自身的 ID**（检测 ID、筛查 ID、记录 ID）。
这样 `list_findings(session, project_id=detection_id)` 才能成为历史端点的查找路径。
这是有意留下的债；**Phase 2 没有拆列**（判据与顺序见 KNOWN_GAPS.md 的 N42 与 N54 尾句：先拆列 → 再清孤儿 → 才谈加 FK），拆列属 Phase 3。

`audit_events` 是防篡改审计轨迹（Phase 1 Task 4 / docs/KNOWN_GAPS.md P1-1）：每行的
HMAC 覆盖自身全部字段 + 上一行的 hash，所以改内容、删中间行、换密钥都会让
`app/services/chain_audit.verify_chain()` 报 broken_at。建表在迁移
`2026_10_18_audit_events_chain` 里。
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _utcnow_naive() -> datetime:
    """UTC 但去掉 tzinfo —— 只给 `audit_events.ts` 用。

    列类型是 `DateTime`（不带 timezone=True），SQLite 读回来一定是 naive。
    如果默认值是 tz-aware 的 `_utcnow()`，写入侧与读回侧的 `isoformat()` 就不相等，
    而哈希体里正好用了这个串（`app/services/chain_audit._row_hash`），于是
    **每一条正常的链都会被验成篡改**（Task 4 裁定的 R2）。

    为什么不动 `_utcnow()`：`AuditFinding.created_at` 已经用它落过库，改默认值等于
    悄悄改掉 Task 3 已存的语义；R2 明确要求"留着 `_utcnow`，另加 naive 版本"。
    读回来依旧是 naive UTC，所以 `ts` 列的值在任何方言下都是同一个瞬间。
    """
    return datetime.now(UTC).replace(tzinfo=None)


class AuditFinding(Base):
    __tablename__ = "audit_findings"
    __table_args__ = (
        Index("ix_findings_project_module", "project_id", "module"),
        # created_at 只留这一个具名索引（评审 FIX-7）：列上再写 index=True 会
        # 让同一列建出两个索引（ix_audit_findings_created_at + ix_findings_created_at），
        # 纯写放大，而且 alembic check 会一直照着这份重复清单去比对 schema。
        Index("ix_findings_created_at", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    # 项目 ID；无项目上下文时为该运行/记录自身的 ID（见模块 docstring 与 N42）。
    # 列宽 36 与库里其它 ID 列一致：更长的入参由 finding_service 统一截断并留警告
    # （SQLite 静默截断、PostgreSQL 直接报错，评审 FIX-6），空值一律 ValueError。
    project_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    module: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(40), default="issue")
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    severity: Mapped[str] = mapped_column(String(10), default="medium", index=True)
    detail_json: Mapped[str] = mapped_column(Text, default="{}")
    # 真实来源：rule_engine / llm / hybrid / mock / unknown，取值由 finding_service
    # 的 ALLOWED_SOURCES 白名单把关，白名单外一律按 unknown 存（评审 FIX-5 / R6）
    source: Mapped[str] = mapped_column(String(20), default="rule_engine")
    # provider 名是运维可配的（manager 会给 fallback，settings 可以是 auto/自定义名），
    # 所以不按词表放行而是按形状校验：非空、≤本列宽度、只含 [A-Za-z0-9_.:-]，
    # 不合格才降级 unknown（修复轮 FIX-R2f）。列宽 20 就是形状校验的上限，两处必须一致。
    llm_provider: Mapped[str] = mapped_column(String(20), default="none")
    reviewed: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    # 复核的"谁/何时"（Task 5 修复轮 FIX-1）。为什么一个布尔不够：
    #   1. 审计产品里"已复核"是**证据**，证据必须说得出是谁在什么时候批的；
    #      只有 `reviewed=True` 时，N51 的复核流连"该找谁问责"都答不上来。
    #   2. 将来要表达"复核不通过/被改判"（reviewer 不同意一条 AI 结论时，
    #      今天只有"永远拦着"或"硬删行"两条路，而删除是 N43 说的无痕路径）。
    # 两列都可空：库里既允许存在"迁移前/DBA 手工置位"的行（`reviewed=True` 而
    # `reviewed_by IS NULL`），也允许从未复核的行；`reviewed_by` 用 String(36)
    # 与本表所有 ID 列同宽（超长值按 finding_service 的口径会截断，这里直接
    # 存 `user["id"]`，它就是 36 字符的 UUID）。
    # 注意没有加 index=True：查询门禁按 project_id + severity + reviewed 走，
    # 这两列只用于展示与留痕，加索引纯属写放大。
    reviewed_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class AuditSeqCounter(Base):
    """链号分配器（Phase 2 Task 6B / docs/KNOWN_GAPS.md N46）。

    为什么不用序列/自增：序列一旦发出号就不回来。2026-10-20 在真 PG 17.11 上实测过
    两遍，两遍都是同一件事：

    * `alembic check` 的原话是 `Detected sequence named 'audit_events_seq_seq' as
      owned by integer column 'audit_events(seq)', assuming SERIAL`；
    * 按 `[a1, a2, (a3 真回滚), a4]` 写四条，读回 `seqs = [1, 2, 4]`，`verify_chain`
      报 `ok=False / broken_at=4 / reason=seq_gap` —— 一个**不是删除造成**的空洞被读成
      "尾部被人删过"，而且是永久的假告警（真出篡改时也没有基线可比）。
      更糟的是写第 4 行时 `prev_hash` 已经按"读不到前驱"记成空串提交进库（N46 的另一半）。
    * 补一刀：把 `audit_events` 清空再写，首行拿到的仍是上一个水位之后的号
      （实测 `[5, 6, 8]`、`[9, 10, …]`）—— `DELETE` 都拨不回去。

    行内计数器的 `+1` 跟着事务走：事务回滚，那次 +1 一起退回去，于是两个引擎上
    "空洞 == 有行被删掉"这条推理都成立，`verify_chain` 见洞报断不再是误报。
    分配语句、以及 PG 侧的 `pg_advisory_xact_lock` 见
    `app/services/chain_audit.next_event_seq()`。

    `name` 是分配器的名字（今天是 `audit_events` 一个值）：留成键而不是单行表，
    是为了将来再有"必须连续、不许空洞"的链时不必再改表形状 —— 但**别**顺手把别的
    业务计数器塞进来，这张表的每一次分配都在审计链上留痕，语义不同。
    """

    __tablename__ = "audit_seq_counter"

    name: Mapped[str] = mapped_column(String(32), primary_key=True)
    # Python 侧默认 0，没有 server_default：值只由 `next_event_seq()` 的
    # `UPDATE … RETURNING` 写，库端不该再有第二个赋值来源。
    value: Mapped[int] = mapped_column(Integer, default=0)


class AuditEvent(Base):
    """防篡改审计轨迹。链式哈希的算法与约定见 `app/services/chain_audit.py`。

    `seq` 就是链的顺序本身：**由应用在同一事务里向 `audit_seq_counter` 取号**
    （`ChainAuditLogger.log()` → `next_event_seq()`，Phase 2 Task 6B），不再依赖库端
    自增；`prev_hash` 指向"seq-1 那一行"，所以并发写不会把链分叉 —— 前提是分配与
    读前驱这两步之间隔着数据库级的锁（PG 用 `pg_advisory_xact_lock`，SQLite 由单写锁
    串行化）。

    为什么 `sqlite_autoincrement=True` 还留着（FIX-C 的原意已被分配器取代）：
    普通 `INTEGER PRIMARY KEY` 分配的是 rowid（"当前最大值 +1"），删掉尾部那一行后
    那个号会被下一条**复用**，于是"删尾行 + 续写"成了悄悄替换（评审篡改矩阵第 11 场景，
    实测）。今天这条性质由 `audit_seq_counter` 保证 —— 它只被 `+1`，`DELETE` 碰不到它，
    所以被删的 seq 一定是个看得见的空洞；SQLite 的 AUTOINCREMENT 已经不参与分配
    （每行都显式带 seq），留着只是因为它**改不动**：SQLite 没有 `ALTER ... DROP
    AUTOINCREMENT`，要去掉只能重建表，而 N74 已经实测"被 dev 模式 create_all 碰过的
    SQLite 库跑不动 alembic upgrade head"，在一次链号修复里夹带重建整张审计表是拿
    存量库冒险。PG 侧的 SERIAL 就非去掉不可：那里的号是**发出去就不回来**的，
    留着一个会悄悄吃号的默认值，等于把 N46 的假告警留在原地。
    两个引擎现在的 DDL 差异（PG 无默认值、SQLite 保留 AUTOINCREMENT）都由
    `alembic check` 在各自引擎上 exit 0 钉住，见迁移 `2026_10_20_audit_seq_allocation`。
    """

    __tablename__ = "audit_events"
    __table_args__ = {"sqlite_autoincrement": True}

    # `autoincrement=False`：seq 是应用赋值的（见 `AuditSeqCounter` 与本类的 docstring）。
    # 这个旗标在 PG 上决定 DDL 会不会渲染成 SERIAL —— 留着它，`alembic check` 会在
    # 迁移把序列 drop 掉之后反过来提议"把 SERIAL 加回去"（实测过那条推理方向：
    # 6A 的 check 输出正是照这份模型声明认下 `audit_events_seq_seq` 的）。
    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    # naive UTC，理由见 _utcnow_naive()（R2 的时区陷阱）。
    ts: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive, index=True)
    action: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    username: Mapped[str | None] = mapped_column(String(100), nullable=True)
    resource: Mapped[str] = mapped_column(String(200), default="")
    path: Mapped[str] = mapped_column(String(300), default="")
    method: Mapped[str] = mapped_column(String(10), default="")
    status_code: Mapped[int] = mapped_column(Integer, default=200)
    # 变长上下文全折进这里：ip / user_agent / request_id / duration_ms 以及原 JSONL
    # 记录的 extra（R3：这几项今天就在写，落库时不能丢）。payload 已在哈希体内。
    payload_json: Mapped[str] = mapped_column(Text, default="{}")
    prev_hash: Mapped[str] = mapped_column(String(64), default="")
    # NOT NULL 但默认空串：写链要两趟 flush（先 INSERT 拿到自增 seq，再回填 hash），
    # 没有 default 时第一趟 INSERT 直接撞 NOT NULL 约束。两趟在同一事务里完成，
    # 所以提交后库里不存在空 hash 的行。
    hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
