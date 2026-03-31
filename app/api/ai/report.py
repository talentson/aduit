"""
审计报告生成API模块
基于AuditWen论文的文档生成任务实现
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from datetime import datetime

from app.ai.report_generator import AuditReportGenerator, WorkpaperOrganizer

from app.api.deps import get_current_active_user

router = APIRouter(

    dependencies=[Depends(get_current_active_user)]

)

report_generator = AuditReportGenerator(use_llm=False)
workpaper_organizer = WorkpaperOrganizer()


class WorkpaperData(BaseModel):
    project_name: str = Field(..., description="项目名称")
    audit_target: str = Field(..., description="审计对象")
    audit_period: str = Field(..., description="审计期间")
    findings: List[Dict[str, Any]] = Field(default_factory=list, description="审计发现")
    ledger_entries: List[Dict[str, Any]] = Field(default_factory=list, description="台账条目")
    extra_data: Optional[Dict[str, Any]] = Field(default=None, description="额外数据")


class ReportGenerateRequest(BaseModel):
    workpaper_data: WorkpaperData
    report_type: str = Field(
        default="economic_responsibility",
        description="报告类型: economic_responsibility/financial/project/special"
    )
    output_format: str = Field(default="json", description="输出格式: json/markdown")


class ReportMergeRequest(BaseModel):
    workpapers: List[WorkpaperData]
    merge_type: str = Field(
        default="by_issue",
        description="合并类型: by_issue/by_org/by_time"
    )
    report_type: str = Field(default="economic_responsibility")


class ReportGenerateResponse(BaseModel):
    success: bool = True
    data: Optional[Dict[str, Any]] = None
    error: Optional[Dict[str, str]] = None
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())


@router.post("/generate", response_model=ReportGenerateResponse)
async def generate_report(request: ReportGenerateRequest) -> ReportGenerateResponse:
    """报告生成

    基于审计工作底稿生成完整审计报告
    支持的报告类型:
    - economic_responsibility: 领导干部经济责任审计报告
    - financial: 财务收支审计报告
    - project: 建设项目审计报告
    - special: 专项审计调查报告
    """
    try:
        workpaper_dict = request.workpaper_data.model_dump()

        report = report_generator.generate(
            workpaper_data=workpaper_dict,
            report_type=request.report_type
        )

        result = {
            "report": report.to_dict(),
            "report_type": request.report_type,
            "sections_count": len(report.sections),
            "findings_count": report.findings_count
        }

        if request.output_format == "markdown":
            result["markdown"] = report.to_markdown()

        return ReportGenerateResponse(
            success=True,
            data=result
        )

    except Exception as e:
        return ReportGenerateResponse(
            success=False,
            data=None,
            error={"code": "REPORT_001", "message": f"报告生成失败: {str(e)}"}
        )


@router.post("/merge", response_model=ReportGenerateResponse)
async def merge_workpapers(request: ReportMergeRequest) -> ReportGenerateResponse:
    """合并工作底稿并生成报告"""
    try:
        workpaper_dicts = [wp.model_dump() for wp in request.workpapers]

        merged_data = report_generator.merge_workpapers(
            workpapers=workpaper_dicts,
            merge_type=request.merge_type
        )

        report = report_generator.generate(
            workpaper_data=merged_data,
            report_type=request.report_type
        )

        return ReportGenerateResponse(
            success=True,
            data={
                "merged_data": {
                    "project_name": merged_data.get("project_name"),
                    "audit_target": merged_data.get("audit_target"),
                    "findings_count": len(merged_data.get("findings", []))
                },
                "report": report.to_dict(),
                "report_type": request.report_type,
                "merge_type": request.merge_type,
                "workpapers_merged": len(request.workpapers)
            }
        )

    except Exception as e:
        return ReportGenerateResponse(
            success=False,
            data=None,
            error={"code": "REPORT_002", "message": f"工作底稿合并失败: {str(e)}"}
        )


@router.get("/report-types")
async def get_report_types() -> Dict[str, Any]:
    """获取支持的报告类型"""
    return {
        "success": True,
        "data": {
            "report_types": [
                {"type": "economic_responsibility", "name": "领导干部经济责任审计报告"},
                {"type": "financial", "name": "财务收支审计报告"},
                {"type": "project", "name": "建设项目审计报告"},
                {"type": "special", "name": "专项审计调查报告"}
            ]
        },
        "timestamp": datetime.now().isoformat()
    }