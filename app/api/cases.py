"""审计案例库 API - R18。

设计要点:
  - 案例库是内存对象 (CaseLibrary),启动时载入预置案例
  - 全部接口走 Pydantic schema 统一出口
  - 整改建议走 LLM 优先,失败回退到案例自身 remediation/lessons
"""
from __future__ import annotations

import threading
import time
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.api.deps import get_current_user
from app.api.response import api_success
from app.api.schemas import (
    CaseItemResponse,
    CaseRemediationRequest,
    CaseRemediationResponse,
    CaseSearchResponse,
    CaseSimilarResponse,
    CaseStatsResponse,
)
from app.core.container import get_container
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.services.case_library import AuditCase, CaseLibrary
from app.services.domain_rules import Domain, Severity

logger = get_logger("audit.cases_api")
router = APIRouter(dependencies=[Depends(get_current_user)])

# ─── 模块级单例(由 lifespan 在启动时调用 init_case_library 初始化) ───
_LIBRARY: CaseLibrary | None = None
_lib_lock = threading.Lock()


def init_case_library() -> int:
    """在应用启动时初始化案例库(预置+文件)。返回总案例数。"""
    global _LIBRARY
    with _lib_lock:
        if _LIBRARY is not None:
            return _LIBRARY.size
        from app.services.case_library import build_sample_library
        lib = build_sample_library()
        pre_size = lib.size
        try:
            f = Path("knowledge_base/cases/cases.json")
            logger.info("案例库文件检查: exists=%s path=%s", f.exists(), f.absolute())
            if f.exists():
                loaded = lib.load_from_file(f)
                logger.info("案例库已加载: %d 条预置 + %d 条文件 = %d", pre_size, loaded, lib.size)
            else:
                logger.info("案例库文件未找到,使用预置案例(%d条)", pre_size)
        except AppError:
            raise
        except Exception as e:
            logger.warning("加载案例文件失败(使用预置 %d 条): %s", pre_size, e, exc_info=True)
        _LIBRARY = lib
        return lib.size


def get_case_library() -> CaseLibrary:
    """获取全局案例库单例(如启动初始化失败,此处回退到仅预置)。"""
    global _LIBRARY
    if _LIBRARY is not None:
        return _LIBRARY
    with _lib_lock:
        if _LIBRARY is not None:
            return _LIBRARY
        from app.services.case_library import build_sample_library
        lib = build_sample_library()
        logger.warning("案例库未在启动时初始化,使用预置案例(%d条)", lib.size)
        _LIBRARY = lib
        return lib


def _case_to_response(case: AuditCase) -> CaseItemResponse:
    """AuditCase → CaseItemResponse。"""
    return CaseItemResponse(
        case_id=case.case_id,
        title=case.title,
        domain=case.domain.value,
        severity=case.severity.value,
        summary=case.summary,
        description=case.description,
        findings=list(case.findings or []),
        regulations=list(case.regulations or []),
        amount=float(case.amount or 0.0),
        year=int(case.year or 0),
        region=case.region or "",
        tags=list(case.tags or []),
        remediation=case.remediation or "",
        lessons=case.lessons or "",
        references=list(case.references or []),
        created_at=float(case.created_at or 0.0),
        updated_at=float(case.updated_at or 0.0),
    )


# ─── 端点 ───

@router.get("/", summary="R18 搜索案例")
async def search_cases(
    request: Request,
    q: str = Query(default="", description="查询关键词"),
    domain: str | None = Query(default=None, description="领域过滤"),
    severity: str | None = Query(default=None, description="严重度过滤"),
    tag: list[str] | None = Query(default=None, description="标签过滤"),
    year: int | None = Query(default=None, description="年份"),
    limit: int = Query(default=20, ge=1, le=100),
):
    """R18: 案例库全文检索。"""
    lib = get_case_library()
    t0 = time.time()
    d_enum = None
    s_enum = None
    if domain:
        try:
            d_enum = Domain(domain)
        except ValueError:
            raise HTTPException(400, f"未知领域: {domain}")
    if severity:
        try:
            s_enum = Severity(severity)
        except ValueError:
            raise HTTPException(400, f"未知严重度: {severity}")
    cases = lib.search(
        query=q,
        domain=d_enum,
        severity=s_enum,
        tags=tag,
        year=year,
        limit=limit,
    )
    return api_success(data=CaseSearchResponse(
        total=len(cases),
        results=[_case_to_response(c) for c in cases],
        query=q,
        domain=domain,
        severity=severity,
        took_ms=int((time.time() - t0) * 1000),
    ).model_dump())


@router.get("/stats", summary="R18 案例库统计")
async def case_stats(request: Request):
    """R18: 案例库统计。"""
    lib = get_case_library()
    s = lib.statistics()
    # 额外统计: 总金额、高危案例数
    total_amount = 0.0
    high_count = 0
    for c in lib._cases.values():  # noqa: SLF001
        total_amount += float(c.amount or 0.0)
        if c.severity == Severity.HIGH:
            high_count += 1
    payload = CaseStatsResponse(
        total=int(s.get("total", 0)),
        by_domain={k: int(v) for k, v in (s.get("by_domain") or {}).items()},
        by_severity={k: int(v) for k, v in (s.get("by_severity") or {}).items()},
        by_tag={k: int(v) for k, v in (s.get("by_tag") or {}).items()},
        total_amount=round(total_amount, 2),
        high_severity_count=high_count,
    )
    return api_success(data=payload.model_dump())


@router.get("/similar/{case_id}", summary="R18 查找相似案例")
async def find_similar(
    request: Request,
    case_id: str,
    limit: int = Query(default=5, ge=1, le=20),
):
    """R18: 找相似案例(同领域同严重度)。"""
    lib = get_case_library()
    case = lib.get(case_id)
    if case is None:
        raise HTTPException(404, f"案例不存在: {case_id}")
    similar = lib.find_similar(case, limit=limit)
    payload = CaseSimilarResponse(
        source_case_id=case_id,
        similar=[_case_to_response(c) for c in similar],
        count=len(similar),
    )
    return api_success(data=payload.model_dump())


@router.get("/{case_id}", summary="R18 案例详情")
async def get_case(request: Request, case_id: str):
    """R18: 获取案例详情。"""
    lib = get_case_library()
    case = lib.get(case_id)
    if case is None:
        raise HTTPException(404, f"案例不存在: {case_id}")
    return api_success(data=_case_to_response(case).model_dump())


@router.post("/{case_id}/remediation", summary="R18 案例整改建议")
async def case_remediation(
    request: Request,
    case_id: str,
    body: CaseRemediationRequest,
):
    """R18: 案例整改建议生成。

    优先调用 LLM 基于案例上下文 + 用户额外 context 重组整改方案,
    失败时回退到案例自身 remediation + lessons。
    """
    lib = get_case_library()
    case = lib.get(case_id)
    if case is None:
        raise HTTPException(404, f"案例不存在: {case_id}")

    t0 = time.time()
    fallback_used = False
    final_text = ""
    final_lessons = case.lessons or ""

    try:
        container = get_container()
        if container.has("ai_service"):
            ai = container.get("ai_service")
            sys_prompt = (
                "你是一位资深的工程项目审计专家。请基于给定的审计案例,生成结构化的整改建议。\n"
                "要求:1) 整改措施具体可执行;2) 引用对应法规;3) 输出风格需符合用户指定(formal 正式 / concise 简洁 / detailed 详尽)。"
            )
            style_hint = {
                "formal": "请用正式公文风格,400字左右。",
                "concise": "请用简洁风格,150字以内,条目化。",
                "detailed": "请用详尽风格,800字以上,含实施步骤、时间节点、责任人建议。",
            }.get(body.style, "")
            user_msg = (
                f"## 案例标题\n{case.title}\n\n"
                f"## 领域/严重度\n{case.domain.value} / {case.severity.value}\n\n"
                f"## 问题描述\n{case.description}\n\n"
                f"## 发现问题清单\n- " + "\n- ".join(case.findings or ["(无)"]) + "\n\n"
                f"## 已有整改建议\n{case.remediation or '(无)'}\n\n"
                f"## 引用法规\n- " + "\n- ".join(case.regulations or ["(无)"]) + "\n\n"
                f"## 涉及金额\n{case.amount} 元\n\n"
                f"## 额外上下文\n{body.context or '(无)'}\n\n"
                f"## 输出风格\n{style_hint}"
            )
            try:
                final_text = await ai.chat(
                    messages=[
                        {"role": "system", "content": sys_prompt},
                        {"role": "user", "content": user_msg},
                    ],
                    temperature=0.3,
                )
            except AppError:
                raise
            except Exception as e:
                logger.warning("R18 整改建议 LLM 失败,回退: %s", e)
                final_text = ""
                fallback_used = True
    except AppError:
        raise
    except Exception as e:
        logger.warning("R18 整改建议容器失败: %s", e)
        fallback_used = True

    if not final_text or fallback_used:
        # 回退方案: 直接使用案例自身字段
        sections: list[str] = []
        if case.remediation:
            sections.append(f"**整改措施**: {case.remediation}")
        if case.lessons:
            sections.append(f"**经验教训**: {case.lessons}")
        if case.regulations:
            sections.append("**引用法规**:\n- " + "\n- ".join(case.regulations))
        if not sections:
            sections.append("本案暂无标准化整改建议,请参考同类案例。")
        final_text = "\n\n".join(sections)
        fallback_used = True

    duration = (time.time() - t0) * 1000
    payload = CaseRemediationResponse(
        case_id=case_id,
        title=case.title,
        remediation=final_text,
        lessons=final_lessons,
        regulations=list(case.regulations or []),
        references=list(case.references or []),
        generated_at=datetime.utcnow().isoformat() + "Z",
        style=body.style,
        duration_ms=round(duration, 2),
    )
    return api_success(data=payload.model_dump())


__all__ = ["router", "get_case_library"]
