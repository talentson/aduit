"""审计结论读写服务 —— 结论只在这里进库、出库。

背景（Phase 1 Task 3）：bid_review 的围标/合规/检测结论此前存放在模块级 dict 里，
重启即全部丢失。本服务把结论落到 `audit_findings` 表，并提供最小的读写面。

`project_id` 语义提醒（docs/KNOWN_GAPS.md N42）：它要么是真实项目 ID，要么在调用方
没有项目上下文时退化为"该运行/记录自身的 ID"（检测 ID、筛查 ID、记录 ID）。
`find_findings_by_ref()` 就是为了在这种双含义列上把历史端点找回来的唯一入口，
Phase 2 拆出 `run_id` 之后它应当被删掉。该列是 String(36)：超长值在 SQLite 上被
静默截断、在 PostgreSQL 上直接报错，所以写入前由 `_normalize_project_id()` 统一
截断并留警告（两后端行为一致）；空白值一律 ValueError，因为一个空句柄等于把结论
归档到谁也查不回来的键上。

来源标记（R6 / 评审 FIX-5）：`source` 描述结论**实际**出自哪里。规则引擎产出必须是
`rule_engine` + `llm_provider="none"`，绝不允许伪造成 llm/hybrid。白名单之外的值不洗白、
也不回退到别的取值，一律降级成 `unknown` 并 `logger.warning` —— 服务不替调用方圆场。

信封行（R5 / 评审 FIX-2）：`kind="detection_run"` 的那一行**不是审计结论**，而是一次
检测运行的历史响应载体（summary / risk_score 靠它原样还原）。`ENVELOPE_KINDS` 是判定
"什么算信封"的唯一口径；`list_findings()` 默认把它排除在外，否则一次检测会被数成
N+1 条结论，`/api/v1/findings` 的合计也就和一直按 kind 过滤的 bid_review 对不上。
显式传 `kind` 时以调用方的过滤为准（bid_review 全部读取点都显式给 kind，行为不变）。
"""
from __future__ import annotations

import json
from typing import Any, cast

from sqlalchemy import delete, or_, select
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.infrastructure.audit_models import AuditFinding

logger = get_logger("audit.finding_service")

# 历史响应里携带"运行/记录编号"的字段名（按优先级），用于 N42 那套退化查找
_REF_DETAIL_KEYS = ("detection_id", "screening_id", "record_id", "check_id", "run_id", "id")

# 信封 kind：一次运行的元数据行，不是审计结论本身（R5）。判定口径只有这一处。
ENVELOPE_KINDS: frozenset[str] = frozenset({"detection_run"})

# 结论来源白名单（R6 / 评审 FIX-5）：只承认应用里真实存在过的取值。
# "unknown" 不是新造的词 —— 它是 analyze_document() 在模型服务之前的初始取值。
ALLOWED_SOURCES: frozenset[str] = frozenset({"rule_engine", "llm", "hybrid", "mock", "unknown"})
# provider 词表同样取自既有实现：app/infrastructure/llm/manager.py 的 last_provider
# 只会是 none / mock / openai / ollama / deepseek / unknown（getattr 兜底即 unknown）。
ALLOWED_LLM_PROVIDERS: frozenset[str] = frozenset(
    {"none", "mock", "openai", "ollama", "deepseek", "unknown"}
)

# 读取分页的硬上限（评审 FIX-3：做成可单测的纯函数，而不是只在端到端里"顺便"验证）
MAX_LIST_LIMIT = 500
# 按编号查找时的默认页宽；删除走无上限的谓词删除，不受这个数影响（评审 FIX-1）
DEFAULT_REF_LIMIT = 200
# audit_findings.project_id 的列宽（与模型、迁移一致）
PROJECT_ID_MAX_LEN = 36


def _clamp_limit(limit: int) -> int:
    """把调用方给的 limit 收进 `[1, MAX_LIST_LIMIT]`。

    两端都要夹：上界是简报规定的 500；下界是因为 SQLite 把 `LIMIT -1` 当作
    "无限制"，负数会悄悄退化成全表扫描。
    """
    return max(1, min(int(limit), MAX_LIST_LIMIT))


def _normalize_project_id(project_id: str | None) -> str:
    """project_id 非空且不超列宽；超长则截断（两后端一致）并留警告。"""
    raw = str(project_id if project_id is not None else "").strip()
    if not raw:
        raise ValueError(
            "project_id 不能为空：audit_findings.project_id 是 NOT NULL，"
            "且无项目上下文时它同时充当该运行/记录的句柄（N42）"
        )
    if len(raw) > PROJECT_ID_MAX_LEN:
        logger.warning(
            "project_id 超长，已按列宽截断存储（原长度 %d，截断为 %d，前缀 %r）",
            len(raw),
            PROJECT_ID_MAX_LEN,
            raw[:8],
        )
        return raw[:PROJECT_ID_MAX_LEN]
    return raw


def _clean_source(value: Any, *, default: str = "rule_engine") -> str:
    """来源必须落在白名单里；编出来的值降级为 unknown，绝不写成 rule_engine。"""
    v = str(value or "").strip().lower()
    if not v:
        return default
    if v in ALLOWED_SOURCES:
        return v
    logger.warning("未知结论来源 %r，按 unknown 存储", value)
    return "unknown"


def _clean_llm_provider(value: Any, *, default: str = "none") -> str:
    """provider 同理：不认识的字符串原样存等于替调用方背书。"""
    v = str(value or "").strip().lower()
    if not v:
        return default
    if v in ALLOWED_LLM_PROVIDERS:
        return v
    logger.warning("未知 LLM provider %r，按 unknown 存储", value)
    return "unknown"


def _dumps(value: Any) -> str:
    """detail 一律存 JSON 文本。default=str 兜住无法序列化的对象，
    免得一个 odd 值把整批结论的写入打成 500（丢的比留下的多）。"""
    return json.dumps(value, ensure_ascii=False, default=str)


def _like_pattern(ref: str) -> str:
    """把 ref 拼成"JSON 里以独立字符串出现"的 LIKE 模式，并转义 LIKE 通配符。

    不转义的话，一个含 `%` 的编号会匹配到别人的结论行 —— 读取侧还有解析后的精确
    比对兜底，删除侧是整批硬删除，必须在这里就把通配符钉死。
    """
    escaped = ref.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f'%"{escaped}"%'


def finding_detail(row: AuditFinding) -> dict[str, Any]:
    """把 detail_json 解析回 dict；坏数据返回 {} 并留警告，绝不静默。"""
    raw = row.detail_json or "{}"
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as e:
        logger.warning(
            "audit_findings.detail_json 解析失败，按空 detail 处理: id=%s module=%s kind=%s err=%s",
            row.id,
            row.module,
            row.kind,
            e,
        )
        return {}
    if not isinstance(parsed, dict):
        logger.warning(
            "audit_findings.detail_json 不是对象，按空 detail 处理: id=%s module=%s kind=%s",
            row.id,
            row.module,
            row.kind,
        )
        return {}
    return parsed


def legacy_payload(row: AuditFinding) -> dict[str, Any]:
    """把一行还原成 bid_review 历史上的响应形状（R5）。

    原则：payload 原样存、原样还。R5 写的表达式是
    `{**detail, "id": row.id, "created_at": row.created_at.isoformat()}`，
    但串标/合规审查记录本身的 payload 里就带 `id`（形如 `cr-20261018100000`），
    那才是客户端拿去 GET/DELETE 的句柄 —— 直接覆盖成 uuid 会让响应里的 ID 变成
    查不回来的值。所以这里 `id` 只在 payload 没有该键时才用行 ID 兜底，并始终
    额外暴露 `finding_id`（audit_findings 主键），两者都看得见。
    """
    payload = dict(finding_detail(row))
    payload.setdefault("id", row.id)
    payload["finding_id"] = row.id
    payload["created_at"] = row.created_at.isoformat() if row.created_at else None
    return payload


def _new_finding(
    *,
    project_id: str | None,
    module: str,
    kind: str,
    title: str,
    severity: Any,
    detail: Any,
    source: Any,
    llm_provider: Any,
    created_by: str | None,
) -> AuditFinding:
    """`AuditFinding` 的唯一构造路径（评审 FIX-4）。

    列宽裁剪、project_id 规范化、来源白名单都只在这里做一次，
    `record_findings()` 与 `record_raw_finding()` 共用，避免两条写路径的校验
    口径随时间分叉。
    """
    return AuditFinding(
        project_id=_normalize_project_id(project_id),
        module=str(module)[:40],
        kind=str(kind)[:40],
        title=str(title)[:300],
        severity=str(severity or "medium").lower()[:10],
        detail_json=_dumps(detail),
        source=_clean_source(source),
        llm_provider=_clean_llm_provider(llm_provider),
        created_by=created_by,
    )


async def record_findings(
    session: AsyncSession,
    *,
    project_id: str,
    module: str,
    kind: str,
    items: list[dict[str, Any]],
    source_meta: dict[str, Any] | None = None,
    user_id: str | None = None,
) -> list[str]:
    """把一次分析的结论落库。空 title 的条目直接丢弃，不静默写入垃圾行。"""
    meta = source_meta or {}
    # 先校验再进循环：一个空/超长的归档键不该让批次写到一半才报错
    pid = _normalize_project_id(project_id)
    ids: list[str] = []
    for item in items:
        title = str(item.get("issue") or item.get("title") or "").strip()
        if not title:
            logger.warning(
                "结论条目缺少标题，已丢弃不落库: project_id=%s module=%s kind=%s keys=%s",
                pid,
                module,
                kind,
                sorted(item.keys()),
            )
            continue
        row = _new_finding(
            project_id=pid,
            module=module,
            kind=kind,
            title=title,
            severity=item.get("severity"),
            detail=item,
            source=item.get("source") or meta.get("source") or "rule_engine",
            llm_provider=meta.get("llm_provider") or "none",
            created_by=user_id,
        )
        session.add(row)
        await session.flush()
        ids.append(row.id)
    return ids


async def record_raw_finding(
    session: AsyncSession,
    *,
    project_id: str,
    module: str,
    kind: str,
    title: str,
    detail: dict[str, Any],
    severity: str = "medium",
    source_meta: dict[str, Any] | None = None,
    user_id: str | None = None,
) -> str:
    """落单条"信封行"：`detail` 原样进 detail_json，标题与 payload 分离。

    `record_findings()` 从 item 里取标题，所以整个 payload 会被当成 item、并被迫
    多出 issue/title 键；而 bid_review 的检测运行、跨项目筛查、审查记录这类响应
    必须逐键还原成历史形状，不能多一个键也不能少一个键。这类行走本函数。
    """
    meta = source_meta or {}
    pid = _normalize_project_id(project_id)
    clean_title = str(title or "").strip()
    if not clean_title:
        logger.warning("信封行标题为空，使用 module/kind 兜底: project_id=%s module=%s kind=%s", pid, module, kind)
        clean_title = f"{module}/{kind}"
    row = _new_finding(
        project_id=pid,
        module=module,
        kind=kind,
        title=clean_title,
        severity=severity,
        detail=detail,
        source=meta.get("source") or "rule_engine",
        llm_provider=meta.get("llm_provider") or "none",
        created_by=user_id,
    )
    session.add(row)
    await session.flush()
    return row.id


async def list_findings(
    session: AsyncSession,
    *,
    project_id: str | None = None,
    module: str | None = None,
    kind: str | None = None,
    limit: int = 100,
    include_envelopes: bool = False,
) -> list[AuditFinding]:
    """按 project_id / module / kind 过滤，新的在前。

    `kind` 是 R5 追加的过滤维度：检测运行（detection_run 信封）与检测结论
    （detection 行）必须能分开取，否则重启后既还原不了历史响应，也列不出结论。

    `include_envelopes`（评审 FIX-2）：默认 False —— 不点名 kind 时只给**结论**，
    信封行（`ENVELOPE_KINDS`）不进列表，这样"一次检测"不会被数成 N+1 条结论。
    显式传 `kind` 时以该过滤为准（哪怕点的是信封 kind），bid_review 的读取点
    全部显式给 kind，行为与改造前一致。要一次拿到全部行请传 `include_envelopes=True`。
    """
    stmt = (
        select(AuditFinding)
        .order_by(AuditFinding.created_at.desc(), AuditFinding.id.desc())
        .limit(_clamp_limit(limit))
    )
    if project_id:
        stmt = stmt.where(AuditFinding.project_id == project_id)
    if module:
        stmt = stmt.where(AuditFinding.module == module)
    if kind:
        stmt = stmt.where(AuditFinding.kind == kind)
    elif not include_envelopes:
        stmt = stmt.where(AuditFinding.kind.not_in(tuple(ENVELOPE_KINDS)))
    return list((await session.scalars(stmt)).all())


async def find_findings_by_ref(
    session: AsyncSession,
    *,
    module: str,
    ref: str | None,
    kinds: tuple[str, ...] | list[str] | None = None,
    limit: int = DEFAULT_REF_LIMIT,
) -> list[AuditFinding]:
    """按历史响应里的"运行/记录编号"找回结论行。

    两步查找，因为 project_id 这一列今天承载两种含义（N42）：
      1. 写入时没有项目上下文 → ref 就被当作 project_id 存下，精确命中；
      2. 写入时带了真实 project_id → 只能从 detail_json 里把编号捞出来
         （LIKE 预筛 + 解析后精确比对，避免子串误命中）。

    `ref` 为空时返回空列表 —— 绝不能退化成"返回全部"，那等于把别人的结论给调用方。
    本函数是"按句柄取回一次运行"，信封行属于这次运行，所以它不受
    `list_findings()` 的默认排除影响（内部固定 `include_envelopes=True`）。
    """
    if not ref or not str(ref).strip():
        return []
    ref = str(ref).strip()
    kind_set = set(kinds) if kinds else None
    direct = await list_findings(session, module=module, project_id=ref, limit=limit, include_envelopes=True)
    matched = [row for row in direct if kind_set is None or row.kind in kind_set]
    if matched:
        return matched

    stmt = (
        select(AuditFinding)
        .where(AuditFinding.module == module)
        .where(AuditFinding.detail_json.like(_like_pattern(ref), escape="\\"))
        .order_by(AuditFinding.created_at.desc(), AuditFinding.id.desc())
        .limit(_clamp_limit(limit))
    )
    if kind_set:
        stmt = stmt.where(AuditFinding.kind.in_(kind_set))
    rows = list((await session.scalars(stmt)).all())
    hits: list[AuditFinding] = []
    for row in rows:
        detail = finding_detail(row)
        if any(detail.get(key) == ref for key in _REF_DETAIL_KEYS):
            hits.append(row)
    return hits


async def delete_findings_by_ref(
    session: AsyncSession,
    *,
    module: str,
    ref: str | None,
    kinds: tuple[str, ...] | list[str] | None = None,
) -> int:
    """按编号硬删除该运行的全部行，返回真正删除的条数。

    删除**不**走 `find_findings_by_ref()` 的分页（评审 FIX-1）：旧实现继承了
    查找侧的 `limit=200`，一次运行超过 200 条结论时只删掉一页，而信封行已经没了
    —— 剩下的行再也查不回来，成了库里的孤儿。这里改成一条无上限的谓词删除，
    谓词就是那两步查找的并集：

        module = :module AND (project_id = :ref OR detail_json LIKE '%"ref"%')
        [AND kind IN (:kinds)]

    用并集而不是"先精确命中就短路"，正是为了让"按真实 project_id 归档、
    detail 里带运行编号"的那些结论也一起被清掉。LIKE 模式转义了 `%`/`_`，
    一个编号只会删掉写着它自己的行。

    硬删除一条已落库的审计结论且不留痕迹，是合规隐患（R5 / KNOWN_GAPS.md N43）：
    正解是 Task 5 的 reviewed/审批流程，这里刻意不新增软删除列，只保持今天的 API 行为。
    """
    if not ref or not str(ref).strip():
        logger.warning("拒绝按空编号删除结论行: module=%s kinds=%s", module, kinds)
        return 0
    ref = str(ref).strip()
    stmt = (
        delete(AuditFinding)
        .where(AuditFinding.module == module)
        .where(
            or_(
                AuditFinding.project_id == ref,
                AuditFinding.detail_json.like(_like_pattern(ref), escape="\\"),
            )
        )
    )
    if kinds:
        stmt = stmt.where(AuditFinding.kind.in_({str(k) for k in kinds}))
    # fetch：先按同一谓词把主键捞出来做会话同步，不让 evaluate 去猜 LIKE 语义
    result = cast("CursorResult[Any]", await session.execute(stmt, execution_options={"synchronize_session": "fetch"}))
    await session.flush()
    deleted = int(result.rowcount or 0)
    logger.info("按编号删除结论行: module=%s ref=%s kinds=%s deleted=%s", module, ref, kinds, deleted)
    return deleted
