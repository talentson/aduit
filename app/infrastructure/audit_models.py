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
这是有意留下的债，Phase 2 要把它拆成 `project_id` / `run_id` 两列。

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


class AuditEvent(Base):
    """防篡改审计轨迹。链式哈希的算法与约定见 `app/services/chain_audit.py`。

    `seq` 就是链的顺序本身：`prev_hash` 指向"seq-1 那一行"，所以并发写不会把链分叉
    （SQLite 单写锁让"分配 seq"与"读上一行"天然串行；PG 侧需要数据库级建议锁，已记
    docs/KNOWN_GAPS.md）。

    为什么 `sqlite_autoincrement=True`（修复轮 FIX-C）：普通的 `INTEGER PRIMARY KEY`
    分配的是 rowid，"取当前最大值 +1"，所以**删掉尾部那一行后，那个 seq 会被下一条
    事件重新用出去**。这就不只是 N47(a) 说的"尾部截断验不出来"，而是**悄悄替换**：
    攻击者删掉最新几行，应用继续写，链回到 `total=3 / ok=True`，最近一段轨迹已经被
    换掉了却毫无信号（评审篡改矩阵第 11 场景，实测）。AUTOINCREMENT 让计数器只增
    不减（回滚掉的 INSERT 除外 —— 那样才会造的洞，见 chain_audit 的 docstring），
    被删的 seq 就变成一个看得见的空洞，`verify_chain` 按断链处理。

    尾部截断（删掉最新一行后不再写）单看这张表依旧验不出来，那条局限仍在 N47(a)。
    """

    __tablename__ = "audit_events"
    __table_args__ = {"sqlite_autoincrement": True}

    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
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
