"""
增强功能API路由
整合批量导入导出、知识图谱、训练数据处理和提示词管理
"""

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import os
import tempfile
import asyncio
import json
from pathlib import Path

from app.services.knowledge_import_export import (
    get_import_export_manager,
    KnowledgeImportExportManager,
    ExportFormat,
    ImportStatus
)
from app.api.deps import get_current_active_user
from app.services.knowledge_graph import (
    get_knowledge_graph_service,
    KnowledgeGraphService
)
from app.services.training_data_processor import (
    get_training_pipeline,
    AuditTrainingDataPipeline
)
from app.services.prompt_engineering import (
    get_prompt_engine,
    PromptEngine,
    PromptType,
    AuditScene
)
from app.core.logger import logger

router = APIRouter(prefix="/api/v1/optimization", tags=["增强功能"],

    dependencies=[Depends(get_current_active_user)]

)


class BatchImportRequest(BaseModel):
    """批量导入请求"""
    file_paths: List[str]
    session_id: Optional[str] = None


class BatchImportResponse(BaseModel):
    """批量导入响应"""
    session_id: str
    total_files: int
    status: str


class ExportRequest(BaseModel):
    """导出请求"""
    knowledge_data: List[Dict[str, Any]]
    export_format: str = "json"
    output_dir: Optional[str] = None


class ExportResponse(BaseModel):
    """导出响应"""
    success: bool
    output_path: Optional[str] = None
    file_size: int = 0
    item_count: int = 0


class GraphBuildRequest(BaseModel):
    """图谱构建请求"""
    documents: List[Dict[str, Any]]
    batch_size: int = 10


class GraphQueryRequest(BaseModel):
    """图谱查询请求"""
    query_type: str
    entity_name: Optional[str] = None
    source_name: Optional[str] = None
    target_name: Optional[str] = None
    max_depth: int = 3
    entity_type: Optional[str] = None


class TrainingDataRequest(BaseModel):
    """训练数据处理请求"""
    input_files: List[str]
    output_dir: Optional[str] = None
    output_format: str = "jsonl"
    labels: Optional[List[str]] = None


class PromptRenderRequest(BaseModel):
    """提示词渲染请求"""
    template_id: str
    variables: Dict[str, Any]


class PromptCreateRequest(BaseModel):
    """提示词创建请求"""
    name: str
    template_type: str
    scene: str
    content: str
    description: str = ""
    tags: Optional[List[str]] = None


@router.post("/import/batch", response_model=BatchImportResponse)
async def batch_import(request: BatchImportRequest):
    """
    批量导入知识库文件

    支持 PDF、Word、Excel、Markdown、TXT 等格式
    返回导入会话ID，可用于查询进度
    """
    try:
        manager = get_import_export_manager()
        session = manager.create_import_session(request.file_paths, request.session_id)

        return BatchImportResponse(
            session_id=session.session_id,
            total_files=session.total_files,
            status=session.status.value
        )

    except Exception as e:
        logger.error(f"批量导入失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/import/{session_id}/status")
async def get_import_status(session_id: str):
    """
    获取导入会话状态

    返回当前导入进度、成功率等信息
    """
    try:
        manager = get_import_export_manager()
        session = manager.get_session(session_id)

        if not session:
            raise HTTPException(status_code=404, detail="会话不存在")

        return {
            "session_id": session.session_id,
            "total_files": session.total_files,
            "processed_files": session.processed_files,
            "success_count": session.success_count,
            "failed_count": session.failed_count,
            "progress": session.get_progress(),
            "status": session.status.value,
            "tasks": [t.to_dict() for t in session.tasks]
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取状态失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/import/{session_id}/resume")
async def resume_import(session_id: str):
    """
    恢复导入会话

    从上次中断的位置继续导入
    """
    try:
        manager = get_import_export_manager()
        session = manager.resume_import_session(session_id)

        if not session:
            raise HTTPException(status_code=404, detail="会话不存在")

        return {
            "success": True,
            "session_id": session.session_id,
            "status": session.status.value,
            "resumed_tasks": sum(1 for t in session.tasks if t.status == ImportStatus.PENDING)
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"恢复导入失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/import/{session_id}/cancel")
async def cancel_import(session_id: str):
    """
    取消导入会话
    """
    try:
        manager = get_import_export_manager()
        success = manager.cancel_session(session_id)

        if not success:
            raise HTTPException(status_code=404, detail="会话不存在")

        return {"success": True, "message": "导入会话已取消"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"取消导入失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/import/{session_id}/stream")
async def stream_import_progress(session_id: str):
    """
    流式获取导入进度

    返回 Server-Sent Events 格式的实时进度
    """
    try:
        manager = get_import_export_manager()
        session = manager.get_session(session_id)

        if not session:
            raise HTTPException(status_code=404, detail="会话不存在")

        async def event_generator():
            while session.processed_files < session.total_files:
                session_data = session.to_dict()
                session_data["completed"] = False
                yield f"data: {json.dumps(session_data)}\n\n"
                await asyncio.sleep(1)
            
            final_data = session.to_dict()
            final_data["completed"] = True
            yield f"data: {json.dumps(final_data)}\n\n"

        return StreamingResponse(event_generator(), media_type="text/event-stream")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"流式进度获取失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/export")
async def export_knowledge(request: ExportRequest):
    """
    导出知识库

    支持 JSON、JSONL、ZIP(JSON)、ZIP(Markdown)、CSV 格式
    """
    try:
        manager = get_import_export_manager()

        format_map = {
            "json": ExportFormat.JSON,
            "jsonl": ExportFormat.JSONL,
            "zip_json": ExportFormat.ZIP_JSON,
            "zip_markdown": ExportFormat.ZIP_MARKDOWN,
            "csv": ExportFormat.CSV
        }

        export_format = format_map.get(request.export_format, ExportFormat.JSON)

        result = manager.export_knowledge(
            knowledge_data=request.knowledge_data,
            export_format=export_format,
            output_dir=request.output_dir
        )

        return result

    except Exception as e:
        logger.error(f"导出失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/graph/build")
async def build_knowledge_graph(request: GraphBuildRequest):
    """
    构建知识图谱

    从文档中提取实体和关系，构建知识图谱
    """
    try:
        service = get_knowledge_graph_service()

        result = service.build_graph_from_documents(request.documents)

        return result

    except Exception as e:
        logger.error(f"图谱构建失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/graph/query")
async def query_knowledge_graph(request: GraphQueryRequest):
    """
    查询知识图谱

    支持实体查询、路径查询、子图查询等
    """
    try:
        service = get_knowledge_graph_service()

        if request.query_type == "entity":
            result = service.query_entity(request.entity_name or "")
        elif request.query_type == "path":
            result = service.query_path(
                request.source_name or "",
                request.target_name or "",
                request.max_depth
            )
        elif request.query_type == "subgraph":
            result = service.query_subgraph(
                request.entity_name or "",
                request.max_depth
            )
        elif request.query_type == "export":
            result = service.export_graph(format=request.entity_type or "json")
        else:
            raise HTTPException(status_code=400, detail=f"不支持的查询类型: {request.query_type}")

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"图谱查询失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/graph/statistics")
async def get_graph_statistics():
    """
    获取图谱统计信息
    """
    try:
        service = get_knowledge_graph_service()

        if not service.graph:
            return {
                "success": False,
                "message": "图谱尚未构建"
            }

        return {
            "success": True,
            "statistics": service.graph.statistics
        }

    except Exception as e:
        logger.error(f"获取统计失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/training/process")
async def process_training_data(request: TrainingDataRequest, background_tasks: BackgroundTasks):
    """
    处理训练数据

    批量处理文档，转换为训练数据格式
    """
    try:
        pipeline = get_training_pipeline()

        output_dir = request.output_dir or tempfile.gettempdir()

        result = pipeline.run_full_pipeline(
            input_files=request.input_files,
            output_dir=output_dir,
            output_format=request.output_format,
            labels=request.labels
        )

        return result

    except Exception as e:
        logger.error(f"训练数据处理失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/training/evaluate")
async def evaluate_training_data(
    items: List[Dict[str, Any]],
    min_quality: float = Query(default=0.6, ge=0.0, le=1.0)
):
    """
    评估训练数据质量

    对数据进行质量评估并过滤低质量数据
    """
    try:
        from app.services.training_data_processor import TrainingDataItem

        training_items = []
        for item_dict in items:
            item = TrainingDataItem(**item_dict)
            training_items.append(item)

        pipeline = get_training_pipeline()
        filtered = pipeline.evaluate_and_filter(training_items, min_quality)

        quality_dist = {}
        for item in training_items:
            quality = item.quality_score
            if quality >= 90:
                level = "excellent"
            elif quality >= 75:
                level = "good"
            elif quality >= 60:
                level = "fair"
            elif quality >= 40:
                level = "poor"
            else:
                level = "very_poor"
            quality_dist[level] = quality_dist.get(level, 0) + 1

        return {
            "success": True,
            "total_items": len(training_items),
            "filtered_items": len(filtered),
            "removed_items": len(training_items) - len(filtered),
            "quality_distribution": quality_dist
        }

    except Exception as e:
        logger.error(f"数据评估失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/training/augment")
async def augment_training_data(
    items: List[Dict[str, Any]],
    augmentation_types: Optional[List[str]] = None
):
    """
    增强训练数据

    通过同义词替换和改写等方式扩充数据
    """
    try:
        from app.services.training_data_processor import TrainingDataItem

        training_items = []
        for item_dict in items:
            item = TrainingDataItem(**item_dict)
            training_items.append(item)

        pipeline = get_training_pipeline()
        augmentation_types = augmentation_types or ["synonym", "paraphrase"]
        augmented = pipeline.augment_data(training_items, augmentation_types)

        return {
            "success": True,
            "original_count": len(training_items),
            "augmented_count": len(augmented),
            "augmentation_ratio": len(augmented) / len(training_items) if training_items else 0
        }

    except Exception as e:
        logger.error(f"数据增强失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/prompt/render")
async def render_prompt(request: PromptRenderRequest):
    """
    渲染提示词

    使用模板和变量生成最终提示词
    """
    try:
        engine = get_prompt_engine()
        rendered = engine.render_prompt(
            template_id=request.template_id,
            variables=request.variables
        )

        return {
            "success": True,
            "prompt": rendered
        }

    except Exception as e:
        logger.error(f"提示词渲染失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/prompt/templates")
async def list_prompt_templates(
    template_type: Optional[str] = None,
    scene: Optional[str] = None
):
    """
    列出提示词模板

    可按类型和场景筛选
    """
    try:
        engine = get_prompt_engine()

        if template_type:
            templates = engine.library.get_templates_by_type(PromptType(template_type))
        elif scene:
            templates = engine.library.get_templates_by_scene(AuditScene(scene))
        else:
            templates = list(engine.library.templates.values())

        return {
            "success": True,
            "templates": [
                {
                    "id": t.id,
                    "name": t.name,
                    "type": t.type.value,
                    "scene": t.scene.value,
                    "description": t.description,
                    "usage_count": t.usage_count,
                    "avg_rating": t.avg_rating,
                    "version": t.version
                }
                for t in templates if t.is_active
            ]
        }

    except Exception as e:
        logger.error(f"获取模板列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/prompt/templates")
async def create_prompt_template(request: PromptCreateRequest):
    """
    创建提示词模板

    添加新的提示词模板到库中
    """
    try:
        from app.services.prompt_engineering import PromptTemplate

        engine = get_prompt_engine()

        template = PromptTemplate(
            id=f"tpl_{hashlib.md5(str(time.time()).encode()).hexdigest()[:8]}",
            name=request.name,
            type=PromptType(request.template_type),
            scene=AuditScene(request.scene),
            content=request.content,
            description=request.description,
            tags=request.tags or [],
            created_at=datetime.now().isoformat()
        )

        success = engine.library.add_template(template)

        if not success:
            raise HTTPException(status_code=400, detail="模板ID已存在")

        return {
            "success": True,
            "template_id": template.id
        }

    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"无效的类型或场景: {e}")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建模板失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/prompt/evaluate")
async def evaluate_prompt(
    prompt_id: str,
    accuracy: float = Query(ge=0.0, le=1.0),
    relevance: float = Query(ge=0.0, le=1.0),
    coherence: float = Query(ge=0.0, le=1.0),
    efficiency: float = Query(ge=0.0, le=1.0),
    feedback: str = ""
):
    """
    评估提示词效果

    记录提示词的使用效果评分
    """
    try:
        engine = get_prompt_engine()

        result = engine.evaluate_prompt(
            prompt_id=prompt_id,
            output_quality={
                "accuracy": accuracy,
                "relevance": relevance,
                "coherence": coherence,
                "efficiency": efficiency
            },
            feedback=feedback
        )

        return {
            "success": True,
            "evaluation": {
                "overall_score": result.overall_score,
                "evaluated_at": result.evaluated_at
            }
        }

    except Exception as e:
        logger.error(f"评估失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/prompt/optimize")
async def optimize_prompt(
    template_id: str,
    optimization_goals: List[str],
    sample_inputs: List[Dict[str, Any]]
):
    """
    优化提示词

    基于优化目标改进提示词
    """
    try:
        engine = get_prompt_engine()
        optimizer = engine.optimizer

        result = optimizer.optimize_prompt(
            base_template_id=template_id,
            optimization_goals=optimization_goals,
            sample_inputs=sample_inputs
        )

        return result

    except Exception as e:
        logger.error(f"优化失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/sessions")
async def list_import_sessions():
    """
    列出所有导入会话
    """
    try:
        manager = get_import_export_manager()
        sessions = manager.get_all_sessions()

        return {
            "success": True,
            "sessions": sessions,
            "total": len(sessions)
        }

    except Exception as e:
        logger.error(f"获取会话列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


import hashlib
import time
from datetime import datetime
