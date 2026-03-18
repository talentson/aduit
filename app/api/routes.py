from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException
from fastapi.responses import JSONResponse, HTMLResponse
from typing import List, Optional
from pathlib import Path
from functools import lru_cache

from app.services.document_parser import DocumentParser
from app.services.audit_analyzer import AuditAnalyzer
from app.services.report_generator import ReportGenerator
from app.schemas.audit import AuditReportResponse
from app.core.logger import logger
from app.core.config import config

router = APIRouter()

UPLOAD_DIR = config.get_upload_path()
OUTPUT_DIR = config.get_output_path()

UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

@lru_cache()
def get_document_parser() -> DocumentParser:
    return DocumentParser()

@lru_cache()
def get_audit_analyzer() -> AuditAnalyzer:
    return AuditAnalyzer()

def get_report_generator() -> ReportGenerator:
    return ReportGenerator()

@router.post("/upload")
async def upload_files(files: List[UploadFile] = File(...)):
    """上传审计资料"""
    saved_files = []
    try:
        for file in files:
            file_path = UPLOAD_DIR / file.filename
            content = await file.read()
            with open(file_path, "wb") as f:
                f.write(content)
            saved_files.append({"filename": file.filename, "path": str(file_path)})
        logger.info(f"成功上传 {len(saved_files)} 个文件")
        return {"message": "上传成功", "files": saved_files}
    except Exception as e:
        logger.error(f"文件上传失败: {e}")
        raise HTTPException(status_code=500, detail="文件上传失败")

@router.post("/analyze")
async def analyze_audit(
    project_name: str = Form(...),
    audit_target: str = Form(...),
    audit_period: str = Form(...),
    files: List[UploadFile] = File(...),
    parser: DocumentParser = Depends(get_document_parser),
    analyzer: AuditAnalyzer = Depends(get_audit_analyzer)
):
    """分析审计资料，查找问题"""
    try:
        saved_files = []
        for file in files:
            file_path = UPLOAD_DIR / file.filename
            content = await file.read()
            with open(file_path, "wb") as f:
                f.write(content)
            saved_files.append(str(file_path))
        
        logger.info(f"开始分析审计资料: 项目={project_name}, 单位={audit_target}")
        
        parsed_data = parser.parse_files(saved_files)
        issues = analyzer.analyze(parsed_data, project_name, audit_target, audit_period)
        
        logger.info(f"分析完成，发现 {len(issues)} 个问题")
        
        return {
            "project_name": project_name,
            "audit_target": audit_target,
            "audit_period": audit_period,
            "issues": issues,
            "total_issues": len(issues)
        }
    except Exception as e:
        logger.error(f"审计分析失败: {e}")
        raise HTTPException(status_code=500, detail="审计分析失败")

@router.post("/generate/{doc_type}")
async def generate_document(
    doc_type: str,
    data: AuditReportResponse,
    generator: ReportGenerator = Depends(get_report_generator)
):
    """生成审计文书"""
    try:
        output_path = generator.generate(doc_type, data.dict())
        logger.info(f"生成文书成功: {doc_type}")
        return {"message": "生成成功", "output_path": output_path}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"生成文书失败: {e}")
        raise HTTPException(status_code=500, detail="生成失败")

@router.get("/download/{filename}")
async def download_file(filename: str):
    """下载生成的文书"""
    file_path = OUTPUT_DIR / filename
    if file_path.exists():
        return JSONResponse({"path": str(file_path)})
    raise HTTPException(status_code=404, detail="文件不存在")
