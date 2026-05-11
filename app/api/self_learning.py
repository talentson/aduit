"""
AI自我学习模块API
"""

import json
from app.core.logger import logger
import os
import shutil
import tempfile
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from app.api.deps import get_current_active_user

# logger migrated to app.core.logger
router = APIRouter(
    dependencies=[Depends(get_current_active_user)]
)

_evolution_engine = None
_ai_self_learning = None


def get_evolution_engine():
    global _evolution_engine
    if _evolution_engine is None:
        from app.ai.self_evolution import evolution_engine

        _evolution_engine = evolution_engine
    return _evolution_engine

def get_ai_self_learning():
    global _ai_self_learning
    if _ai_self_learning is None:
        from app.ai.self_learning import ai_self_learning

        _ai_self_learning = ai_self_learning
    return _ai_self_learning


class LearningDataRequest(BaseModel):
    audit_id: str
    project_name: str
    audit_target: str
    audit_period: str
    issues: List[Dict[str, Any]]


class PriorityRequest(BaseModel):
    issues: List[Dict[str, Any]]


@router.get("/evolution/statistics")
async def get_evolution_statistics():
    try:
        return {"success": True, "data": get_evolution_engine().get_evolution_statistics()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/evolution/learning-data")
async def add_learning_data(request: LearningDataRequest):
    try:
        engine = get_evolution_engine()
        engine.add_learning_data(
            request.audit_id,
            request.project_name,
            request.audit_target,
            request.audit_period,
            request.issues,
        )
        return {"success": True, "message": "添加成功"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/evolution/prioritize")
async def prioritize_issues(request: PriorityRequest):
    try:
        return {"success": True, "data": get_evolution_engine().prioritize_issues(request.issues)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/evolution/risk-assessment")
async def assess_risk(request: PriorityRequest):
    try:
        return {"success": True, "data": get_evolution_engine().assess_risk(request.issues)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/evolution/update-rules")
async def update_rules():
    try:
        get_evolution_engine().update_rules()
        return {"success": True, "message": "规则更新完成"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/active/status")
async def get_active_learning_status():
    return {"success": True, "data": {"learning_running": False}}


@router.post("/analyze-with-learning")
async def analyze_with_learning(request: LearningDataRequest):
    try:
        engine = get_evolution_engine()
        engine.add_learning_data(
            request.audit_id,
            request.project_name,
            request.audit_target,
            request.audit_period,
            request.issues,
        )
        prioritized = engine.prioritize_issues(request.issues)
        risk = engine.assess_risk(request.issues)
        stats = engine.get_evolution_statistics()
        return {
            "success": True,
            "data": {
                "prioritized_issues": prioritized,
                "risk_assessment": risk,
                "evolution_statistics": stats,
            },
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/system/learning-report")
async def get_learning_report():
    try:
        stats = get_evolution_engine().get_evolution_statistics()
        return {
            "success": True,
            "data": {"self_evolution": stats, "active_learning": {"running": False}},
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


def _parse_text_file(file_path: str) -> str:
    for enc in ["utf-8", "gbk", "gb2312"]:
        try:
            with open(file_path, "r", encoding=enc) as f:
                return f.read()
        except (UnicodeDecodeError, FileNotFoundError):
            continue
    return ""


@router.post("/train-from-docs")
async def train_from_documents(
    files: List[UploadFile] = File(...),
    category: Optional[str] = Form(None),
    project_name: str = Form("训练"),
    audit_target: str = Form("训练数据"),
    audit_period: str = Form("2024"),
):
    import shutil
    import tempfile

    temp_dir = tempfile.mkdtemp()
    try:
        parsed_docs = []

        for uploaded_file in files:
            file_path = os.path.join(temp_dir, uploaded_file.filename)
            content = await uploaded_file.read()
            with open(file_path, "wb") as f:
                f.write(content)

            text = _parse_text_file(file_path)
            if text and len(text.strip()) > 0:
                parsed_docs.append({"content": text[:30000], "file_name": uploaded_file.filename})

        if not parsed_docs:
            return {"success": False, "error": "请上传文本文件(.txt)"}

        keywords = {
            "预算执行问题": ["预算", "超支", "挪用", "偏差"],
            "工程建设项目问题": ["工程", "招标", "中标", "施工"],
            "政府采购问题": ["采购", "招标", "投标", "合同"],
            "资产管理问题": ["资产", "闲置", "流失", "盘亏"],
            "财务收支问题": ["收入", "支出", "违规", "招待"],
        }

        issues = []
        for doc in parsed_docs:
            content = doc["content"]
            cat = category or "其他问题"

            if cat in keywords:
                for kw in keywords[cat]:
                    if kw in content:
                        issues.append(
                            {
                                "category": cat,
                                "description": content[:200],
                                "severity": "一般",
                                "confidence": 0.7,
                            }
                        )
                        break
            else:
                for c, kws in keywords.items():
                    for kw in kws:
                        if kw in content:
                            issues.append(
                                {
                                    "category": c,
                                    "description": content[:200],
                                    "severity": "一般",
                                    "confidence": 0.5,
                                }
                            )
                            break

        if not issues:
            issues = [
                {
                    "category": category or "其他问题",
                    "description": "训练数据",
                    "severity": "一般",
                    "confidence": 0.5,
                }
            ]

        engine = get_evolution_engine()
        result = engine.train_model_from_documents(parsed_docs, issues, category)

        return {
            "success": True,
            "data": {
                "documents_processed": len(parsed_docs),
                "issues_extracted": len(issues),
                "model_version": result.get("model_version", "v1"),
                "message": result.get("message", "完成"),
                "model_info": result.get("model_info"),
                "model_files": result.get("model_files"),
            },
        }
    except Exception as e:
        logger.error(f"训练失败: {e}")
        return {"success": False, "error": str(e)}
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


@router.get("/model/status")
async def get_model_status():
    try:
        return {"success": True, "data": get_evolution_engine().get_model_status()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/self-learning/start")
async def start_self_learning():
    try:
        get_ai_self_learning().start()
        return {"success": True, "message": "AI自我学习系统已启动"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/self-learning/stop")
async def stop_self_learning():
    try:
        get_ai_self_learning().stop()
        return {"success": True, "message": "AI自我学习系统已停止"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/self-learning/status")
async def get_self_learning_status():
    try:
        return {"success": True, "data": get_ai_self_learning().get_learning_status()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
