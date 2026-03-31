from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Dict, List, Any

from app.services.audit_working_paper_generator import audit_working_paper_generator

from app.api.deps import get_current_active_user

router = APIRouter(
    prefix="/api/working-paper",
    tags=["working-paper"]
)


@router.post("/from-forensics", response_model=Dict[str, str])
async def generate_working_paper_from_forensics(
    forensics_id: str,
    template: str = Query("standard", description="工作底稿模板类型")
):
    """从审计取证单生成工作底稿"""
    try:
        output_path = audit_working_paper_generator.generate_from_forensics(
            forensics_id=forensics_id,
            template=template
        )
        return {"message": "工作底稿生成成功", "file_path": output_path}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成工作底稿失败: {str(e)}")


@router.post("/custom", response_model=Dict[str, str])
async def generate_custom_working_paper(
    data: Dict[str, Any],
    output_path: str = Query("working_paper_custom.docx", description="输出文件路径")
):
    """生成自定义工作底稿"""
    try:
        result_path = audit_working_paper_generator.generate_custom_working_paper(
            data=data,
            output_path=output_path
        )
        return {"message": "自定义工作底稿生成成功", "file_path": result_path}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成自定义工作底稿失败: {str(e)}")


@router.get("/templates", response_model=List[Dict[str, str]])
async def get_working_paper_templates():
    """获取工作底稿模板列表"""
    try:
        templates = audit_working_paper_generator.get_working_paper_templates()
        return templates
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取模板列表失败: {str(e)}")
