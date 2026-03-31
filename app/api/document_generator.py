from fastapi import APIRouter, Depends, File, Form, UploadFile, HTTPException
from pathlib import Path
import os
import uuid
from typing import List, Dict, Any
from app.core.logger import logger
from app.services.audit_evidence_extractor import audit_evidence_extractor
from app.services.document_parser_optimized import create_parser
from app.services.audit_report_generator import audit_report_generator
from app.services.document_generator import create_document_generator
from app.services.audit_rules_manager import audit_rules_manager
from app.services.unified_audit_analyzer import unified_analyzer

from app.api.deps import get_current_active_user

router = APIRouter(

    dependencies=[Depends(get_current_active_user)]

)

# 上传目录
UPLOAD_DIR = Path("data/uploads")
OUTPUT_DIR = Path("data/outputs")
UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

@router.post("/generate-evidence")
async def generate_evidence(
    project_name: str = Form(...),
    audit_target: str = Form(...),
    audit_period: str = Form(...),
    files: List[UploadFile] = File(...),
):
    """生成审计取证单
    
    支持上传各类格式的审计文档资料（PDF、Word、Excel等），
    自动识别文档内容和相关数据并生成标准化审计取证单，
    将相关数据自动转换为指定格式作为审计取证单的附件。
    """
    
    if len(files) > 20:
        raise HTTPException(status_code=400, detail="最多支持上传20个文件")
    
    saved_files = []
    for file in files:
        file_path = UPLOAD_DIR / f"{uuid.uuid4()}_{file.filename}"
        content = await file.read()
        with open(file_path, "wb") as f:
            f.write(content)
        saved_files.append(str(file_path))
    
    try:
        # 提取证据数据
        evidence_data = audit_evidence_extractor.extract_evidence(
            file_paths=saved_files,
            project_name=project_name,
            audit_target=audit_target,
            audit_period=audit_period,
        )
        
        # 生成审计取证单
        evidence_document = audit_evidence_extractor.generate_evidence_document(
            evidence_data=evidence_data, 
            document_type="取证单"
        )
        
        # 生成工作底稿
        document_generator = create_document_generator()
        working_paper_path = OUTPUT_DIR / f"{uuid.uuid4()}_工作底稿.docx"
        working_paper_data = {
            "project_name": project_name,
            "audit_object": audit_target,
            "audit_item": "审计取证",
            "auditor": "系统自动生成",
            "audit_time": evidence_data["project_info"]["extraction_time"],
            "reviewer": "",
            "review_time": "",
            "audit_process": "通过文档分析自动提取证据",
            "findings": [f"发现{len(evidence_data['financial_data'])}条财务数据，{len(evidence_data['transactions'])}条交易记录"],
            "conclusion": evidence_data["evidence_summary"],
            "attachments": [f.filename for f in files]
        }
        document_generator.generate_audit_working_paper(working_paper_data, str(working_paper_path))
        
        # 分析文档，识别问题
        parser = create_parser(enable_ocr=True)
        parsed_data = parser.parse_files(saved_files)
        analysis_result = unified_analyzer.analyze(
            parsed_data=parsed_data,
            project_name=project_name,
            audit_target=audit_target,
            audit_period=audit_period
        )
        
        return {
            "success": True,
            "evidence": evidence_data,
            "document": evidence_document,
            "working_paper": str(working_paper_path),
            "analysis": {
                "total_issues": len(analysis_result["issues"]),
                "issues": analysis_result["issues"],
                "risk_assessment": analysis_result["risk_assessment"]
            }
        }
    except Exception as e:
        logger.error(f"生成取证单失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        for f in saved_files:
            try:
                os.remove(f)
            except OSError:
                pass

@router.post("/generate-report")
async def generate_report(
    project_name: str = Form(...),
    audit_target: str = Form(...),
    audit_period: str = Form(...),
    report_type: str = Form("征求意见稿"),
    files: List[UploadFile] = File(...),
):
    """生成审计报告
    
    根据内置审计报告模板和训练模型，自动生成审计报告征求意见稿或报告初稿。
    """
    
    if len(files) > 20:
        raise HTTPException(status_code=400, detail="最多支持上传20个文件")
    
    saved_files = []
    for file in files:
        file_path = UPLOAD_DIR / f"{uuid.uuid4()}_{file.filename}"
        content = await file.read()
        with open(file_path, "wb") as f:
            f.write(content)
        saved_files.append(str(file_path))
    
    try:
        # 分析文档，识别问题
        parser = create_parser(enable_ocr=True)
        parsed_data = parser.parse_files(saved_files)
        analysis_result = unified_analyzer.analyze(
            parsed_data=parsed_data,
            project_name=project_name,
            audit_target=audit_target,
            audit_period=audit_period
        )
        
        # 生成审计报告
        report_result = audit_report_generator.generate_report(
            file_paths=saved_files,
            project_name=project_name,
            audit_target=audit_target,
            audit_period=audit_period,
            report_type=report_type,
            issues=analysis_result["issues"]
        )
        
        # 保存报告到文件
        report_path = OUTPUT_DIR / f"{uuid.uuid4()}_审计报告.docx"
        document_generator = create_document_generator()
        report_data = {
            "title": f"{project_name}审计报告",
            "subtitle": f"（{report_type}）",
            "audit_time": report_result["report_info"]["generate_time"],
            "audit_object": audit_target,
            "audit_scope": audit_period,
            "issues": analysis_result["issues"],
            "conclusion": "经审计，发现部分问题需要整改",
            "suggestions": ["加强内部控制", "完善财务管理制度", "规范预算执行"]
        }
        document_generator.generate_audit_report(report_data, str(report_path))
        
        return {
            "success": True,
            "report": report_result,
            "report_file": str(report_path),
            "analysis": {
                "total_issues": len(analysis_result["issues"]),
                "issues": analysis_result["issues"]
            }
        }
    except Exception as e:
        logger.error(f"生成审计报告失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        for f in saved_files:
            try:
                os.remove(f)
            except OSError:
                pass

@router.post("/batch-generate")
async def batch_generate(
    project_name: str = Form(...),
    audit_target: str = Form(...),
    audit_period: str = Form(...),
    files: List[UploadFile] = File(...),
):
    """批量生成审计文档
    
    同时生成审计取证单、工作底稿和审计报告。
    """
    
    if len(files) > 20:
        raise HTTPException(status_code=400, detail="最多支持上传20个文件")
    
    saved_files = []
    for file in files:
        file_path = UPLOAD_DIR / f"{uuid.uuid4()}_{file.filename}"
        content = await file.read()
        with open(file_path, "wb") as f:
            f.write(content)
        saved_files.append(str(file_path))
    
    try:
        # 提取证据数据
        evidence_data = audit_evidence_extractor.extract_evidence(
            file_paths=saved_files,
            project_name=project_name,
            audit_target=audit_target,
            audit_period=audit_period,
        )
        
        # 分析文档，识别问题
        parser = create_parser(enable_ocr=True)
        parsed_data = parser.parse_files(saved_files)
        analysis_result = unified_analyzer.analyze(
            parsed_data=parsed_data,
            project_name=project_name,
            audit_target=audit_target,
            audit_period=audit_period
        )
        
        # 生成审计取证单
        evidence_document = audit_evidence_extractor.generate_evidence_document(
            evidence_data=evidence_data, 
            document_type="取证单"
        )
        
        # 生成工作底稿
        document_generator = create_document_generator()
        working_paper_path = OUTPUT_DIR / f"{uuid.uuid4()}_工作底稿.docx"
        working_paper_data = {
            "project_name": project_name,
            "audit_object": audit_target,
            "audit_item": "审计取证",
            "auditor": "系统自动生成",
            "audit_time": evidence_data["project_info"]["extraction_time"],
            "reviewer": "",
            "review_time": "",
            "audit_process": "通过文档分析自动提取证据",
            "findings": [f"发现{len(evidence_data['financial_data'])}条财务数据，{len(evidence_data['transactions'])}条交易记录"],
            "conclusion": evidence_data["evidence_summary"],
            "attachments": [f.filename for f in files]
        }
        document_generator.generate_audit_working_paper(working_paper_data, str(working_paper_path))
        
        # 生成审计报告
        report_result = audit_report_generator.generate_report(
            file_paths=saved_files,
            project_name=project_name,
            audit_target=audit_target,
            audit_period=audit_period,
            report_type="征求意见稿",
            issues=analysis_result["issues"]
        )
        
        # 保存报告到文件
        report_path = OUTPUT_DIR / f"{uuid.uuid4()}_审计报告.docx"
        report_data = {
            "title": f"{project_name}审计报告",
            "subtitle": "（征求意见稿）",
            "audit_time": report_result["report_info"]["generate_time"],
            "audit_object": audit_target,
            "audit_scope": audit_period,
            "issues": analysis_result["issues"],
            "conclusion": "经审计，发现部分问题需要整改",
            "suggestions": ["加强内部控制", "完善财务管理制度", "规范预算执行"]
        }
        document_generator.generate_audit_report(report_data, str(report_path))
        
        return {
            "success": True,
            "evidence": evidence_data,
            "evidence_document": evidence_document,
            "working_paper": str(working_paper_path),
            "report": report_result,
            "report_file": str(report_path),
            "analysis": {
                "total_issues": len(analysis_result["issues"]),
                "issues": analysis_result["issues"]
            }
        }
    except Exception as e:
        logger.error(f"批量生成失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        for f in saved_files:
            try:
                os.remove(f)
            except OSError:
                pass

@router.get("/capabilities")
async def get_document_capabilities():
    """获取文档处理能力"""
    return {
        "success": True,
        "data": {
            "capabilities": [
                {"id": "evidence_generation", "name": "审计取证单生成", "description": "从文档中提取证据并生成审计取证单"},
                {"id": "report_generation", "name": "审计报告生成", "description": "生成审计报告征求意见稿和初稿"},
                {"id": "working_paper_generation", "name": "工作底稿生成", "description": "生成审计工作底稿"},
                {"id": "batch_processing", "name": "批量处理", "description": "同时生成多种审计文档"},
                {"id": "document_analysis", "name": "文档分析", "description": "分析文档并识别审计问题"},
            ],
            "supported_formats": {
                "document": ["pdf", "docx", "doc", "xlsx", "xls", "txt", "md", "csv"],
                "image": ["jpg", "jpeg", "png", "bmp", "tiff", "gif", "webp"]
            },
        }
    }
