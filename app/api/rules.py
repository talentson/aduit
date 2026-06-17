"""审计规则引擎 API - R19。

设计要点:
  - 规则库是静态元数据 (RULES in app.services.domain_rules)
  - 提供: 列表 / 详情 / 统计 / 文本匹配
  - 匹配走 RuleEngine.match / match_summary
"""
from __future__ import annotations

import threading
import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import Field

from app.api.deps import get_current_user
from app.api.response import api_success
from app.api.schemas import (
    RuleListResponse,
    RuleMatchInfo,
    RuleMatchRequest,
    RuleMatchResponse,
    RuleResponse,
    RuleStatsResponse,
)
from app.core.logging import get_logger
from app.services.domain_rules import (
    AuditRule,
    Domain,
    RuleEngine,
    RULES,
    Severity,
)

logger = get_logger("audit.rules_api")
router = APIRouter(dependencies=[Depends(get_current_user)])

# ─── 模块级单例引擎 ───
_engine_lock = threading.Lock()
_engine: RuleEngine | None = None


def get_rule_engine() -> RuleEngine:
    global _engine
    if _engine is not None:
        return _engine
    with _engine_lock:
        if _engine is None:
            _engine = RuleEngine(rules=RULES)
        return _engine


def _rule_to_response(rule: AuditRule) -> RuleResponse:
    return RuleResponse(
        code=rule.code,
        name=rule.name,
        domain=rule.domain.value,
        severity=rule.severity.value,
        pattern=rule.pattern,
        regulation=rule.regulation,
        description=rule.description,
        remediation=rule.remediation,
    )


# ─── 端点 ───

@router.get("/", summary="R19 规则列表")
async def list_rules(
    request: Request,
    domain: str | None = Query(default=None),
    severity: str | None = Query(default=None),
):
    """R19: 规则列表(支持领域 / 严重度过滤)。"""
    eng = get_rule_engine()
    items: list[AuditRule] = list(eng._rules)  # noqa: SLF001
    d_enum = None
    s_enum = None
    if domain:
        try:
            d_enum = Domain(domain)
        except ValueError:
            raise HTTPException(400, f"未知领域: {domain}")
        items = [r for r in items if r.domain == d_enum]
    if severity:
        try:
            s_enum = Severity(severity)
        except ValueError:
            raise HTTPException(400, f"未知严重度: {severity}")
        items = [r for r in items if r.severity == s_enum]
    payload = RuleListResponse(
        total=len(items),
        rules=[_rule_to_response(r) for r in items],
        domain=domain,
        severity=severity,
    )
    return api_success(data=payload.model_dump())


@router.get("/stats", summary="R19 规则统计")
async def rule_stats(request: Request):
    """R19: 规则统计。"""
    eng = get_rule_engine()
    by_domain: dict[str, int] = {}
    by_severity: dict[str, int] = {}
    for r in eng._rules:  # noqa: SLF001
        by_domain[r.domain.value] = by_domain.get(r.domain.value, 0) + 1
        by_severity[r.severity.value] = by_severity.get(r.severity.value, 0) + 1
    payload = RuleStatsResponse(
        total=eng.rule_count,
        by_domain=by_domain,
        by_severity=by_severity,
    )
    return api_success(data=payload.model_dump())


@router.get("/{code}", summary="R19 规则详情")
async def get_rule(request: Request, code: str):
    """R19: 规则详情。"""
    eng = get_rule_engine()
    rule = eng.by_code(code)
    if rule is None:
        raise HTTPException(404, f"规则不存在: {code}")
    return api_success(data=_rule_to_response(rule).model_dump())


@router.post("/match", summary="R19 规则匹配")
async def match_rules(
    request: Request,
    body: RuleMatchRequest,
):
    """R19: 对文本执行所有(或限定领域/严重度)规则匹配。"""
    eng = get_rule_engine()
    t0 = time.time()

    d_enum = None
    s_enum = None
    if body.domain:
        try:
            d_enum = Domain(body.domain)
        except ValueError:
            raise HTTPException(400, f"未知领域: {body.domain}")
    if body.severity:
        try:
            s_enum = Severity(body.severity)
        except ValueError:
            raise HTTPException(400, f"未知严重度: {body.severity}")

    # 如限定领域/严重度,创建临时引擎
    if d_enum is not None or s_enum is not None:
        sub_rules = [
            r for r in eng._rules  # noqa: SLF001
            if (d_enum is None or r.domain == d_enum)
            and (s_enum is None or r.severity == s_enum)
        ]
        sub_eng = RuleEngine(rules=sub_rules)
    else:
        sub_eng = eng

    matches = sub_eng.match(body.text, context_chars=body.context_chars)
    by_sev: dict[str, int] = {s.value: 0 for s in Severity}
    by_dom: dict[str, int] = {d.value: 0 for d in Domain}
    items: list[RuleMatchInfo] = []
    for m in matches:
        by_sev[m.rule.severity.value] += 1
        by_dom[m.rule.domain.value] += 1
        items.append(RuleMatchInfo(
            code=m.rule.code,
            name=m.rule.name,
            domain=m.rule.domain.value,
            severity=m.rule.severity.value,
            regulation=m.rule.regulation,
            remediation=m.rule.remediation,
            matched_text=m.matched_text,
            excerpt=m.excerpt,
            position=[m.start, m.end],
        ))
    payload = RuleMatchResponse(
        total=len(matches),
        by_severity=by_sev,
        by_domain=by_dom,
        matches=items,
        text_length=len(body.text),
        took_ms=int((time.time() - t0) * 1000),
    )
    return api_success(data=payload.model_dump())


__all__ = ["router", "get_rule_engine"]
