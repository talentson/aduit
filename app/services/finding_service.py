"""审计结论读写服务 —— 结论只在这里进库、出库。

背景（Phase 1 Task 3）：bid_review 的围标/合规/检测结论此前存放在模块级 dict 里，
重启即全部丢失。本服务把结论落到 `audit_findings` 表，并提供最小的读写面。

`project_id` 语义提醒（docs/KNOWN_GAPS.md N42）：它要么是真实项目 ID，要么在调用方
没有项目上下文时退化为"该运行/记录自身的 ID"（检测 ID、筛查 ID、记录 ID）。
`find_findings_by_ref()` 就是为了在这种双含义列上把历史端点找回来的唯一入口，
Phase 2 拆出 `run_id` 之后它应当被删掉。

来源标记（R6）：`source` 描述结论**实际**出自哪里。规则引擎产出必须是
`rule_engine` + `llm_provider="none"`，绝不允许伪造成 llm/hybrid。
"""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.infrastructure.audit_models import AuditFinding

logger = get_logger("audit.finding_service")

# 历史响应里携带"运行/记录编号"的字段名（按优先级），用于 N42 那套退化查找
_REF_DETAIL_KEYS = ("detection_id", "screening_id", "record_id", "check_id", "run_id", "id")


def _dumps(value: Any) -> str:
    """detail 一律存 JSON 文本。default=str 兜住无法序列化的对象，
    免得一个 odd 值把整批结论的写入打成 500（丢的比留下的多）。"""
    return json.dumps(value, ensure_ascii=False, default=str)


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
    ids: list[str] = []
    for item in items:
        title = str(item.get("issue") or item.get("title") or "").strip()
        if not title:
            logger.warning(
                "结论条目缺少标题，已丢弃不落库: project_id=%s module=%s kind=%s keys=%s",
                project_id,
                module,
                kind,
                sorted(item.keys()),
            )
            continue
        row = AuditFinding(
            project_id=project_id,
            module=module,
            kind=kind,
            title=title[:300],
            severity=str(item.get("severity") or "medium").lower()[:10],
            detail_json=_dumps(item),
            source=str(item.get("source") or meta.get("source") or "rule_engine")[:20],
            llm_provider=str(meta.get("llm_provider") or "none")[:20],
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
    clean_title = str(title or "").strip()
    if not clean_title:
        logger.warning("信封行标题为空，使用 module/kind 兜底: project_id=%s module=%s kind=%s", project_id, module, kind)
        clean_title = f"{module}/{kind}"
    row = AuditFinding(
        project_id=project_id,
        module=module,
        kind=kind,
        title=clean_title[:300],
        severity=str(severity or "medium").lower()[:10],
        detail_json=_dumps(detail),
        source=str(meta.get("source") or "rule_engine")[:20],
        llm_provider=str(meta.get("llm_provider") or "none")[:20],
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
) -> list[AuditFinding]:
    """按 project_id / module / kind 过滤，新的在前。

    `kind` 是 R5 追加的过滤维度：检测运行（detection_run 信封）与检测结论
    （detection 行）必须能分开取，否则重启后既还原不了历史响应，也列不出结论。
    """
    stmt = select(AuditFinding).order_by(AuditFinding.created_at.desc(), AuditFinding.id.desc()).limit(min(limit, 500))
    if project_id:
        stmt = stmt.where(AuditFinding.project_id == project_id)
    if module:
        stmt = stmt.where(AuditFinding.module == module)
    if kind:
        stmt = stmt.where(AuditFinding.kind == kind)
    return list((await session.scalars(stmt)).all())


async def find_findings_by_ref(
    session: AsyncSession,
    *,
    module: str,
    ref: str | None,
    kinds: tuple[str, ...] | list[str] | None = None,
    limit: int = 200,
) -> list[AuditFinding]:
    """按历史响应里的"运行/记录编号"找回结论行。

    两步查找，因为 project_id 这一列今天承载两种含义（N42）：
      1. 写入时没有项目上下文 → ref 就被当作 project_id 存下，精确命中；
      2. 写入时带了真实 project_id → 只能从 detail_json 里把编号捞出来
         （LIKE 预筛 + 解析后精确比对，避免子串误命中）。

    `ref` 为空时返回空列表 —— 绝不能退化成"返回全部"，那等于把别人的结论给调用方。
    """
    if not ref:
        return []
    kind_set = set(kinds) if kinds else None
    direct = await list_findings(session, module=module, project_id=ref, limit=limit)
    matched = [row for row in direct if kind_set is None or row.kind in kind_set]
    if matched:
        return matched

    stmt = (
        select(AuditFinding)
        .where(AuditFinding.module == module)
        .where(AuditFinding.detail_json.like(f'%"{ref}"%'))
        .order_by(AuditFinding.created_at.desc(), AuditFinding.id.desc())
        .limit(min(limit, 500))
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
    """按编号硬删除结论行，返回删除条数。

    硬删除一条已落库的审计结论且不留痕迹，是合规隐患（R5 / KNOWN_GAPS.md N43）：
    正解是 Task 5 的 reviewed/审批流程，这里刻意不新增软删除列，只保持今天的 API 行为。
    """
    rows = await find_findings_by_ref(session, module=module, ref=ref, kinds=kinds)
    for row in rows:
        await session.delete(row)
    await session.flush()
    return len(rows)
