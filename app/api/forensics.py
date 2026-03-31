from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session
from typing import List, Optional

from app.database.config import get_db
from app.schemas.evidence import (
    ForensicsCreate, ForensicsUpdate, ForensicsResponse, 
    ForensicsDetailResponse, ForensicsQuery
)
from app.api.deps import get_current_active_user
from app.services.audit_forensics_manager import audit_forensics_manager

router = APIRouter(
    prefix="/api/forensics",
    tags=["forensics"]
)


@router.post("/", response_model=ForensicsResponse)
async def create_forensics(
    forensics: ForensicsCreate
):
    """创建审计取证单"""
    try:
        result = audit_forensics_manager.create_forensics(
            project_name=forensics.project_name,
            audit_target=forensics.audit_target,
            audit_period=forensics.audit_period,
            matters=forensics.matters
        )
        return ForensicsResponse(
            id=result.forensics_id,
            forensics_number=result.forensics_number,
            project_name=result.project_name,
            audit_target=result.audit_target,
            audit_period=result.audit_period,
            matters=result.matters,
            evidence_count=len(result.evidence_items),
            legal_provision_count=len(result.legal_provisions),
            status=result.status.value,
            created_at=result.created_at,
            updated_at=result.updated_at
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"创建审计取证单失败: {str(e)}")


@router.post("/from-documents", response_model=ForensicsResponse)
async def generate_forensics_from_documents(
    files: List[UploadFile] = File(...),
    project_name: str = Form(...),
    audit_target: str = Form(...),
    audit_period: str = Form(...)
):
    """从上传文档生成审计取证单"""
    try:
        # 保存上传的文件
        file_paths = []
        for file in files:
            file_path = f"temp/{file.filename}"
            with open(file_path, "wb") as f:
                f.write(await file.read())
            file_paths.append(file_path)

        # 生成取证单
        result = audit_forensics_manager.generate_forensics_from_documents(
            file_paths=file_paths,
            project_name=project_name,
            audit_target=audit_target,
            audit_period=audit_period
        )

        return ForensicsResponse(
            id=result.forensics_id,
            forensics_number=result.forensics_number,
            project_name=result.project_name,
            audit_target=result.audit_target,
            audit_period=result.audit_period,
            matters=result.matters,
            evidence_count=len(result.evidence_items),
            legal_provision_count=len(result.legal_provisions),
            status=result.status.value,
            created_at=result.created_at,
            updated_at=result.updated_at
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"从文档生成审计取证单失败: {str(e)}")


@router.get("/{forensics_id}", response_model=ForensicsDetailResponse)
async def get_forensics(
    forensics_id: str
):
    """获取审计取证单详情"""
    try:
        result = audit_forensics_manager.get_forensics(forensics_id)
        if not result:
            raise HTTPException(status_code=404, detail="审计取证单不存在")

        # 转换为响应模型
        evidence_items = [
            {
                "item_id": item.item_id,
                "description": item.description,
                "evidence_type": item.evidence_type,
                "source_file": item.source_file,
                "content": item.content,
                "page_number": item.page_number,
                "extracted_at": item.extracted_at
            }
            for item in result.evidence_items
        ]

        legal_provisions = [
            {
                "regulation_name": provision.regulation_name,
                "article_number": provision.article_number,
                "specific_content": provision.specific_content,
                "application_reason": provision.application_reason
            }
            for provision in result.legal_provisions
        ]

        return ForensicsDetailResponse(
            id=result.forensics_id,
            project_name=result.project_name,
            audit_target=result.audit_target,
            audit_period=result.audit_period,
            forensics_number=result.forensics_number,
            forensics_date=result.forensics_date,
            matters=result.matters,
            evidence_items=evidence_items,
            legal_provisions=legal_provisions,
            auditor_signature=result.auditor_signature,
            audit_date=result.audit_date,
            auditee_signature=result.auditee_signature,
            auditee_date=result.auditee_date,
            status=result.status.value,
            created_at=result.created_at,
            updated_at=result.updated_at
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取审计取证单失败: {str(e)}")


@router.get("/", response_model=List[ForensicsResponse])
async def list_forensics(
    project_name: Optional[str] = None,
    audit_target: Optional[str] = None,
    status: Optional[str] = None,
    page: int = 1,
    page_size: int = 10
):
    """列出审计取证单"""
    try:
        results = audit_forensics_manager.list_forensics(
            project_name=project_name,
            audit_target=audit_target,
            status=status,
            page=page,
            page_size=page_size
        )

        return [
            ForensicsResponse(
                id=result.forensics_id,
                forensics_number=result.forensics_number,
                project_name=result.project_name,
                audit_target=result.audit_target,
                audit_period=result.audit_period,
                matters=result.matters,
                evidence_count=len(result.evidence_items),
                legal_provision_count=len(result.legal_provisions),
                status=result.status.value,
                created_at=result.created_at,
                updated_at=result.updated_at
            )
            for result in results
        ]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"列出审计取证单失败: {str(e)}")


@router.put("/{forensics_id}", response_model=ForensicsResponse)
async def update_forensics(
    forensics_id: str,
    forensics: ForensicsUpdate
):
    """更新审计取证单"""
    try:
        update_data = forensics.dict(exclude_unset=True)
        result = audit_forensics_manager.update_forensics(
            forensics_id=forensics_id,
            **update_data
        )
        if not result:
            raise HTTPException(status_code=404, detail="审计取证单不存在")

        return ForensicsResponse(
            id=result.forensics_id,
            forensics_number=result.forensics_number,
            project_name=result.project_name,
            audit_target=result.audit_target,
            audit_period=result.audit_period,
            matters=result.matters,
            evidence_count=len(result.evidence_items),
            legal_provision_count=len(result.legal_provisions),
            status=result.status.value,
            created_at=result.created_at,
            updated_at=result.updated_at
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"更新审计取证单失败: {str(e)}")


@router.delete("/{forensics_id}")
async def delete_forensics(
    forensics_id: str
):
    """删除审计取证单"""
    try:
        success = audit_forensics_manager.delete_forensics(forensics_id)
        if not success:
            raise HTTPException(status_code=404, detail="审计取证单不存在")
        return {"message": "审计取证单删除成功"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"删除审计取证单失败: {str(e)}")


@router.post("/{forensics_id}/legal-provisions")
async def generate_legal_provisions(
    forensics_id: str
):
    """生成法规定性"""
    try:
        provisions = audit_forensics_manager.generate_legal_provisions(forensics_id)
        return {
            "message": "法规定性生成成功",
            "provisions": [
                {
                    "regulation_name": p.regulation_name,
                    "article_number": p.article_number,
                    "specific_content": p.specific_content,
                    "application_reason": p.application_reason
                }
                for p in provisions
            ]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成法规定性失败: {str(e)}")


@router.post("/{forensics_id}/ai-assistance")
async def get_ai_assistance(
    forensics_id: str,
    query: str
):
    """获取AI辅助对话"""
    try:
        response = audit_forensics_manager.get_ai_assistance(forensics_id, query)
        return {"response": response}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取AI辅助对话失败: {str(e)}")


@router.get("/statistics/summary")
async def get_forensics_statistics():
    """获取取证单统计信息"""
    try:
        statistics = audit_forensics_manager.get_forensics_statistics()
        return statistics
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取取证单统计信息失败: {str(e)}")
