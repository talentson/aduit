import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Body, File, Form, HTTPException, UploadFile

from app.data_collection.manager import collection_manager, source_manager
from app.data_collection.quality.evaluator import DataQualityEvaluator
from app.data_collection.utils.common import generate_task_id, validate_config

from app.api.deps import get_current_active_user

router = APIRouter(prefix="/api/data_collection", tags=["数据采集"],

    dependencies=[Depends(get_current_active_user)]

)

quality_evaluator = DataQualityEvaluator()


@router.post("/collect/erp")
async def collect_erp_data(
    system_name: str = Form(...),
    source_path: str = Form(...),
    output_format: str = Form(default="JSON"),
    output_path: Optional[str] = Form(None),
) -> Dict[str, Any]:
    """采集ERP数据"""
    try:
        # 验证参数
        config = {
            "system_name": system_name,
            "source_path": source_path,
            "output_format": output_format,
            "output_path": output_path,
        }

        validation = validate_config(config, ["system_name", "source_path"])
        if not validation["valid"]:
            raise HTTPException(
                status_code=400, detail=f"缺少必要参数: {validation['missing_fields']}"
            )

        # 创建任务
        task_id = generate_task_id()
        task = collection_manager.DataCollectionTask(
            task_id=task_id, source_type="erp", config=config, priority=1
        )

        # 添加任务到队列
        collection_manager.add_task(task)

        return {"success": True, "task_id": task_id, "message": "ERP数据采集任务已添加到队列"}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/collect/document")
async def collect_document_data(
    file_paths: str = Form(...),
    enable_ocr: bool = Form(default=True),
    max_workers: int = Form(default=8),
) -> Dict[str, Any]:
    """采集文档数据"""
    try:
        # 解析文件路径列表
        file_path_list = json.loads(file_paths)
        if not isinstance(file_path_list, list):
            file_path_list = [file_path_list]

        # 验证参数
        config = {
            "file_paths": file_path_list,
            "enable_ocr": enable_ocr,
            "max_workers": max_workers,
        }

        validation = validate_config(config, ["file_paths"])
        if not validation["valid"]:
            raise HTTPException(
                status_code=400, detail=f"缺少必要参数: {validation['missing_fields']}"
            )

        # 创建任务
        task_id = generate_task_id()
        task = collection_manager.DataCollectionTask(
            task_id=task_id, source_type="document", config=config, priority=1
        )

        # 添加任务到队列
        collection_manager.add_task(task)

        return {
            "success": True,
            "task_id": task_id,
            "message": f"文档数据采集任务已添加到队列，共{len(file_path_list)}个文件",
        }

    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="file_paths参数格式错误，应为JSON格式的列表")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/collect/web")
async def collect_web_data(
    url: str = Form(...),
    data_type: str = Form(default="general"),
    max_retries: int = Form(default=3),
) -> Dict[str, Any]:
    """采集网络数据"""
    try:
        # 验证参数
        config = {"url": url, "data_type": data_type, "max_retries": max_retries}

        validation = validate_config(config, ["url"])
        if not validation["valid"]:
            raise HTTPException(
                status_code=400, detail=f"缺少必要参数: {validation['missing_fields']}"
            )

        # 创建任务
        task_id = generate_task_id()
        task = collection_manager.DataCollectionTask(
            task_id=task_id, source_type="web", config=config, priority=1
        )

        # 添加任务到队列
        collection_manager.add_task(task)

        return {"success": True, "task_id": task_id, "message": "网络数据采集任务已添加到队列"}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/collect/iot")
async def collect_iot_data(
    data_type: str = Form(...),
    source_path: Optional[str] = Form(None),
    config: Optional[str] = Form(None),
) -> Dict[str, Any]:
    """采集物联网数据"""
    try:
        # 解析配置
        iot_config = {}
        if config:
            try:
                iot_config = json.loads(config)
            except json.JSONDecodeError:
                raise HTTPException(status_code=400, detail="config参数格式错误，应为JSON格式")

        # 验证参数
        task_config = {"data_type": data_type, "source_path": source_path, **iot_config}

        validation = validate_config(task_config, ["data_type"])
        if not validation["valid"]:
            raise HTTPException(
                status_code=400, detail=f"缺少必要参数: {validation['missing_fields']}"
            )

        # 创建任务
        task_id = generate_task_id()
        task = collection_manager.DataCollectionTask(
            task_id=task_id, source_type="iot", config=task_config, priority=1
        )

        # 添加任务到队列
        collection_manager.add_task(task)

        return {"success": True, "task_id": task_id, "message": "物联网数据采集任务已添加到队列"}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/task/{task_id}")
async def get_task_status(task_id: str) -> Dict[str, Any]:
    """获取任务状态"""
    try:
        status = collection_manager.get_task_status(task_id)
        if not status:
            raise HTTPException(status_code=404, detail=f"任务不存在: {task_id}")
        return status
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/tasks")
async def list_tasks() -> Dict[str, Any]:
    """列出所有任务"""
    try:
        pending = collection_manager.get_pending_tasks()
        running = collection_manager.get_running_tasks()
        completed = collection_manager.get_completed_tasks()

        return {
            "pending": pending,
            "running": running,
            "completed": completed,
            "total": len(pending) + len(running) + len(completed),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/evaluate")
async def evaluate_data_quality(
    data: Dict[str, Any] = Body(...), data_type: str = Body(default="general")
) -> Dict[str, Any]:
    """评估数据质量"""
    try:
        evaluation = quality_evaluator.evaluate(data, data_type)
        report = quality_evaluator.generate_quality_report(evaluation)

        return {"success": True, "evaluation": evaluation, "report": report}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/source/register")
async def register_data_source(
    source_id: str = Form(...), source_type: str = Form(...), config: str = Form(...)
) -> Dict[str, Any]:
    """注册数据源"""
    try:
        # 解析配置
        try:
            source_config = json.loads(config)
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="config参数格式错误，应为JSON格式")

        # 注册数据源
        source_manager.register_source(source_id, source_type, source_config)

        return {"success": True, "message": f"数据源 {source_id} 注册成功"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/sources")
async def list_data_sources() -> Dict[str, Any]:
    """列出所有数据源"""
    try:
        sources = source_manager.list_sources()
        return {"success": True, "sources": sources}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/")
async def collect_user_behavior_data(
    events: List[Dict[str, Any]] = Body(..., embed=True)
) -> Dict[str, Any]:
    """收集用户行为数据"""
    try:
        import logging

        logger = logging.getLogger(__name__)

        # 验证事件数据
        if not events or not isinstance(events, list):
            raise HTTPException(status_code=400, detail="事件数据格式错误")

        # 处理事件数据
        for event in events:
            # 可以在这里添加数据处理逻辑，例如存储到数据库或日志文件
            logger.info(f"User behavior event: {event.get('event_type')}")

        # 可以添加数据存储逻辑
        # 例如保存到文件或数据库

        return {
            "success": True,
            "message": f"成功接收 {len(events)} 个事件",
            "received_events": len(events),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"处理用户行为数据失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
