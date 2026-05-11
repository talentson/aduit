"""
智能资料分析API端点
提供被审计单位资料的智能导入、分析、清单匹配功能
"""

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import StreamingResponse
import base64
import tempfile
import os

from app.auth.jwt import User, get_current_user
from app.core.logger import logger
from app.services.smart_material_analyzer import smart_material_analyzer
from app.services.document_generator import document_generator
from app.services.model_config_manager import ModelConfigManager, TaskType

router = APIRouter(tags=["智能资料分析"])


@router.post("/upload")
async def upload_materials(
    files: List[UploadFile] = File(..., description="上传被审计单位资料文件"),
    project_id: str = Form(default="", description="关联项目ID"),
    audit_type: str = Form(default="工程基本建设程序", description="审计类型"),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """上传并分析被审计单位资料"""
    try:
        saved_files = []
        temp_dir = tempfile.mkdtemp()

        for file in files:
            file_path = os.path.join(temp_dir, file.filename)
            with open(file_path, "wb") as f:
                content = await file.read()
                f.write(content)
            saved_files.append(file_path)

        analysis_result = await smart_material_analyzer.analyze_with_checklist(
            saved_files, audit_type
        )

        for file_path in saved_files:
            try:
                os.remove(file_path)
            except Exception as exc:
                logger.warning(f"[api.v1.endpoints.materials] Unhandled Exception: {exc}", exc_info=True)
                pass
        try:
            os.rmdir(temp_dir)
        except Exception as exc:
            logger.warning(f"[api.v1.endpoints.materials] Unhandled Exception: {exc}", exc_info=True)
            pass

        return {
            "success": True,
            "message": f"成功分析 {len(analysis_result['documents'])} 个文件",
            "data": analysis_result,
        }

    except Exception as e:
        logger.error(f"资料上传分析失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/analyze")
async def analyze_materials(
    file_paths: List[str],
    audit_type: str = "工程基本建设程序",
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """分析已上传的资料"""
    try:
        result = await smart_material_analyzer.analyze_with_checklist(file_paths, audit_type)
        return {
            "success": True,
            "data": result,
        }
    except Exception as e:
        logger.error(f"资料分析失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/generate-plan")
async def generate_audit_plan(
    project_id: str,
    file_paths: List[str],
    project_name: str,
    audit_target: str = "",
    team: List[Dict[str, str]] = None,
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """基于资料生成审计实施方案"""
    try:
        project_info = {
            "name": project_name,
            "description": f"对{audit_target}进行审计",
            "audit_target": audit_target,
            "team": team or [],
        }

        result = await smart_material_analyzer.generate_audit_plan(
            project_id, file_paths, project_info
        )

        plan_data = result["plan_data"]

        output_dir = "output/implementation_plans"
        os.makedirs(output_dir, exist_ok=True)
        output_path = os.path.join(
            output_dir, f"实施方案_{project_name}_{project_id}.docx"
        )

        document_generator.create_audit_implementation_plan(plan_data, output_path)

        with open(output_path, "rb") as f:
            doc_content = f.read()
        doc_base64 = base64.b64encode(doc_content).decode("utf-8")

        return {
            "success": True,
            "message": "审计实施方案生成成功",
            "data": {
                "filename": f"实施方案_{project_name}.docx",
                "content": doc_base64,
                "content_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "analysis_result": {
                    "document_count": len(result["analysis_result"]["documents"]),
                    "missing_documents": result["missing_documents"],
                    "checklist_completeness": result["analysis_result"].get("checklist_result", {}).get("completeness", 0),
                },
            },
        }

    except Exception as e:
        logger.error(f"生成审计实施方案失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/checklist/{audit_type}")
async def get_checklist(
    audit_type: str = "工程基本建设程序",
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """获取审计清单"""
    try:
        from app.services.smart_material_analyzer import AuditChecklistMatcher

        checklist_type_map = {
            "经济责任审计": ("economic", AuditChecklistMatcher.ECONOMIC_RESPONSIBILITY_CHECKLIST),
            "专项资金审计": ("special_fund", AuditChecklistMatcher.SPECIAL_FUND_CHECKLIST),
            "银行审计": ("bank", AuditChecklistMatcher.BANK_AUDIT_CHECKLIST),
        }

        if audit_type in checklist_type_map:
            checklist_key, checklist_data = checklist_type_map[audit_type]
        else:
            checklist_key = "standard"
            checklist_data = AuditChecklistMatcher.STANDARD_CHECKLIST

        return {
            "success": True,
            "data": {
                "audit_type": audit_type,
                "checklist_type": checklist_key,
                "checklist": checklist_data,
            },
        }

    except Exception as e:
        logger.error(f"获取审计清单失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/extract-evidence")
async def extract_evidence(
    file_paths: List[str],
    issue_keywords: List[str] = None,
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """从资料中提取审计证据"""
    try:
        from app.services.evidence_service import evidence_service
from app.core.logger import logger
# logger migrated to app.core.logger
        evidence_list = []

        for file_path in file_paths:
            analysis = await smart_material_analyzer.analyze_file(file_path)
            if "error" in analysis:
                continue

            content = analysis.get("content_preview", "")

            if issue_keywords:
                for keyword in issue_keywords:
                    if keyword.lower() in content.lower():
                        evidence_list.append({
                            "file_name": analysis["file_name"],
                            "file_path": file_path,
                            "evidence_content": content[:1000],
                            "matched_keyword": keyword,
                        })

        return {
            "success": True,
            "message": f"提取到 {len(evidence_list)} 条证据",
            "data": {
                "evidence_count": len(evidence_list),
                "evidence_list": evidence_list,
            },
        }

    except Exception as e:
        logger.error(f"提取审计证据失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
