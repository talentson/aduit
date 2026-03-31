"""
审计文档生成API
支持模板选择、内容生成、多格式导出
"""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.core.logger import logger

from app.api.deps import get_current_active_user

router = APIRouter(prefix="/api/v1/documents", tags=["文档生成"],

    dependencies=[Depends(get_current_active_user)]

)


class TemplateRenderRequest(BaseModel):
    template_id: str
    variables: Dict[str, Any]


class ExportRequest(BaseModel):
    content: str
    title: str
    format: str = "docx"


class GenerateRequest(BaseModel):
    template_id: str
    variables: Dict[str, Any]
    export_format: str = "docx"


@router.get("/templates")
async def get_templates(doc_type: Optional[str] = None):
    """获取文档模板列表"""
    try:
        from app.services.template_engine import template_engine

        if doc_type:
            templates = template_engine.get_templates_by_type(doc_type)
        else:
            templates = [t for t in template_engine.templates.values() if t.is_active]

        return {
            "success": True,
            "templates": [t.to_dict() for t in templates],
            "total": len(templates),
        }
    except Exception as e:
        logger.error(f"获取模板失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/template-types")
async def get_template_types():
    """获取模板类型"""
    try:
        from app.services.template_engine import template_engine

        types = template_engine.get_all_types()
        return {
            "success": True,
            "types": types,
        }
    except Exception as e:
        logger.error(f"获取类型失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/render")
async def render_template(request: TemplateRenderRequest):
    """渲染模板"""
    try:
        from app.services.template_engine import template_engine

        result = template_engine.render(
            template_id=request.template_id,
            variables=request.variables,
        )

        if not result["success"]:
            raise HTTPException(status_code=400, detail=result.get("error", "渲染失败"))

        return {
            "success": True,
            "content": result["content"],
            "template_name": result.get("template_name", ""),
            "doc_type": result.get("doc_type", ""),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"模板渲染失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/generate")
async def generate_document(request: GenerateRequest):
    """生成文档（渲染+导出）"""
    try:
        from app.services.template_engine import template_engine
        from app.services.document_exporter import document_exporter

        render_result = template_engine.render(
            template_id=request.template_id,
            variables=request.variables,
        )

        if not render_result["success"]:
            raise HTTPException(
                status_code=400, detail=render_result.get("error", "渲染失败")
            )

        export_result = document_exporter.export(
            content=render_result["content"],
            title=request.variables.get("project_name", "审计文书"),
            format=request.export_format,
        )

        if not export_result["success"]:
            raise HTTPException(
                status_code=500, detail=export_result.get("error", "导出失败")
            )

        return {
            "success": True,
            "format": export_result["format"],
            "path": export_result["path"],
            "size": export_result.get("size", 0),
            "note": export_result.get("note"),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"文档生成失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/export")
async def export_document(request: ExportRequest):
    """导出文档"""
    try:
        from app.services.document_exporter import document_exporter

        result = document_exporter.export(
            content=request.content,
            title=request.title,
            format=request.format,
        )

        if not result["success"]:
            raise HTTPException(status_code=500, detail=result.get("error", "导出失败"))

        return {
            "success": True,
            "format": result["format"],
            "path": result["path"],
            "size": result.get("size", 0),
            "note": result.get("note"),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"文档导出失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/generate-issue-description")
async def generate_issue_description(
    rule_name: str,
    evidence: str,
    amount: Optional[float] = None,
    severity: str = "一般",
):
    """生成问题描述"""
    try:
        from app.services.intelligent_content_generator import (
            intelligent_content_generator,
        )

        result = intelligent_content_generator.generate_issue_description(
            rule_name=rule_name,
            evidence=evidence,
            amount=amount,
            severity=severity,
        )

        return {
            "success": True,
            "description": result["description"],
            "severity": result["severity"],
        }
    except Exception as e:
        logger.error(f"生成描述失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/generate-report-section")
async def generate_report_section(
    issues: List[Dict[str, Any]],
    section_type: str = "issues",
):
    """生成报告章节"""
    try:
        from app.services.intelligent_content_generator import (
            intelligent_content_generator,
        )

        content = intelligent_content_generator.generate_audit_report_section(
            issues=issues,
            section_type=section_type,
        )

        return {
            "success": True,
            "content": content,
            "section_type": section_type,
        }
    except Exception as e:
        logger.error(f"生成章节失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/formats")
async def get_export_formats():
    """获取导出格式"""
    return {
        "success": True,
        "formats": [
            {"format": "docx", "name": "Word文档", "extension": ".docx"},
            {"format": "pdf", "name": "PDF文档", "extension": ".pdf"},
            {"format": "html", "name": "网页", "extension": ".html"},
            {"format": "txt", "name": "纯文本", "extension": ".txt"},
        ],
    }
