"""
深度学习审计问题识别系统 - API接口
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, BackgroundTasks, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

PROJECT_ROOT = Path(__file__).parent.parent
import sys

from app.api.deps import get_current_active_user

sys.path.insert(0, str(PROJECT_ROOT))


router = APIRouter(


    dependencies=[Depends(get_current_active_user)]


)

system = None


def get_system():
    global system
    if system is None:
        from app.deep_learning import create_system

        system = create_system(
            base_path=str(PROJECT_ROOT), output_dir=str(PROJECT_ROOT / "dl_output")
        )
    return system


class DetectRequest(BaseModel):
    text: str = Field(..., description="要检测的文本")
    model_path: Optional[str] = Field(None, description="模型路径")


class DetectResponse(BaseModel):
    results: List[Dict[str, Any]]
    total: int
    processing_time: float


class FeedbackRequest(BaseModel):
    text: str
    predicted_label: int
    predicted_category: str
    predicted_confidence: float
    actual_label: int
    actual_category: str
    feedback_type: str = "user"


class FeedbackResponse(BaseModel):
    record_id: str
    is_correct: bool
    message: str


class TrainRequest(BaseModel):
    epochs: int = 10
    batch_size: int = 16
    learning_rate: float = 2e-5
    augment: bool = True
    target_count: int = 2000


class TrainResponse(BaseModel):
    status: str
    message: str
    metrics: Optional[Dict[str, Any]] = None


class SystemStatus(BaseModel):
    initialized: bool
    feedback_stats: Dict[str, Any]
    active_model_version: Optional[Dict[str, Any]]
    timestamp: str


@router.get("/")
async def root():
    return {
        "name": "深度学习审计问题识别系统",
        "version": "1.0.0",
        "status": "running",
        "endpoints": [
            "/detect - 检测审计问题",
            "/detect/file - 从文件检测",
            "/feedback - 添加反馈",
            "/train - 训练模型",
            "/retrain - 检查并重新训练",
            "/status - 系统状态",
        ],
    }


@router.post("/detect", response_model=DetectResponse)
async def detect_issues(request: DetectRequest):
    import time

    start_time = time.time()

    try:
        sys = get_system()

        if request.model_path:
            sys.load_model(request.model_path)

        results = sys.detect_issues(request.text)

        processing_time = time.time() - start_time

        return DetectResponse(
            results=results, total=len(results), processing_time=round(processing_time, 3)
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/detect/file")
async def detect_from_file(file: UploadFile = File(...)):
    import time

    start_time = time.time()

    try:
        sys = get_system()

        import tempfile

        from app.services.document_parser_optimized import create_parser

        with tempfile.NamedTemporaryFile(delete=False, suffix=Path(file.filename).suffix) as tmp:
            content = await file.read()
            tmp.write(content)
            tmp_path = tmp.name

        parser = create_parser()
        parsed = parser.parse_files([tmp_path])

        os.unlink(tmp_path)

        results = []
        for doc in parsed.get("documents", []):
            doc_results = sys.detect_from_document(doc)
            results.extend(doc_results)

        processing_time = time.time() - start_time

        return {
            "filename": file.filename,
            "results": results,
            "total": len(results),
            "processing_time": round(processing_time, 3),
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/feedback", response_model=FeedbackResponse)
async def add_feedback(request: FeedbackRequest):
    try:
        sys = get_system()

        result = sys.add_feedback(
            text=request.text,
            prediction={
                "label": request.predicted_label,
                "category": request.predicted_category,
                "confidence": request.predicted_confidence,
            },
            actual={"label": request.actual_label, "category": request.actual_category},
            feedback_type=request.feedback_type,
        )

        return FeedbackResponse(
            record_id=result["record_id"], is_correct=result["is_correct"], message="反馈已添加"
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/train", response_model=TrainResponse)
async def train_model(request: TrainRequest, background_tasks: BackgroundTasks):
    try:
        sys = get_system()

        collected_data_path = Path(sys.output_dir) / "collected_data" / "audit_dataset.json"

        if not collected_data_path.exists():
            return TrainResponse(status="error", message="请先收集数据，调用 /collect 端点")

        with open(collected_data_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        documents = data["documents"]
        issues = data["issues"]

        train_set, val_set, test_set = sys.prepare_training_data(
            documents, issues, augment=request.augment, target_count=request.target_count
        )

        metrics = sys.train_model(train_set, val_set, test_set)

        return TrainResponse(status="success", message="模型训练完成", metrics=metrics)

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/collect")
async def collect_data():
    try:
        sys = get_system()
        documents, issues = sys.collect_data()

        return {
            "status": "success",
            "documents_collected": len(documents),
            "issues_extracted": len(issues),
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/retrain")
async def check_and_retrain():
    try:
        sys = get_system()
        result = sys.check_and_retrain()

        return {
            "status": "success",
            "need_retrain": result["need_retrain"],
            "reason": result["reason"],
            "retrain_result": result.get("retrain_result"),
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/status", response_model=SystemStatus)
async def get_status():
    try:
        sys = get_system()
        status = sys.get_system_status()

        return SystemStatus(
            initialized=status["initialized"],
            feedback_stats=status.get("feedback_stats", {}),
            active_model_version=status.get("active_model_version"),
            timestamp=status["timestamp"],
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/models")
async def list_models():
    try:
        sys = get_system()
        versions = sys.version_manager.versions

        return {"versions": versions, "active": sys.version_manager.get_active_version()}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/models/{version_id}/activate")
async def activate_model(version_id: str):
    try:
        sys = get_system()
        success = sys.version_manager.activate_version(version_id)

        if success:
            active = sys.version_manager.get_active_version()
            if active:
                sys.load_model(active["model_path"])

        return {"status": "success" if success else "failed", "version_id": version_id}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/learning/report")
async def get_learning_report():
    try:
        sys = get_system()
        report = sys.learner.get_learning_report()

        return report

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8002)
