import os
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.services.enhanced_document_processor import enhanced_document_processor

from app.api.deps import get_current_active_user

router = APIRouter(

    dependencies=[Depends(get_current_active_user)]

)

UPLOAD_DIR = Path(__file__).resolve().parent.parent.parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)


class DocumentAnalysisRequest(BaseModel):
    content: str
    doc_type: Optional[str] = "text"


@router.post("/document/process_image")
async def process_image(file: UploadFile = File(...)):
    """处理图像文件 - OCR识别"""
    try:
        file_path = UPLOAD_DIR / file.filename
        with open(file_path, "wb") as f:
            content = await file.read()
            f.write(content)

        result = enhanced_document_processor.process_image(str(file_path))

        os.remove(file_path)

        return {"success": True, "data": result}
    except Exception as e:
        return {"success": False, "error": str(e)}


@router.post("/document/process_pdf")
async def process_pdf(file: UploadFile = File(...)):
    """处理PDF文件"""
    try:
        file_path = UPLOAD_DIR / file.filename
        with open(file_path, "wb") as f:
            content = await file.read()
            f.write(content)

        result = enhanced_document_processor.process_pdf(str(file_path))

        os.remove(file_path)

        return {"success": True, "data": result}
    except Exception as e:
        return {"success": False, "error": str(e)}


@router.post("/document/process_excel")
async def process_excel(file: UploadFile = File(...)):
    """处理Excel文件"""
    try:
        file_path = UPLOAD_DIR / file.filename
        with open(file_path, "wb") as f:
            content = await file.read()
            f.write(content)

        result = enhanced_document_processor.extract_tables_from_excel(str(file_path))

        os.remove(file_path)

        return {"success": True, "data": result}
    except Exception as e:
        return {"success": False, "error": str(e)}


@router.post("/document/process_word")
async def process_word(file: UploadFile = File(...)):
    """处理Word文档"""
    try:
        file_path = UPLOAD_DIR / file.filename
        with open(file_path, "wb") as f:
            content = await file.read()
            f.write(content)

        result = enhanced_document_processor.process_word(str(file_path))

        os.remove(file_path)

        return {"success": True, "data": result}
    except Exception as e:
        return {"success": False, "error": str(e)}


@router.post("/document/analyze_structure")
async def analyze_structure(request: DocumentAnalysisRequest):
    """分析文档结构"""
    try:
        result = enhanced_document_processor.analyze_document_structure(
            request.content, request.doc_type
        )
        return {"success": True, "data": result}
    except Exception as e:
        return {"success": False, "error": str(e)}


@router.post("/document/extract_financial")
async def extract_financial_data(request: DocumentAnalysisRequest):
    """提取财务数据"""
    try:
        result = enhanced_document_processor.extract_financial_data(request.content)
        return {"success": True, "data": result}
    except Exception as e:
        return {"success": False, "error": str(e)}


@router.post("/document/detect_sensitive")
async def detect_sensitive_info(request: DocumentAnalysisRequest):
    """检测敏感信息"""
    try:
        result = enhanced_document_processor.detect_sensitive_info(request.content)
        return {"success": True, "data": result}
    except Exception as e:
        return {"success": False, "error": str(e)}


@router.get("/document/capabilities")
async def get_document_capabilities():
    """获取文档处理能力"""
    return {
        "success": True,
        "data": {
            "capabilities": [
                {"id": "image_ocr", "name": "图像OCR识别", "description": "识别图片中的文字"},
                {"id": "table_detection", "name": "表格检测", "description": "检测图像中的表格"},
                {"id": "stamp_detection", "name": "印章检测", "description": "检测图像中的印章"},
                {"id": "pdf_processing", "name": "PDF处理", "description": "提取PDF文本内容"},
                {"id": "excel_processing", "name": "Excel处理", "description": "提取Excel表格数据"},
                {"id": "word_processing", "name": "Word处理", "description": "提取Word文档内容"},
                {"id": "structure_analysis", "name": "结构分析", "description": "分析文档结构"},
                {
                    "id": "financial_extraction",
                    "name": "财务数据提取",
                    "description": "提取金额、日期等财务信息",
                },
                {
                    "id": "sensitive_detection",
                    "name": "敏感信息检测",
                    "description": "检测身份证、手机号等敏感信息",
                },
            ],
            "supported_formats": {
                "image": ["jpg", "jpeg", "png", "bmp", "tiff", "gif", "webp"],
                "document": ["pdf", "docx", "doc", "xlsx", "xls", "txt"],
            },
        },
    }
