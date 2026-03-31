"""
统一审计助手API端点
提供与审计训练大模型、个人知识库和AuditWen的深度整合接口
"""

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import time

from app.services.unified_audit_assistant import (
    get_unified_assistant,
    UnifiedAuditAssistant,
    TaskType,
    Intent
)
from app.api.deps import get_current_active_user
from app.services.self_evolution import (
    get_evolution_engine,
    SelfEvolutionEngine,
    FeedbackType,
    EvolutionType
)
from app.core.logger import logger

router = APIRouter(prefix="/api/v1/assistant", tags=["统一审计助手"],

    dependencies=[Depends(get_current_active_user)]

)


class ChatRequest(BaseModel):
    """对话请求"""
    message: str
    session_id: str = "default"
    user_id: str = "default"
    context: Optional[Dict[str, Any]] = None
    model_name: Optional[str] = None


class ChatResponse(BaseModel):
    """对话响应"""
    success: bool
    session_id: str
    task_type: str
    data: Optional[Dict[str, Any]] = None
    errors: List[str] = []
    processing_time: float


class FeedbackRequest(BaseModel):
    """反馈请求"""
    content_type: str
    content_id: str
    feedback_type: str
    content: str
    user_id: str = "default"
    session_id: str = ""
    metadata: Optional[Dict[str, Any]] = None


class EvaluationRequest(BaseModel):
    """评估请求"""
    content_type: str
    content_id: str
    accuracy: float = Query(ge=0.0, le=1.0)
    relevance: float = Query(ge=0.0, le=1.0)
    coherence: float = Query(ge=0.0, le=1.0)
    efficiency: float = Query(ge=0.0, le=1.0)
    metadata: Optional[Dict[str, Any]] = None


class WorkflowRequest(BaseModel):
    """工作流请求"""
    documents: List[str]
    steps: Optional[List[str]] = None


class SessionPreferenceRequest(BaseModel):
    """会话偏好请求"""
    session_id: str
    key: str
    value: Any


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    统一对话接口

    智能识别用户意图并调用相应服务：
    - 审计分析：分析审计文档，识别违规问题
    - 知识查询：从知识库检索相关信息
    - 报告生成：生成审计报告
    - 问答：回答审计相关问题
    - 文档导入：批量导入审计资料
    - 图谱构建：构建知识图谱
    """
    start_time = time.time()

    try:
        assistant = get_unified_assistant()

        result = assistant.process(
            user_input=request.message,
            session_id=request.session_id,
            user_id=request.user_id,
            context=request.context,
            model_name=request.model_name
        )

        return ChatResponse(
            success=result.success,
            session_id=request.session_id,
            task_type=result.task_type.value,
            data=result.data,
            errors=result.errors,
            processing_time=time.time() - start_time
        )

    except Exception as e:
        logger.error(f"对话处理失败: {e}")
        return ChatResponse(
            success=False,
            session_id=request.session_id,
            task_type="unknown",
            errors=[str(e)],
            processing_time=time.time() - start_time
        )


@router.post("/feedback")
async def record_feedback(request: FeedbackRequest):
    """
    记录反馈

    用于记录用户对系统输出的反馈，
    系统会根据反馈自动进行优化调整
    """
    try:
        engine = get_evolution_engine()

        feedback_type_map = {
            "positive": FeedbackType.POSITIVE,
            "negative": FeedbackType.NEGATIVE,
            "correction": FeedbackType.CORRECTION,
            "suggestion": FeedbackType.SUGGESTION
        }

        feedback_type = feedback_type_map.get(request.feedback_type, FeedbackType.POSITIVE)

        feedback_id = engine.record_feedback(
            content_type=request.content_type,
            content_id=request.content_id,
            feedback_type=feedback_type,
            content=request.content,
            user_id=request.user_id,
            session_id=request.session_id,
            metadata=request.metadata
        )

        unprocessed = engine.get_unprocessed_feedback_count()

        return {
            "success": True,
            "feedback_id": feedback_id,
            "unprocessed_count": unprocessed,
            "message": "反馈已记录，系统将根据反馈进行优化"
        }

    except Exception as e:
        logger.error(f"反馈记录失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/evaluate")
async def evaluate_output(request: EvaluationRequest):
    """
    评估输出

    对系统输出进行多维度评估
    """
    try:
        engine = get_evolution_engine()

        metric_name = engine.record_evaluation(
            content_type=request.content_type,
            content_id=request.content_id,
            accuracy=request.accuracy,
            relevance=request.relevance,
            coherence=request.coherence,
            efficiency=request.efficiency,
            metadata=request.metadata
        )

        trend = engine.get_performance_trend(metric_name)

        return {
            "success": True,
            "metric_name": metric_name,
            "trend": trend
        }

    except Exception as e:
        logger.error(f"评估失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/workflow/run")
async def run_audit_workflow(request: WorkflowRequest):
    """
    运行审计工作流

    按顺序执行：导入 -> 分析 -> 图谱构建 -> 报告生成
    """
    try:
        assistant = get_unified_assistant()
        orchestrator = assistant._orchestrator if hasattr(assistant, '_orchestrator') else None

        if not orchestrator:
            from app.services.unified_audit_assistant import AuditWorkflowOrchestrator
            orchestrator = AuditWorkflowOrchestrator(assistant)

        results = orchestrator.run_audit_pipeline(
            documents=request.documents,
            steps=request.steps
        )

        return {
            "success": True,
            "workflow_id": hashlib.md5(str(time.time()).encode()).hexdigest()[:12],
            "results": results
        }

    except Exception as e:
        logger.error(f"工作流执行失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/session/{session_id}/context")
async def get_session_context(session_id: str):
    """
    获取会话上下文

    返回当前会话的上下文信息
    """
    try:
        assistant = get_unified_assistant()
        context = assistant.get_session_context(session_id)

        if context is None:
            raise HTTPException(status_code=404, detail="会话不存在")

        return {
            "success": True,
            "session_id": session_id,
            "context": context
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取会话上下文失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/session/{session_id}/history")
async def get_session_history(session_id: str, limit: int = Query(default=10, le=100)):
    """
    获取会话历史

    返回会话的交互历史记录
    """
    try:
        assistant = get_unified_assistant()
        history = assistant.get_session_history(session_id)

        return {
            "success": True,
            "session_id": session_id,
            "history": history[:limit],
            "total": len(history)
        }

    except Exception as e:
        logger.error(f"获取会话历史失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/session/preference")
async def set_session_preference(request: SessionPreferenceRequest):
    """
    设置会话偏好

    自定义会话的行为参数
    """
    try:
        assistant = get_unified_assistant()

        assistant.set_session_preference(
            session_id=request.session_id,
            key=request.key,
            value=request.value
        )

        return {
            "success": True,
            "message": f"偏好 {request.key} 已设置为 {request.value}"
        }

    except Exception as e:
        logger.error(f"设置会话偏好失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/session/{session_id}")
async def clear_session(session_id: str):
    """
    清除会话

    删除指定会话及其历史记录
    """
    try:
        assistant = get_unified_assistant()
        assistant.clear_session(session_id)

        return {
            "success": True,
            "message": f"会话 {session_id} 已清除"
        }

    except Exception as e:
        logger.error(f"清除会话失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/evolution/history")
async def get_evolution_history(
    limit: int = Query(default=10, le=100),
    evolution_type: Optional[str] = None
):
    """
    获取进化历史

    查看系统的自我优化记录
    """
    try:
        engine = get_evolution_engine()

        evo_type = None
        if evolution_type:
            try:
                evo_type = EvolutionType(evolution_type)
            except ValueError:
                pass

        history = engine.get_evolution_history(
            limit=limit,
            evolution_type=evo_type
        )

        return {
            "success": True,
            "history": history,
            "total": len(history)
        }

    except Exception as e:
        logger.error(f"获取进化历史失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/evolution/performance/{metric_name}")
async def get_performance_trend(metric_name: str, days: int = Query(default=7, ge=1, le=90)):
    """
    获取性能趋势

    查看特定指标的性能变化趋势
    """
    try:
        engine = get_evolution_engine()

        trend = engine.get_performance_trend(metric_name, days=days)

        return {
            "success": True,
            "metric_name": metric_name,
            "trend": trend
        }

    except Exception as e:
        logger.error(f"获取性能趋势失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/evolution/health")
async def get_system_health():
    """
    获取系统健康状态

    评估系统当前的进化状态和性能
    """
    try:
        engine = get_evolution_engine()
        health = engine.get_system_health()

        return {
            "success": True,
            "health": health
        }

    except Exception as e:
        logger.error(f"获取系统健康状态失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/intents")
async def list_supported_intents():
    """
    获取支持的意图类型

    返回系统支持的所有用户意图类型
    """
    intents = [
        {
            "intent": Intent.ANALYZE_AUDIT.value,
            "name": "审计分析",
            "description": "分析审计文档，识别违规问题和风险点",
            "keywords": ["审计", "分析", "问题", "风险"]
        },
        {
            "intent": Intent.QUERY_KNOWLEDGE.value,
            "name": "知识查询",
            "description": "从知识库检索相关法规、案例和经验",
            "keywords": ["查询", "搜索", "知识库", "法规"]
        },
        {
            "intent": Intent.GENERATE_REPORT.value,
            "name": "报告生成",
            "description": "自动生成审计报告",
            "keywords": ["报告", "生成", "撰写"]
        },
        {
            "intent": Intent.ASK_QUESTION.value,
            "name": "问答",
            "description": "回答审计相关问题",
            "keywords": ["为什么", "如何", "怎么办", "是什么"]
        },
        {
            "intent": Intent.IMPORT_DOCUMENT.value,
            "name": "文档导入",
            "description": "批量导入审计资料",
            "keywords": ["导入", "上传", "批量"]
        },
        {
            "intent": Intent.BUILD_GRAPH.value,
            "name": "图谱构建",
            "description": "构建知识图谱，分析实体关系",
            "keywords": ["图谱", "关系", "实体"]
        }
    ]

    return {
        "success": True,
        "intents": intents
    }


@router.get("/models")
async def list_available_models():
    """
    获取可用模型

    返回系统支持的AI模型列表
    """
    try:
        from app.services.llm_service import llm_manager

        models = llm_manager.list_models()

        model_info = []
        for model in models:
            info = {
                "name": model,
                "type": "unknown",
                "capabilities": ["chat", "embed"]
            }

            if "qwen" in model.lower():
                info["type"] = "阿里通义千问"
                info["capabilities"] = ["chat", "embed", "function_call"]
            elif "llama" in model.lower():
                info["type"] = "Meta Llama"
                info["capabilities"] = ["chat", "embed"]
            elif "deepseek" in model.lower():
                info["type"] = "DeepSeek"
                info["capabilities"] = ["chat", "embed", "code"]
            elif "auditwen" in model.lower():
                info["type"] = "AuditWen审计大模型"
                info["capabilities"] = ["chat", "audit_analysis", "regulation_matching"]
            elif "gpt" in model.lower():
                info["type"] = "OpenAI GPT"
                info["capabilities"] = ["chat", "embed", "function_call"]

            model_info.append(info)

        return {
            "success": True,
            "models": model_info,
            "total": len(model_info)
        }

    except Exception as e:
        logger.error(f"获取模型列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


import hashlib
