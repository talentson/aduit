"""审计技能智能融合Agent - API端点

提供Agent统一执行API、技能列表、执行追踪查询等接口。
"""
from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.api.response import api_success
from app.core.container import get_container
from app.core.logging import get_logger
from app.skills import SkillContext, SkillManager
from app.skills.trigger_manager import TriggerEvent

router = APIRouter()
logger = get_logger("audit.api.skills")


def get_skill_manager():
    return get_container().skill_manager()


def get_skill_agent():
    return get_container().skill_agent()


def get_trigger_manager():
    return get_container().trigger_manager()


class AgentExecuteRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=10000, description="用户查询/问题")
    scene: str = Field(default="chat", description="触发场景: chat/document_upload/project_created/issue_identified/report_generation/rectification")
    project_id: str | None = Field(default=None, description="项目ID")
    documents: list[dict[str, Any]] = Field(default_factory=list, description="文档列表")
    metadata: dict[str, Any] = Field(default_factory=dict, description="附加元数据")
    auto_trigger: bool = Field(default=True, description="是否自动触发辅助技能")
    max_depth: int = Field(default=5, ge=1, le=8, description="最大嵌套深度")


class TriggerEventRequest(BaseModel):
    event_type: str = Field(..., description="事件类型")
    query: str = Field(default="", description="查询文本")
    project_id: str | None = None
    data: dict[str, Any] = Field(default_factory=dict, description="事件数据")


@router.post("/agent/execute", summary="审计技能智能融合Agent执行入口")
async def agent_execute(
    body: AgentExecuteRequest,
    request: Request,
    user: dict = Depends(get_current_user),
    agent = Depends(get_skill_agent),
):
    t0 = time.perf_counter()
    context = SkillContext(
        query=body.query,
        documents=body.documents,
        metadata=body.metadata,
        user_id=user.get("id") if user else None,
        project_id=body.project_id,
        container=get_container(),
    )

    result = await agent.run(
        query=body.query,
        context=context,
        scene=body.scene,
        auto_trigger=body.auto_trigger,
        max_depth=body.max_depth,
        documents=body.documents,
        project_id=body.project_id,
        user_id=user.get("id") if user else None,
        metadata=body.metadata,
    )

    duration = int((time.perf_counter() - t0) * 1000)
    return api_success(data={
        "success": result.success,
        "response": result.response,
        "data": result.data,
        "actions": result.actions,
        "suggestions": result.suggestions,
        "skills_used": result.skills_used,
        "expert_perspective": result.data.get("expert_perspective"),
        "confidence": result.confidence,
        "duration_ms": duration,
        "issues": result.data.get("issues", []),
        "risk_level": result.data.get("risk_level", "unknown"),
        "total_issues": result.data.get("total_issues", 0),
        "high_severity_count": result.data.get("high_severity_count", 0),
        "execution_trace": result.data.get("execution_trace", []),
    })


@router.get("/", summary="列出所有可用审计技能")
async def list_skills(
    category: str | None = None,
    priority: str | None = None,
    user: dict = Depends(get_current_user),
    skill_manager: SkillManager = Depends(get_skill_manager),
):
    skills = skill_manager.list_skills(category=category, priority=priority)
    return api_success(data={
        "skills": skills,
        "total": len(skills),
    })


@router.get("/metrics", summary="技能系统全局指标")
async def get_skill_metrics(
    user: dict = Depends(get_current_user),
    skill_manager: SkillManager = Depends(get_skill_manager),
):
    return api_success(data=skill_manager.get_global_metrics())


@router.get("/pipelines", summary="列出可用技能流水线")
async def list_pipelines(
    user: dict = Depends(get_current_user),
):
    orchestrator = get_container().skill_orchestrator()
    return api_success(data={
        "pipelines": list(orchestrator.pipelines.keys()) if orchestrator else []
    })


@router.post("/trigger", summary="手动触发审计事件")
async def trigger_event(
    body: TriggerEventRequest,
    user: dict = Depends(get_current_user),
    trigger_mgr = Depends(get_trigger_manager),
):
    if body.event_type == "document_uploaded":
        event = TriggerEvent.document_uploaded(
            document_info=body.data,
            project_id=body.project_id,
            user_id=user.get("id") if user else None,
        )
    elif body.event_type == "project_created":
        project_type = body.data.get("project_type", "general")
        project_name = body.data.get("project_name", "")
        event = TriggerEvent.project_created(
            project_type=project_type,
            project_name=project_name,
            project_id=body.project_id,
            user_id=user.get("id") if user else None,
        )
    elif body.event_type == "issue_identified":
        issues = body.data.get("issues", [])
        context_summary = body.data.get("context_summary", "")
        event = TriggerEvent.issue_identified(
            issues=issues,
            context_summary=context_summary,
            project_id=body.project_id,
            user_id=user.get("id") if user else None,
        )
    elif body.event_type == "report_requested":
        report_type = body.data.get("report_type", "general")
        event = TriggerEvent.report_requested(
            report_type=report_type,
            context_info=body.data,
            project_id=body.project_id,
            user_id=user.get("id") if user else None,
        )
    elif body.event_type == "rectification_started":
        issues = body.data.get("issues", [])
        event = TriggerEvent.rectification_started(
            issues=issues,
            project_id=body.project_id,
            user_id=user.get("id") if user else None,
        )
    else:
        event = TriggerEvent(
            event_type=body.event_type,
            scene="chat",
            query=body.query,
            project_id=body.project_id,
            user_id=user.get("id") if user else None,
            metadata=body.data,
        )

    result = await trigger_mgr.trigger(event)
    return api_success(data={
        "event_triggered": True,
        "event_type": body.event_type,
        "result_available": result is not None,
        "skills_used": result.skills_used if result else [],
        "response": result.response if result else "触发成功"
    })


@router.get("/scenes", summary="列出所有支持的自动触发场景")
async def list_scenes(
    user: dict = Depends(get_current_user),
):
    scenes = [
        {"id": "chat", "name": "审计对话/问答", "description": "用户发送审计问题时自动触发"},
        {"id": "document_upload", "name": "文档上传分析", "description": "上传文档后自动分析风险、引用法规"},
        {"id": "project_created", "name": "项目创建", "description": "新建审计项目时提供方法论指导"},
        {"id": "issue_identified", "name": "问题识别", "description": "识别审计问题后自动定性、引用法规"},
        {"id": "report_generation", "name": "报告生成", "description": "生成报告时自动规范格式、补充法规"},
        {"id": "rectification", "name": "整改跟踪", "description": "整改阶段提供整改建议和制度完善方案"},
    ]
    return api_success(data={"scenes": scenes})


@router.get("/expert-perspectives", summary="列出所有专家视角")
async def list_expert_perspectives(
    user: dict = Depends(get_current_user),
):
    perspectives = [
        {"id": "shixian", "name": "时现视角", "description": "建设项目全流程审计、PPP审计、防未病五阶段"},
        {"id": "yinping", "name": "尹平视角", "description": "免疫系统论、国家治理、体制改革、十维度分析"},
        {"id": "zhengshiqiao", "name": "郑石桥视角", "description": "整改闭环、责任认定、问责机制、制度审计"},
        {"id": "chen_yiwei", "name": "陈奕蔚视角", "description": "企业会计准则、会计处理、合并报表、收入确认"},
        {"id": "advisory_board", "name": "专家顾问团", "description": "多视角综合评审、复杂疑难问题会诊"},
    ]
    return api_success(data={"perspectives": perspectives})
