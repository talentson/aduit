"""AI Analysis API routes.

设计要点:
  - chat_stream / analyze_document_stream 真正流式：先发 progress,再发 result
  - 任何异常走 try/except 在生成器内捕获并 yield 错误类型
  - R14: /chat/messages 支持多轮消息 + /chat/messages/stream 流式
  - R26-R30: AI 分析工作台 - 集成知识库 + 自动落证据
"""
from __future__ import annotations

import asyncio
import json
import time

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_ai_service,
    get_current_user,
    get_db,
    get_evidence_service,
    get_knowledge_service,
)
from app.api.response import api_success
from app.api.schemas import ChatRequest as MultiChatRequest, ChatResponse
from app.core.exceptions import AppError, LLMError, LLMTimeoutError
from app.core.logging import get_logger
from app.services.ai_service import _MAX_LLM_CHARS, AIService
from app.services.evidence_service import EvidenceService
from app.services.knowledge_service import KnowledgeService

router = APIRouter()

logger = get_logger("audit")


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=50000, description="用户消息")
    system_prompt: str | None = Field(default=None, max_length=5000, description="系统提示词")
    context: list[str] = Field(default_factory=list, max_items=50, description="附加上下文(知识条目标识等)")
    temperature: float = Field(default=0.1, ge=0.0, le=2.0)


class AnalyzeRequest(BaseModel):
    document_text: str = Field(..., min_length=10, max_length=100000, description="待分析文档文本")
    verify_regulations: bool = Field(default=True, description="是否验证法规合规性")


class ForensicsRequest(BaseModel):
    document_text: str = Field(..., min_length=10, max_length=100000)
    evidence_issues: list[str] = Field(default_factory=list, max_items=100)
    project_context: str | None = Field(default=None, max_length=5000)
    verify_regulations: bool = Field(default=False, description="是否对识别出的issues验证法规合规性")


@router.post("/chat")
async def chat(
    request: Request,
    body: ChatRequest,
    user: dict = Depends(get_current_user),
    ai_svc: AIService = Depends(get_ai_service),
):
    messages = []
    if body.system_prompt:
        messages.append({"role": "system", "content": body.system_prompt})
    messages.append({"role": "user", "content": body.message})
    try:
        content = await ai_svc.chat(messages, temperature=body.temperature)
    except (LLMError, LLMTimeoutError) as e:
        raise e
    except AppError:
        raise
    except Exception as e:
        logger.error("Chat failed: %s", e, exc_info=True)
        raise LLMError("unknown", str(e))
    return api_success(data={"role": "assistant", "content": content})


@router.post("/chat/stream")
async def chat_stream(
    request: Request,
    body: ChatRequest,
    user: dict = Depends(get_current_user),
    ai_svc: AIService = Depends(get_ai_service),
):
    """真正流式 chat - 首包立即可达,后续逐 token 推送。"""
    messages = []
    if body.system_prompt:
        messages.append({"role": "system", "content": body.system_prompt})
    messages.append({"role": "user", "content": body.message})

    async def generate():
        try:
            # 首包:进度提示(让客户端立即有响应)
            yield f"data: {json.dumps({'type': 'progress', 'stage': 'started'}, ensure_ascii=False)}\n\n"
            # 真正流式 LLM 输出
            async for chunk in ai_svc.chat_stream(messages, temperature=body.temperature):
                yield f"data: {json.dumps({'type': 'chunk', 'content': chunk}, ensure_ascii=False)}\n\n"
        except Exception as e:
            logger.error("Chat stream failed: %s", e, exc_info=True)
            yield f"data: {json.dumps({'type': 'error', 'message': str(e) or '连接中断，请重试'}, ensure_ascii=False)}\n\n"
        finally:
            yield "data: [DONE]\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")


# ──────────────────────────────────────────────────────────
# R14: 多轮消息 + ChatResponse 标准响应
# ──────────────────────────────────────────────────────────

@router.post("/chat/messages", summary="R14 多轮对话")
async def chat_messages(
    request: Request,
    body: MultiChatRequest,
    user: dict = Depends(get_current_user),
    ai_svc: AIService = Depends(get_ai_service),
):
    """R14: 多轮对话,接收完整 messages 数组。

    支持 stream=false 同步返回 ChatResponse。
    """
    if body.stream:
        # 转到流式端点
        return await chat_messages_stream(
            request, body, user, ai_svc,
        )
    t0 = time.perf_counter()
    try:
        content = await ai_svc.chat(
            body.messages, temperature=body.temperature,
        )
    except (LLMError, LLMTimeoutError) as e:
        raise e
    except AppError:
        raise
    except Exception as e:
        logger.error("R14 chat_messages failed: %s", e, exc_info=True)
        raise LLMError("unknown", str(e))
    duration = (time.perf_counter() - t0) * 1000
    payload = ChatResponse(
        content=content,
        model=getattr(getattr(ai_svc, "_llm", None), "model_name", None),
        duration_ms=duration,
        fallback_used=False,
    )
    return api_success(data=payload.model_dump())


@router.post("/chat/messages/stream", summary="R14 多轮对话流式")
async def chat_messages_stream(
    request: Request,
    body: MultiChatRequest,
    user: dict = Depends(get_current_user),
    ai_svc: AIService = Depends(get_ai_service),
):
    """R14: 多轮对话流式(SSE)。"""
    async def generate():
        try:
            yield f"data: {json.dumps({'type': 'progress', 'stage': 'started'}, ensure_ascii=False)}\n\n"
            async for chunk in ai_svc.chat_stream(
                body.messages, temperature=body.temperature,
            ):
                yield f"data: {json.dumps({'type': 'chunk', 'content': chunk}, ensure_ascii=False)}\n\n"
        except Exception as e:
            logger.error("R14 chat_messages_stream failed: %s", e, exc_info=True)
            yield f"data: {json.dumps({'type': 'error', 'message': str(e) or '连接中断,请重试'}, ensure_ascii=False)}\n\n"
        finally:
            yield "data: [DONE]\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")


@router.post("/forensics")
async def forensics_analysis(
    request: Request,
    body: ForensicsRequest,
    user: dict = Depends(get_current_user),
    ai_svc: AIService = Depends(get_ai_service),
):
    result = await ai_svc.analyze_document(body.document_text)
    response_data = {
        "issues": result.get("issues", []),
        "summary": result.get("summary", ""),
        "chunks_analyzed": result.get("chunks_analyzed", 0),
        "duration_ms": result.get("duration_ms", 0),
        # R7 / N39：这次结论到底覆盖了全文还是只读了前 _MAX_LLM_CHARS 个字、
        # 由谁服务，必须跟着出去，否则"结论可见性"在最常用的取证路径上仍然隐形。
        "truncated": result.get("truncated", False),
        "provenance": result.get("provenance"),
    }
    issues_to_verify = list(body.evidence_issues)
    if body.verify_regulations:
        for iss in result.get("issues", []):
            if isinstance(iss, dict):
                issue_text = iss.get("issue", "")
                if issue_text:
                    issues_to_verify.append(issue_text)
            elif isinstance(iss, str) and iss.strip():
                issues_to_verify.append(iss.strip())
    if issues_to_verify:
        verified = await ai_svc.verify_with_regulations(issues_to_verify)
        response_data["verified_issues"] = verified
    return api_success(data=response_data)


@router.post("/analyze")
async def analyze_document(
    request: Request,
    body: AnalyzeRequest,
    user: dict = Depends(get_current_user),
    service: AIService = Depends(get_ai_service),
):
    raw_result = await service.analyze_document(body.document_text)
    return api_success(data=raw_result)


@router.post("/stream")
async def analyze_document_stream(
    request: Request,
    body: AnalyzeRequest,
    user: dict = Depends(get_current_user),
    ai_svc: AIService = Depends(get_ai_service),
):
    """真正流式分析 - 首包立即发 progress,然后分块处理,末包发 result。

    协议 (SSE):
      - data: {"type":"progress","stage":"started"}
      - data: {"type":"progress","stage":"analyzing","pct":50}
      - data: {"type":"result","data":{...analyze_document 返回...}}
      - data: [DONE]
    """
    async def generate():
        try:
            # 1. 首包:立即可达,告诉客户端开始
            yield f"data: {json.dumps({'type': 'progress', 'stage': 'started', 'pct': 0}, ensure_ascii=False)}\n\n"

            # 2. 中间进度:分块+让出事件循环,避免阻塞
            # N41：引用 ai_service._MAX_LLM_CHARS 而非本地字面量 8000,
            # 两份字面量"今天恰好一致"是脆弱的;改一处另一处跟着错就静默了。
            truncated = body.document_text[:_MAX_LLM_CHARS] if len(body.document_text) > _MAX_LLM_CHARS else body.document_text
            yield f"data: {json.dumps({'type': 'progress', 'stage': 'preprocessing', 'pct': 20, 'text_length': len(truncated)}, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0)  # 让出事件循环

            # 3. 真正分析(可能慢,但已发出 progress 让客户端不卡)
            yield f"data: {json.dumps({'type': 'progress', 'stage': 'analyzing', 'pct': 50}, ensure_ascii=False)}\n\n"
            result = await ai_svc.analyze_document(body.document_text)
            await asyncio.sleep(0)

            # 4. 中间进度
            yield f"data: {json.dumps({'type': 'progress', 'stage': 'finalizing', 'pct': 90}, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0)

            # 5. 末包:完整结果
            yield f"data: {json.dumps({'type': 'result', 'data': result}, ensure_ascii=False)}\n\n"
        except Exception as e:
            logger.error("SSE stream broken: %s", e, exc_info=True)
            yield f"data: {json.dumps({'type': 'error', 'message': str(e) or '连接中断，请重试'}, ensure_ascii=False)}\n\n"
        finally:
            yield "data: [DONE]\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")


# ──────────────────────────────────────────────────────────
# R26-R30: AI 分析工作台 (端到端)
# ──────────────────────────────────────────────────────────

class WorkbenchRequest(BaseModel):
    """R26: AI 分析工作台请求 — 一次调用走完:分析 → 知识库 → 落证据"""

    document_text: str = Field(..., min_length=10, max_length=100000, description="待分析文档")
    # 修复走查缺陷 W8：可选 project_id 空白串此前会落到 to_uuid_str 抛 ValueError → 500。
    # strip 后为空时按"未提供"处理(`_strip_optional_project_id`),
    # 非空但非 UUID 的串仍按原值传下去(业务上短 ID 是合法引用)。
    project_id: str | None = Field(default=None, description="项目 ID(可选,提供则自动落证据)")
    auto_create_evidence: bool = Field(default=False, description="是否自动创建证据")
    knowledge_top_k: int = Field(default=3, ge=1, le=10, description="每个问题检索知识库条数")

    @field_validator("project_id", mode="before")
    @classmethod
    def _strip_optional_project_id(cls, v: object) -> str | None:
        if v is None:
            return None
        if isinstance(v, str):
            stripped = v.strip()
            return stripped or None
        return v  # type: ignore[return-value]


@router.post("/workbench", summary="R26 AI 分析工作台")
async def analysis_workbench(
    request: Request,
    body: WorkbenchRequest,
    user: dict = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_db),
    ai_svc: AIService = Depends(get_ai_service),
    kb_svc: KnowledgeService = Depends(get_knowledge_service),
    ev_svc: EvidenceService = Depends(get_evidence_service),
):
    """AI 分析工作台 - 端到端集成:
    1. AI/规则引擎分析文档,识别审计问题
    2. 为每个问题检索知识库 (法规/案例/方法)
    3. 若提供 project_id 且 auto_create_evidence=True,自动落证据
    4. 返回完整结构化结果

    适合工作底稿生成的入口端点。
    """
    t0 = time.perf_counter()
    try:
        # 1) AI 分析
        analyze_result = await ai_svc.analyze_document(body.document_text)
        raw_issues = analyze_result.get("issues", [])

        # 2) 为每个问题检索知识库
        issues_with_refs: list[dict] = []
        for iss in raw_issues:
            query = iss.get("issue", "") or ""
            regs: list[dict] = []
            cases: list[dict] = []
            methods: list[dict] = []
            try:
                regs = await kb_svc.search(
                    query=query, top_k=body.knowledge_top_k,
                    category="法规", mode="hybrid", session=db_session,
                )
            except Exception as e:
                logger.debug("知识库-法规检索失败: %s", e)
            try:
                cases = await kb_svc.search(
                    query=query, top_k=body.knowledge_top_k,
                    category="审计案例", mode="hybrid", session=db_session,
                )
            except Exception as e:
                logger.debug("知识库-案例检索失败: %s", e)
            try:
                methods = await kb_svc.search(
                    query=query, top_k=body.knowledge_top_k,
                    category="方法", mode="hybrid", session=db_session,
                )
            except Exception as e:
                logger.debug("知识库-方法检索失败: %s", e)

            issues_with_refs.append({
                **iss,
                "knowledge_refs": {
                    "regulations": [
                        {
                            "id": r.get("id"),
                            "title": (r.get("metadata") or {}).get("title", ""),
                            "score": r.get("score", 0.0),
                            "snippet": (r.get("content") or "")[:200],
                        }
                        for r in regs
                    ],
                    "cases": [
                        {
                            "id": c.get("id"),
                            "title": (c.get("metadata") or {}).get("title", ""),
                            "score": c.get("score", 0.0),
                            "snippet": (c.get("content") or "")[:200],
                        }
                        for c in cases
                    ],
                    "methods": [
                        {
                            "id": m.get("id"),
                            "title": (m.get("metadata") or {}).get("title", ""),
                            "score": m.get("score", 0.0),
                            "snippet": (m.get("content") or "")[:200],
                        }
                        for m in methods
                    ],
                },
            })

        # 3) 自动落证据
        evidences_created: list[dict] = []
        if body.project_id and body.auto_create_evidence:
            from app.core.container import get_container
            from app.core.utils import to_uuid_str

            container = get_container()
            db = container.database()
            pid = to_uuid_str(body.project_id)
            try:
                async with db.transaction() as session:
                    for iss in raw_issues:
                        issue_text = iss.get("issue", "未命名问题")
                        sev = iss.get("severity", "medium")
                        reg_basis = iss.get("regulation_basis", "")
                        amount = iss.get("amount", None)
                        basic_situation = iss.get("description", iss.get("basic_situation", ""))
                        severity_map = {"high": "重大", "medium": "重要", "low": "一般"}
                        ev_severity = severity_map.get(sev, "一般")
                        ev = await ev_svc.create(
                            session, pid,
                            issue=issue_text,
                            basic_situation=basic_situation,
                            regulation_basis=reg_basis,
                            amount=amount,
                            severity=ev_severity,
                        )
                        await session.flush()
                        evidences_created.append({
                            "id": str(ev.id),
                            "issue": issue_text,
                            "severity": sev,
                            "status": ev.status,
                        })
            except AppError:
                raise
            except Exception as e:
                logger.error("R26 自动落证据失败: %s", e, exc_info=True)

        duration = int((time.perf_counter() - t0) * 1000)
        return api_success(data={
            "analyze": {
                "source": analyze_result.get("source"),
                "risk_level": analyze_result.get("risk_level"),
                "summary": analyze_result.get("summary"),
                "total_issues": analyze_result.get("total_issues"),
                "high_severity_count": analyze_result.get("high_severity_count"),
                "medium_severity_count": analyze_result.get("medium_severity_count"),
                # R7 / N39：工作台会按这份结论自动创建证据，因此"输入是否被截断"
                # 与"谁给出的结论"必须一起留痕，不然半截文档的结论会伪装成全文结论。
                "truncated": analyze_result.get("truncated", False),
                "provenance": analyze_result.get("provenance"),
            },
            "issues": issues_with_refs,
            "evidences_created": evidences_created,
            "stats": {
                "issues_with_refs": len(issues_with_refs),
                "evidences_count": len(evidences_created),
                "duration_ms": duration,
            },
        })
    except (LLMError, LLMTimeoutError) as e:
        raise e
    except AppError:
        raise
    except Exception as e:
        logger.error("R26 analysis_workbench 失败: %s", e, exc_info=True)
        raise LLMError("workbench", str(e))


# ──────────────────────────────────────────────────────────
# R31-R35: 批量分析 + 工作底稿草稿生成
# ──────────────────────────────────────────────────────────

class BatchAnalyzeRequest(BaseModel):
    """R31: 批量分析多个文档"""

    documents: list[dict] = Field(
        ..., min_length=1, max_length=20,
        description="文档列表,每项 {name, text}",
    )
    project_id: str | None = Field(default=None, description="项目 ID")

    @field_validator("project_id", mode="before")
    @classmethod
    def _strip_optional_project_id(cls, v: object) -> str | None:
        # 修复走查缺陷 W8：空白 project_id 此前会落到 to_uuid_str 抛 ValueError → 500。
        if v is None:
            return None
        if isinstance(v, str):
            stripped = v.strip()
            return stripped or None
        return v  # type: ignore[return-value]


@router.post("/batch", summary="R31 批量分析")
async def batch_analyze(
    request: Request,
    body: BatchAnalyzeRequest,
    user: dict = Depends(get_current_user),
    ai_svc: AIService = Depends(get_ai_service),
):
    """批量分析多个文档(并发限制,避免 LLM 限流)。"""
    t0 = time.perf_counter()
    sem = asyncio.Semaphore(3)

    async def _analyze_one(doc: dict) -> dict:
        name = doc.get("name", "未命名")
        text = doc.get("text", "")
        if not text or len(text) < 10:
            return {"name": name, "ok": False, "error": "text too short"}
        async with sem:
            try:
                result = await ai_svc.analyze_document(text)
                return {
                    "name": name,
                    "ok": True,
                    "issues_count": result.get("total_issues", 0),
                    "high": result.get("high_severity_count", 0),
                    "medium": result.get("medium_severity_count", 0),
                    "risk_level": result.get("risk_level"),
                    "source": result.get("source"),
                    "summary": result.get("summary"),
                    "issues": result.get("issues", []),
                    # R7 / N39：批量里每一份文档都可能被截到 _MAX_LLM_CHARS，
                    # 逐份标出来才能知道哪几条结论只读了一半。
                    "truncated": result.get("truncated", False),
                    "provenance": result.get("provenance"),
                }
            except Exception as e:
                logger.warning("R31 单文档分析失败 %s: %s", name, e)
                return {"name": name, "ok": False, "error": str(e)}

    tasks = [_analyze_one(d) for d in body.documents]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    final_results = []
    # 修复走查缺陷 W12：异常分支此前硬编码 name="unknown",用户无法对位是哪份文档失败。
    # 用 index 回填原始 name(即使 `_analyze_one` 内部 try 覆盖不到的外层异常也能定位)。
    for idx, r in enumerate(results):
        if isinstance(r, Exception):
            logger.warning("R31 任务异常: %s", r)
            orig_name = "unknown"
            if idx < len(body.documents):
                raw_name = body.documents[idx].get("name")
                if isinstance(raw_name, str) and raw_name:
                    orig_name = raw_name
            final_results.append({"name": orig_name, "ok": False, "error": str(r)})
        else:
            final_results.append(r)
    results = final_results

    total_issues = sum(r.get("issues_count", 0) for r in results if r.get("ok"))
    high_total = sum(r.get("high", 0) for r in results if r.get("ok"))
    medium_total = sum(r.get("medium", 0) for r in results if r.get("ok"))
    success = sum(1 for r in results if r.get("ok"))
    failed = len(results) - success

    return api_success(data={
        "project_id": body.project_id,
        "total_documents": len(body.documents),
        "success": success,
        "failed": failed,
        "total_issues": total_issues,
        "high_severity_total": high_total,
        "medium_severity_total": medium_total,
        "results": results,
        "duration_ms": int((time.perf_counter() - t0) * 1000),
    })


class WorkpaperDraftRequest(BaseModel):
    """R32: 工作底稿草稿生成请求"""

    project_name: str = Field(..., min_length=2, description="项目名称")
    project_period: str | None = Field(default=None, description="审计期间")
    audit_objective: str = Field(..., min_length=2, max_length=2000, description="审计目标")
    issues: list[dict] = Field(default_factory=list, description="已识别问题")
    procedures: list[str] = Field(default_factory=list, description="已执行审计程序")


@router.post("/workpaper-draft", summary="R32 工作底稿草稿")
async def workpaper_draft(
    request: Request,
    body: WorkpaperDraftRequest,
    user: dict = Depends(get_current_user),
    ai_svc: AIService = Depends(get_ai_service),
):
    """R32: 基于结构化输入生成工作底稿草稿(Markdown)。

    工作底稿 = 审计目标 + 审计程序 + 识别问题 + 法规依据 + 结论建议
    """
    t0 = time.perf_counter()
    try:
        # 严重度统计
        sev_count: dict[str, int] = {}
        for iss in body.issues:
            sev = str(iss.get("severity", "unknown")).lower()
            sev_count[sev] = sev_count.get(sev, 0) + 1

        # 让 LLM 生成"审计结论"段落(若可用),否则用模板
        conclusion = ""
        if body.issues:
            prompt = (
                "你是一位资深审计师。请根据以下审计项目信息和识别的问题,撰写一段 200-400 字的审计结论。\n"
                f"项目名称:{body.project_name}\n"
                f"审计期间:{body.project_period or '未指定'}\n"
                f"审计目标:{body.audit_objective}\n"
                f"识别问题数:{len(body.issues)}\n"
                f"严重度分布:{sev_count}\n"
                f"主要问题:\n"
            )
            for i, iss in enumerate(body.issues[:5], 1):
                prompt += f"  {i}. [{iss.get('severity', '?')}] {iss.get('issue', iss.get('title', ''))}\n"
            prompt += "\n请以专业、客观、严谨的审计语言撰写结论。"

            try:
                conclusion = await ai_svc.chat(
                    [{"role": "user", "content": prompt}],
                    temperature=0.2,
                )
            except AppError:
                raise
            except Exception as e:
                logger.warning("R32 LLM 结论生成失败: %s", e)
                conclusion = ""

        # 拼装 Markdown 工作底稿
        lines: list[str] = []
        lines.append(f"# 审计工作底稿:{body.project_name}")
        lines.append("")
        from datetime import datetime
        lines.append(f"> 生成时间:{datetime.utcnow().isoformat()}Z")
        lines.append(f"> 编制人:{(user or {}).get('username') or (user or {}).get('id', 'system')}")
        lines.append("")
        lines.append("## 一、审计项目基本信息")
        lines.append("")
        lines.append(f"- **项目名称**:{body.project_name}")
        if body.project_period:
            lines.append(f"- **审计期间**:{body.project_period}")
        lines.append(f"- **审计目标**:{body.audit_objective}")
        lines.append("")

        lines.append("## 二、审计程序")
        lines.append("")
        if body.procedures:
            for i, p in enumerate(body.procedures, 1):
                lines.append(f"{i}. {p}")
        else:
            lines.append("1. 审前准备与资料收集")
            lines.append("2. 风险评估与重要性水平确定")
            lines.append("3. 控制测试与实质性程序")
            lines.append("4. 问题识别与法规对照")
            lines.append("5. 审计结论与建议")
        lines.append("")

        lines.append("## 三、识别问题汇总")
        lines.append("")
        if not body.issues:
            lines.append("未识别出明显问题,建议人工复核。")
        else:
            lines.append(f"共识别 {len(body.issues)} 个问题,严重度分布:{sev_count}")
            lines.append("")
            for i, iss in enumerate(body.issues, 1):
                sev = iss.get("severity", "unknown")
                title = iss.get("issue", iss.get("title", f"问题 {i}"))
                amount = iss.get("amount")
                reg = iss.get("regulation_basis", "")
                desc = iss.get("description", "")
                lines.append(f"### {i}. [{sev}] {title}")
                if amount is not None:
                    amount_unit = iss.get("amount_unit")
                    if amount_unit == "万元":
                        display_amount = amount * 10000
                    elif amount_unit == "千元":
                        display_amount = amount * 1000
                    elif amount_unit == "元":
                        display_amount = amount
                    else:
                        display_amount = amount * 10000
                    lines.append(f"- **涉及金额**:{display_amount:,.2f} 元")
                if reg:
                    lines.append(f"- **法规依据**:{reg}")
                if desc:
                    lines.append(f"- **问题描述**:{desc}")
                lines.append("")

        lines.append("## 四、审计结论与建议")
        lines.append("")
        if conclusion:
            lines.append(conclusion.strip())
        else:
            lines.append(
                f"本次审计共识别 {len(body.issues)} 个问题。"
                + (f"其中高风险问题 {sev_count.get('high', 0)} 个,中风险 {sev_count.get('medium', 0)} 个。"
                   if body.issues else "")
                + "建议被审计单位对识别出的问题进行整改,加强内部控制,"
                + "完善相关制度,防止类似问题再次发生。"
            )
        lines.append("")

        content = "\n".join(lines)
        duration = int((time.perf_counter() - t0) * 1000)

        return api_success(data={
            "project_name": body.project_name,
            "content": content,
            "byte_size": len(content.encode("utf-8")),
            "issues_count": len(body.issues),
            "severity_count": sev_count,
            "llm_conclusion_used": bool(conclusion),
            "duration_ms": duration,
        })
    except AppError:
        raise
    except Exception as e:
        logger.error("R32 workpaper_draft 失败: %s", e, exc_info=True)
        raise LLMError("workpaper_draft", str(e))


# ──────────────────────────────────────────────────────────
# Skills 技能库 API
# ──────────────────────────────────────────────────────────

class SkillChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=50000, description="用户查询/问题")
    documents: list[dict] = Field(default_factory=list, description="附带文档列表")
    metadata: dict = Field(default_factory=dict, description="附加元数据")
    project_id: str | None = Field(default=None, description="项目ID")


class SkillAnalyzeRequest(BaseModel):
    document_text: str = Field(..., min_length=10, max_length=200000, description="待分析文档")
    pipeline: str = Field(default="quick_analysis", description="使用的流水线: quick_analysis/full_audit_analysis/issue_verification")
    project_id: str | None = Field(default=None, description="项目ID")
    metadata: dict = Field(default_factory=dict, description="附加元数据")


class SkillExecuteRequest(BaseModel):
    skill_id: str = Field(..., description="技能ID")
    query: str = Field(default="", description="查询内容")
    documents: list[dict] = Field(default_factory=list, description="文档列表")
    metadata: dict = Field(default_factory=dict, description="元数据")
    project_id: str | None = Field(default=None, description="项目ID")


@router.get("/skills", summary="获取可用技能列表")
async def list_skills(
    user: dict = Depends(get_current_user),
    ai_svc: AIService = Depends(get_ai_service),
):
    """列出所有可用的AI审计技能。"""
    skills = ai_svc.list_available_skills()
    pipelines = ai_svc.list_available_pipelines()
    return api_success(data={
        "skills": skills,
        "pipelines": pipelines,
        "metrics": ai_svc.get_skills_metrics(),
    })


@router.get("/skills/metrics", summary="获取技能系统指标")
async def get_skills_metrics(
    user: dict = Depends(get_current_user),
    ai_svc: AIService = Depends(get_ai_service),
):
    """获取技能系统运行指标。"""
    return api_success(data=ai_svc.get_skills_metrics())


@router.post("/skills/chat", summary="Skills智能对话")
async def skill_chat(
    body: SkillChatRequest,
    user: dict = Depends(get_current_user),
    ai_svc: AIService = Depends(get_ai_service),
):
    """使用Skills技能库进行智能对话。

    自动匹配最合适的审计技能处理用户请求：
    - 文档分析：分析审计文档，识别问题
    - 法规查询：查询审计法规依据
    - 风险评估：评估风险等级
    - 审计问答：解答审计实务问题
    """
    try:
        result = await ai_svc.skill_chat(
            query=body.query,
            documents=body.documents,
            metadata=body.metadata,
            user_id=user.get("id"),
            project_id=body.project_id,
        )
        return api_success(data=result)
    except AppError:
        raise
    except Exception as e:
        logger.error("Skills chat failed: %s", e, exc_info=True)
        raise LLMError("skill_chat", str(e))


@router.post("/skills/analyze", summary="Skills流水线审计分析")
async def skill_analyze(
    body: SkillAnalyzeRequest,
    user: dict = Depends(get_current_user),
    ai_svc: AIService = Depends(get_ai_service),
):
    """使用Skills编排流水线进行完整文档审计分析。

    支持流水线:
    - quick_analysis: 快速分析（并行执行文档分析+法规查询）
    - full_audit_analysis: 完整审计分析（文档分析→风险评估→报告草拟）
    - issue_verification: 问题核验流程（问题识别→法规查询→交叉验证）
    """
    try:
        result = await ai_svc.skill_analyze_document(
            text=body.document_text,
            pipeline=body.pipeline,
            project_id=body.project_id,
            metadata=body.metadata,
        )
        return api_success(data=result)
    except AppError:
        raise
    except Exception as e:
        logger.error("Skills analyze failed: %s", e, exc_info=True)
        raise LLMError("skill_analyze", str(e))


@router.post("/skills/execute", summary="执行指定技能")
async def execute_skill(
    body: SkillExecuteRequest,
    user: dict = Depends(get_current_user),
    ai_svc: AIService = Depends(get_ai_service),
):
    """直接执行指定的审计技能。"""
    from app.skills import SkillContext
    context = SkillContext(
        query=body.query,
        documents=body.documents,
        metadata=body.metadata,
        user_id=user.get("id"),
        project_id=body.project_id,
    )
    if not ai_svc.skill_manager:
        raise LLMError("skill_execute", "Skills系统未初始化")
    try:
        result = await ai_svc.skill_manager.execute_skill(body.skill_id, context)
        return api_success(data=result.to_dict())
    except AppError:
        raise
    except Exception as e:
        logger.error("Skill execute failed (%s): %s", body.skill_id, e, exc_info=True)
        raise LLMError("skill_execute", str(e))
