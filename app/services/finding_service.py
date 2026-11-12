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

来源标记（R6 / 评审 FIX-5 / 修复轮 FIX-R2f）：`source` 描述结论**实际**出自哪里，
它是闭集词表，所以继续用白名单把守 —— 白名单外的值不洗白、也不回退到别的取值，
一律降级成 `unknown` 并 `logger.warning`（服务不替调用方圆场）。
`llm_provider` 反过来：provider 名是运维可配的（`manager.py` 会给出 `fallback`，
`settings.llm_provider` 可以是 `auto` 或自定义名），把它压成固定词表会在 LLM 结论
落库那天把真实 provider 说成 `unknown`，所以这里只校验**形状**（非空、≤列宽 20、
`^[A-Za-z0-9_.:-]+$`），形状不合的才警告后存 `unknown`。

信封行（R5 / 评审 FIX-2）：`kind="detection_run"` 的那一行**不是审计结论**，而是一次
检测运行的历史响应载体（summary / risk_score 靠它原样还原）。`ENVELOPE_KINDS` 是判定
"什么算信封"的唯一口径；`list_findings()` 默认把它排除在外，否则一次检测会被数成
N+1 条结论，`/api/v1/findings` 的合计也就和一直按 kind 过滤的 bid_review 对不上。
显式传 `kind` 时以调用方的过滤为准（bid_review 全部读取点都显式给 kind，行为不变）。

删除与读取同判据（修复轮 FIX-R2a）：`detail_json` 上的 LIKE 只能当**候选预筛**，
命中与否一律交给 `_row_carries_ref()` 精确复核。修复轮 1 把删除谓词改成无上限的
并集（为了不再被 200 页宽截断），却没有把读取侧的复核一起搬过去，于是
`DELETE /records/completed` 会匹配每一条写着 `"status": "completed"` 的信封、
`ref=medium/high` 会匹配别人家的结论行 —— 一次请求就毁掉无关运行的审计结论。

严重度词表（Task 5 修复轮 FIX-2 / FIX-3）：`SEVERITY_ALIASES` 是本仓库里**唯一**一份
"什么算 high"的口径，写入侧 `normalize_severity()` 与读取/门禁侧
`HIGH_SEVERITY_VALUES` 都从它派生。背景是仓库里同时存在两种方言 ——
`app/services/bid_collusion.py` 产出中文（重大/重要/一般），而正式报告门禁只认字面量
`"high"`，于是**中文的高危结论一路放行、英文的 medium 都能把人拦半天**；
`app/api/analysis.py:382` 与 `report_generation_service.py:711-718` 早就把 重大 当 high，
这里只是把三处各自理解的同一件事收敛成一份表。库里存的永远是 canonical 英文 token
（`severity` 列与 `/api/v1/findings` 的过滤、展示都按它走），中文只作为**入参**被接受。
"""
from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import delete, or_, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.infrastructure.audit_models import AuditFinding

logger = get_logger("audit.finding_service")

# 历史响应里携带"运行/记录编号"的字段名（按优先级），用于 N42 那套退化查找
_REF_DETAIL_KEYS = ("detection_id", "screening_id", "record_id", "check_id", "run_id", "id")

# 信封 kind：一次运行的元数据行，不是审计结论本身（R5）。判定口径只有这一处，
# bid_review 里的 `_RUN_KINDS` 与各处 `kind=` 都从 `ENVELOPE_KIND` 派生（FIX-R2e），
# 两个文件对"什么算信封"不可能再各说各话。
ENVELOPE_KIND: str = "detection_run"
ENVELOPE_KINDS: frozenset[str] = frozenset({ENVELOPE_KIND})

# 结论来源白名单（R6 / 评审 FIX-5）：只承认应用里真实存在过的取值。
# "unknown" 不是新造的词 —— 它是 analyze_document() 在模型服务之前的初始取值。
ALLOWED_SOURCES: frozenset[str] = frozenset({"rule_engine", "llm", "hybrid", "mock", "unknown"})
# provider 不建词表（FIX-R2f）：它是运维可配的，词表会把 `fallback` / `auto` /
# 自定义名洗成 unknown，等于把真实来源说成不明。改为按形状校验 ——
# 长度上限取列宽 String(20)，字符集限定为 provider 名实际会用到的 ASCII 形状。
LLM_PROVIDER_MAX_LEN = 20
_PROVIDER_SHAPE_RE = re.compile(r"^[A-Za-z0-9_.:-]+$")

# 读取分页的硬上限（评审 FIX-3：做成可单测的纯函数，而不是只在端到端里"顺便"验证）
MAX_LIST_LIMIT = 500
# 按编号查找时的默认页宽；删除走无上限的候选集 + 按 ID 分批，不受这个数影响（评审 FIX-1）
DEFAULT_REF_LIMIT = 200
# audit_findings.project_id 的列宽（与模型、迁移一致）
PROJECT_ID_MAX_LEN = 36
CREATED_BY_MAX_LEN = 36  # audit_findings.created_by 的列宽（String(36)）
# 按 ID 分批删除时的块大小：一次 `IN (...)` 的变量数有上限（SQLite 旧版本 999），
#  PostgreSQL 的占位符数量也会随块大小线性增长，所以分块而不是一条巨型 IN。
DELETE_CHUNK_SIZE = 500

# ─── 严重度词表（Task 5 修复轮 FIX-2 / FIX-3：**唯一**一份）───
# 为什么必须只有一份：本仓库今天同时存在两种方言 —— `bid_collusion.py` 产出
# **中文**（重大/重要/一般，如 :328/:341/:354/:367/:403/:431），而
# `report_gate.py` 只认字面量 `"high"`。评审 [proved]：两条串标结论（"IP 相同"=重大、
# "保证金同源"=重要）的项目**照样能出正式报告**，而一条英文 high 却把人拦死 ——
# 门禁拦错了东西、放出了危险的东西。仓库里另有两处早就把 重大 当 high
# （`app/api/analysis.py:382`、`app/services/report_generation_service.py:711-718`），
# 所以这不是新口径，是把已经存在的口径收敛成一份。
#
# 取值一律**存成 canonical 英文 token**：`audit_findings.severity` 是 Task 3 的列，
# 门禁与 `/api/v1/findings` 的过滤/展示都读它；把中文原样存进去等于再造一次方言。
SEVERITY_HIGH: str = "high"
SEVERITY_MEDIUM: str = "medium"
SEVERITY_LOW: str = "low"
DEFAULT_SEVERITY: str = SEVERITY_MEDIUM

SEVERITY_ALIASES: dict[str, str] = {
    SEVERITY_HIGH: SEVERITY_HIGH,
    "高": SEVERITY_HIGH,
    "重大": SEVERITY_HIGH,
    "严重": SEVERITY_HIGH,
    SEVERITY_MEDIUM: SEVERITY_MEDIUM,
    "中": SEVERITY_MEDIUM,
    "重要": SEVERITY_MEDIUM,
    "较大": SEVERITY_MEDIUM,
    SEVERITY_LOW: SEVERITY_LOW,
    "低": SEVERITY_LOW,
    "一般": SEVERITY_LOW,
    "轻微": SEVERITY_LOW,
}

# 一个 canonical 级别对应哪些字面量。**门禁读的是库里已经存在的行**，所以它按这张
# 表反查（`severity IN (...)`）而不是 `== "high"`：老形状的行（写在归一化之前、
# 或绕过本服务直接落库的行）存的就是中文原文，只比 `"high"` 会把它们放过去。
SEVERITY_VALUES_BY_LEVEL: dict[str, frozenset[str]] = {
    level: frozenset(raw for raw, canon in SEVERITY_ALIASES.items() if canon == level)
    for level in (SEVERITY_HIGH, SEVERITY_MEDIUM, SEVERITY_LOW)
}
HIGH_SEVERITY_VALUES: frozenset[str] = SEVERITY_VALUES_BY_LEVEL[SEVERITY_HIGH]


def normalize_severity(value: Any) -> str:
    """把任何来源的严重度收成 canonical token（FIX-2 + FIX-3 的写入口径）。

    规则，一条都不含糊：

    * **大小写与首尾空白**不参与判断：`"High"`、`"  HIGH  "` 都是 `high`。
    * 空值（None / ""）＝ 没给，落 `medium`，**不 warning**：这与改造前
      `str(severity or "medium")` 的行为一致，一个可选字段的缺省值不是异常。
    * 词表外的值（`"critical"`、`"灭顶之灾级"`、`"高风险!!"`）落 `medium` **并 warning**。
      为什么不放行原文：`severity` 是门禁的判据，而调用方能决定它 ——
      评审 Critical #2 说的正是"锁是能被铸出来的"。这里也**不**把它升格成 high：
      一个客户端想要拦人，写 `"high"` 就够了，升格等于把猜测当证据。
    * 返回值一定来自 `SEVERITY_ALIASES` 的值集，长度 ≤ 6，落在列宽 String(10) 内。
    """
    raw = str(value if value is not None else "").strip()
    if not raw:
        return DEFAULT_SEVERITY
    canonical = SEVERITY_ALIASES.get(raw.lower())
    if canonical is None:
        logger.warning(
            "未知严重度 %r 不在词表里，按 %r 存储；可识别的取值：%s",
            value,
            DEFAULT_SEVERITY,
            "/".join(sorted(SEVERITY_ALIASES)),
        )
        return DEFAULT_SEVERITY
    return canonical


def _clamp_limit(limit: int) -> int:
    """把调用方给的 limit 收进 `[1, MAX_LIST_LIMIT]`。

    两端都要夹：上界是简报规定的 500；下界是因为 SQLite 把 `LIMIT -1` 当作
    "无限制"，负数会悄悄退化成全表扫描。
    """
    return max(1, min(int(limit), MAX_LIST_LIMIT))


def _normalize_creator_id(created_by: str | None) -> str:
    """结论必须有**产出者**：空 / 纯空白一律拒绝落库（D5 V1）。

    为什么这道闸必须在这里而不是端点里：`app/api/findings.py` 那条
    "产出者不得批准自己产出的结论"（403）比的是 `created_by == 当前用户`。
    一行没有产出者的结论让那句话**永远不会触发** —— 同一个 admin 建不出它却能批它，
    正式文书门禁就此退化成"我自己批我自己"。今天产品的四个写入点都带归属（D5 实测
    12 行 / 0 行无归属），所以这不是正在发生的漏洞，而是**一个忘了传参就会打开的缝**：
    `record_findings()` / `record_raw_finding()` 的 `user_id` 默认值是 `None`，
    而 `_new_finding()` 原来是原样写下去的。归档键有 `_normalize_project_id()`，
    产出者从今天起有它。列宽超长**一律拒绝**（复审 N-R1-3）：这与 `project_id` 的
    "截断 + 警告"故意不同 —— 归档键截断只影响检索，身份截断影响授权。

    ⚠️ 这只关住了**产品写入**。库端 `created_by` 至今是 nullable、无外键、无 CHECK，
    所以 DBA 手写/导入脚本仍可造出无产出者的行 —— 那部分记在 `.superpowers/d5/verify/`
    的 R1（要闭合得有迁移，不在本轮预算里）。
    """
    raw = str(created_by if created_by is not None else "").strip()
    if not raw:
        raise ValueError(
            "created_by 不能为空：每条审计结论都必须有产出者，否则『产出者≠批准者』"
            "（app/api/findings.py 的 403）与正式文书的人工复核前提都不成立"
        )
    if len(raw) > CREATED_BY_MAX_LEN:
        raise ValueError(
            f"created_by 超过列宽 {CREATED_BY_MAX_LEN}（实际 {len(raw)}，前缀 {raw[:8]!r}）："
            "产出者是**身份**，不是文本 —— `app/api/findings.py` 的 403 拿它和当前用户逐个字符比，"
            "截断会让『产出者批准自己』这一支永远不触发（同一个人在库里变成另一个人）。"
            "`User.id` 是 String(36)，所以合法调用不可能走到这里；走到就说明调用点错了。"
            "这里与 `project_id` 的『截断 + 警告』**故意不同**：归档键截断只影响检索，"
            "身份截断影响授权。"
        )
    return raw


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


def normalize_filter(value: str | None) -> str | None:
    """把读取侧的过滤值收成与写入侧同口径的形式（FIX-R2d）。

    写入走 `_normalize_project_id()`（strip 后入库），过滤值过去原样比较，
    于是 `"  <uuid>  "` 存得进去却查不到自己。这里 strip；**空白等于不过滤**，
    绝不抛错 —— 过滤条件是可选的，一个手抖的空格不该让查询失败，
    更不该让调用方以为"这个库是空的"。

    端点侧（`app/api/findings.py`）与本模块的 `list_findings()` 共用它，
    保证"生效的过滤"和"响应 meta 里回显的过滤"是同一个值。
    """
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned or None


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
    """provider 按**形状**校验，不按词表（FIX-R2f）。

    `source` 是闭集（结论实际出自哪一类引擎），继续走白名单；provider 名却是运维
    可配的：`manager.py:196` 在走 fallback 时给出 `"fallback"`，`settings.llm_provider`
    可以是 `"auto"` 或任意自定义名。用白名单卡它，LLM 结论接入 `audit_findings` 那天
    就会把真实 provider 洗成 `"unknown"` —— 那是把来源说错，不是保守。
    形状不合格（空、超列宽、含空格/中文等）仍然警告后存 unknown：那种值确实是垃圾。
    """
    if value is None:
        return default
    v = str(value).strip()
    if not v or len(v) > LLM_PROVIDER_MAX_LEN or not _PROVIDER_SHAPE_RE.fullmatch(v):
        logger.warning(
            "未知 LLM provider %r（不符合命名形状：非空、≤%d 字符、只含 [A-Za-z0-9_.:-]），按 unknown 存储",
            value,
            LLM_PROVIDER_MAX_LEN,
        )
        return "unknown"
    return v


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


def _row_carries_ref(row: AuditFinding, ref: str) -> bool:
    """这一行是否**真的**写着这个编号 —— 读取与删除共用的唯一判据（FIX-R2a）。

    编号只有两种存在形式：
      1. 它就是归档键（`project_id`，无项目上下文时等于运行/记录自身的 ID，N42）；
      2. 它写在 detail 的某个编号字段（`_REF_DETAIL_KEYS`）上。

    `detail_json` 上的 LIKE 只是把候选集缩小（文本列没法索引），命中与否一律以
    解析后的精确比对为准。把 LIKE 的预筛结果直接当成删除依据会出事：每条信封都写
    `"status": "completed"`、每条结论都写 `"severity": "medium"`，于是
    `DELETE /records/completed` 一次就毁掉无关运行的整批结论（修复轮 1 的 Critical，
    re-review 已用真接口复现）。删除和读取必须走这同一个函数，两条路不会再漂移。
    """
    if ref and row.project_id == ref:
        return True
    detail = finding_detail(row)
    return any(detail.get(key) == ref for key in _REF_DETAIL_KEYS)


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

    列宽裁剪、project_id 规范化、来源白名单、严重度归一都只在这里做一次，
    `record_findings()` 与 `record_raw_finding()` 共用，避免两条写路径的校验
    口径随时间分叉。

    `severity` 走 `normalize_severity()`（修复轮 FIX-2）：这一列是 Task 5 门禁的判据，
    而它的值今天来自请求体（`bid_review._record_severity` 读 `body["severity"]`）。
    原样存下去 = 任何调用方都能凭一个词把某个项目的正式文书拦住（评审 Critical #2）。
    """
    return AuditFinding(
        project_id=_normalize_project_id(project_id),
        module=str(module)[:40],
        kind=str(kind)[:40],
        title=str(title)[:300],
        severity=normalize_severity(severity),
        detail_json=_dumps(detail),
        source=_clean_source(source),
        llm_provider=_clean_llm_provider(llm_provider),
        created_by=_normalize_creator_id(created_by),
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

    过滤值一律先 strip（FIX-R2d）：写入侧的 `_normalize_project_id()` 会 strip，
    读取侧过去不 strip，于是带空格的 project_id 存得进去却查不到自己的行。
    strip 后为空（含纯空白）等于**没给这个过滤条件**，不抛错、也不查空。
    超长值仍按写入侧口径处理：库里存的是截断后的 36 字符，过滤时也要传那个形式。
    """
    clean_project_id = normalize_filter(project_id)
    clean_module = normalize_filter(module)
    clean_kind = normalize_filter(kind)
    stmt = (
        select(AuditFinding)
        .order_by(AuditFinding.created_at.desc(), AuditFinding.id.desc())
        .limit(_clamp_limit(limit))
    )
    if clean_project_id:
        stmt = stmt.where(AuditFinding.project_id == clean_project_id)
    if clean_module:
        stmt = stmt.where(AuditFinding.module == clean_module)
    if clean_kind:
        stmt = stmt.where(AuditFinding.kind == clean_kind)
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
    # LIKE 只是预筛，是否真属于这个编号由 _row_carries_ref() 说了算（与删除侧同一个判据）
    return [row for row in rows if _row_carries_ref(row, ref)]


async def delete_findings_by_ref(
    session: AsyncSession,
    *,
    module: str,
    ref: str | None,
    kinds: tuple[str, ...] | list[str] | None = None,
) -> int:
    """按编号硬删除该运行的全部行，返回真正删除的条数。

    两步走，两步都缺一不可（评审 FIX-1 + 修复轮 FIX-R2a）：

    1. **取候选集，不带 limit**。谓词是那两步查找的并集：

           module = :module AND (project_id = :ref OR detail_json LIKE '%"ref"%')
           [AND kind IN (:kinds)]

       必须有 `project_id = :ref` 之外的 LIKE 分支，才能清掉"按真实 project_id 归档、
       detail 里写着运行编号"的结论行；必须**没有** limit，才不会再像旧实现那样
       只删掉一页、把剩下的行变成再也查不回来的孤儿（一次运行 200+ 条结论是常态）。

    2. **在 Python 里按编号键复核**。LIKE 匹配的是整份 detail 文档，而信封都写
       `"status": "completed"`、结论都写 `"severity": "medium"`/`"high"`，
       `project_id` 那一支又能拿一个真实项目 UUID 抹掉整个项目的行 —— 所以候选集
       只是"可能相关"，真正删不删由 `_row_carries_ref()` 判断（与读取侧同一个函数，
       两条路不会漂移），命中的行 ID 攒成显式列表后按 `DELETE_CHUNK_SIZE` 分批删除。

    修复轮 1 在这一步只做了第 1 步，于是
    `DELETE /api/v1/bid-review/records/completed` 返回 200 并毁掉了两次无关检测的
    信封行（re-review 对活接口复现）。别再往这里加"整份文档的子串匹配即删除"的短路。

    候选集会随 ref 的通用程度膨胀（一个 `%` 都不带的常见词能命中全模块），所以这里
    **取的是整行而不只是 ID** —— 第 2 步的复核要读 `detail_json` 和 `project_id`，
    只取 ID 就得回表再查一趟。筛出的命中 ID 列表**在同一事务里**按
    `DELETE_CHUNK_SIZE` 分批删除，不留"取到候选却没删完"的中间状态。
    代价如实记在这里：整行装载会随候选数吃内存，而给它重新加上 limit 就是把旧缺陷
    （只删掉一页、剩下的行再也查不回来）请回来，所以本轮不加。LIKE 前缀 `%...%`
    用不上索引，与读取侧是同一笔已知开销（N42 拆分 project_id/run_id 后才可能消掉，
    候选集的上限也挂在那一笔里）。

    空 / None / 纯空白 ref → 记警告并返回 0，绝不退化成"删掉整个 module"。

    硬删除一条已落库的审计结论且不留痕迹，是合规隐患（R5 / KNOWN_GAPS.md N43）：
    正解是 Task 5 的 reviewed/审批流程，这里刻意不新增软删除列，只保持今天的 API 行为。
    授权侧本轮已收紧：bid_review 的三个 DELETE 端点改为 `require_action(DATA, DELETE)`。
    """
    if not ref or not str(ref).strip():
        logger.warning("拒绝按空编号删除结论行: module=%s kinds=%s", module, kinds)
        return 0
    ref = str(ref).strip()
    stmt = (
        select(AuditFinding)
        .where(AuditFinding.module == module)
        .where(
            or_(
                AuditFinding.project_id == ref,
                AuditFinding.detail_json.like(_like_pattern(ref), escape="\\"),
            )
        )
        .order_by(AuditFinding.id)
    )
    if kinds:
        stmt = stmt.where(AuditFinding.kind.in_({str(k) for k in kinds}))
    # 一次 select 就够：复核要读 detail，取出行再拿 ID，不需要第二趟查询
    candidates = list((await session.scalars(stmt)).all())
    ids = [row.id for row in candidates if _row_carries_ref(row, ref)]

    deleted = 0
    for start in range(0, len(ids), DELETE_CHUNK_SIZE):
        chunk = ids[start : start + DELETE_CHUNK_SIZE]
        result = cast(
            "CursorResult[Any]",
            await session.execute(
                delete(AuditFinding).where(AuditFinding.id.in_(chunk)),
                execution_options={"synchronize_session": "fetch"},
            ),
        )
        # 有些驱动不支持 rowcount（未知时给 -1）；SQLite 不受影响，但计数不能变成负数
        deleted += max(0, int(result.rowcount or 0))
    await session.flush()
    if len(ids) != len(candidates):
        logger.info(
            "按编号删除：候选 %d 行中 %d 行确实写着该编号，其余只是文档里提到了这个串（未删除）",
            len(candidates),
            len(ids),
        )
    logger.info(
        "按编号删除结论行: module=%s ref=%s kinds=%s candidates=%s deleted=%s",
        module,
        ref,
        kinds,
        len(candidates),
        deleted,
    )
    return deleted


async def approve_cas(session: AsyncSession, finding_id: str, actor: str) -> int:
    """把"这条结论还没被别人批过"实现成一次**原子**的比较-交换，返回被改动的行数。

    存在理由（D2）：这个判断以前是一段"先读后写"的 Python —— 两个复核人并发提交时两边都
    读到"没人批过"，于是各自拿到 200、`reviewed_by` 由竞态顺序决定，链上留下两条批准留痕
    而状态只有一位归属。把它做成 UPDATE 的谓词之后，两边不可能同时被接受。

    两个引擎上**各自怎么**做到这一点，是量过的，不是推的（复审 Q2，副本库两次独立运行，
    原始输出 `.superpowers/evidence/d2rev_q2_busylock.txt` 与
    `d2rev_q2_rerun_b_c.txt`；外部连接 `begin immediate` 握着写锁不放）：

    * SQLite（本项目 dev/单机形态，`app/infrastructure/database.py:67,71` = WAL +
      `busy_timeout=30000`）：输的一方**不是**立刻拿到 `rowcount=0`，它先在库的写锁上
      **阻塞**，等握锁方提交后才执行 UPDATE、才在新值上重判谓词。握 8 秒 → 请求 8.03s 后
      拿到正确的 409（归属仍是赢家；那一趟 app 侧**没有**新增链留痕 —— 实验里赢家是外部
      裸 SQL 写的，本来就不产生事件）；握 35 秒（超过 busy_timeout）→
      请求 32.56s 后是 **HTTP 500 `OperationalError`**，那一行仍是 `reviewed=0`、
      链上**没有**新增留痕。所以这里的保证是"不会两位都批上"，代价是撞车时**慢**，
      且超过 30 秒会把一次本该 409 的拒绝降级成"服务暂时不可用"—— 答案没写错，
      但可读性变差，这条记在 D2 报告里（要它变成 409 需要缩短 busy_timeout 或换引擎）。
    * PostgreSQL：**未实测**（本机那台 5433 便携集群按约定没有拉起）。只有源码阅读：
      `sqlalchemy/dialects/postgresql/asyncpg.py:609-613` 把 `UPDATE <n>` 这条
      status message 解析成 `_rowcount`，所以 `rowcount` 是服务端计的行数；PG 的
      `READ COMMITTED` 下 UPDATE 撞到并发写者时同样要**等那一行的锁**，等完之后在
      新值上重判谓词、不匹配就不计进行数 ⇒ `rowcount=0`。也就是说 PG 也不是"立刻"，
      差别在它的等待由对方事务长度决定、且默认不会因为 `busy_timeout` 这种库级参数
      变成 500（除非显式设 `lock_timeout`）。这一段推导留给下一轮真机验证。

    放行三种行：从没批过；批过但没有归因（`reviewed_by` 为 NULL **或空串**，补齐 provenance）；
    本人重复提交（幂等）。
    本函数是**唯一**的谓词来源（重构批 3 第九刀从 `app/api/findings.py` 原样搬来，
    路由与 `tests/test_review_concurrency.py` 都调它）：测试如果另抄一遍，就变成
    "测试自证"而不是"产品被证"。
    """
    res = cast(CursorResult[Any], await session.execute(
        update(AuditFinding)
        .where(
            AuditFinding.id == finding_id,
            or_(
                AuditFinding.reviewed.is_(False),
                AuditFinding.reviewed_by.is_(None),
                # 空串和 NULL 是同一件事：`reviewed_by` 是无约束的自由文本列。门禁第二轮
                # 把"已复核"的凭据改成两位之后，只认 NULL 会让 `reviewed=1 / reviewed_by=''`
                # 的行**永久**拦住文书且没人能补（D2 复审 d2rev_q5_paths.txt 4a 实测 rowcount=0），
                # 那是用修复制造的死锁。
                AuditFinding.reviewed_by == "",
                AuditFinding.reviewed_by == actor,
            ),
        )
        .values(reviewed=True, reviewed_by=actor, reviewed_at=datetime.now(UTC)),
    ))
    return int(res.rowcount or 0)
