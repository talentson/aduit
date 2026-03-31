# 审计取证API端点

from fastapi import APIRouter, Depends, HTTPException, File, UploadFile
from typing import Dict, Any, List, Optional
from app.services.audit_forensics_manager import audit_forensics_manager
from app.utils.security import input_validator
from app.auth.jwt import get_current_user
from app.database import User

router = APIRouter()


@router.post("/")
async def create_forensics(
    project_name: str,
    audit_target: str,
    audit_period: str,
    matters: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """创建审计取证单
    
    创建新的审计取证单。
    """
    try:
        forensics = audit_forensics_manager.create_forensics(
            project_name=project_name,
            audit_target=audit_target,
            audit_period=audit_period,
            matters=matters
        )
        return {
            "success": True,
            "data": forensics
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/from-documents")
async def generate_forensics_from_documents(project_name: str, audit_target: str, audit_period: str, files: List[UploadFile] = File(...)) -> Dict[str, Any]:
    """从文档生成审计取证单
    
    上传审计文档，自动生成审计取证单。
    """
    try:
        # 验证文件类型和大小
        allowed_extensions = [".pdf", ".docx", ".doc", ".txt"]
        max_file_size = 20 * 1024 * 1024  # 20MB
        
        for file in files:
            # 验证文件扩展名
            if not input_validator.validate_file_extension(file.filename, allowed_extensions):
                raise HTTPException(status_code=400, detail=f"不支持的文件类型: {file.filename}")
            
            # 验证文件大小
            content = await file.read()
            if len(content) > max_file_size:
                raise HTTPException(status_code=400, detail=f"文件大小超过限制: {file.filename}")
            
            # 重置文件指针
            await file.seek(0)
        
        # 保存上传的文件
        file_paths = []
        for file in files:
            # 保存文件到临时目录
            import tempfile
            import os
            with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(file.filename)[1]) as temp_file:
                content = await file.read()
                temp_file.write(content)
                file_paths.append(temp_file.name)
        
        # 生成审计取证单
        forensics = audit_forensics_manager.generate_forensics_from_documents(
            file_paths=file_paths,
            project_name=project_name,
            audit_target=audit_target,
            audit_period=audit_period
        )
        
        # 清理临时文件
        for path in file_paths:
            try:
                os.remove(path)
            except OSError:
                pass
        
        return {
            "success": True,
            "data": forensics
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail="生成审计取证单失败")


@router.get("/{forensics_id}")
async def get_forensics(
    forensics_id: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """获取审计取证单
    
    根据ID获取审计取证单详情。
    """
    try:
        forensics = audit_forensics_manager.get_forensics(forensics_id)
        if not forensics:
            raise HTTPException(status_code=404, detail="Forensics not found")
        return {
            "success": True,
            "data": forensics
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/")
async def list_forensics(project_name: Optional[str] = None, audit_target: Optional[str] = None, status: Optional[str] = None, page: int = 1, page_size: int = 10) -> Dict[str, Any]:
    """列出审计取证单
    
    分页列出审计取证单，支持过滤。
    """
    try:
        forensics_list = audit_forensics_manager.list_forensics(
            project_name=project_name,
            audit_target=audit_target,
            status=status,
            page=page,
            page_size=page_size
        )
        return {
            "success": True,
            "data": forensics_list
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{forensics_id}")
async def update_forensics(
    forensics_id: str,
    data: Dict[str, Any],
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """更新审计取证单
    
    更新审计取证单信息。
    """
    try:
        forensics = audit_forensics_manager.update_forensics(forensics_id, **data)
        if not forensics:
            raise HTTPException(status_code=404, detail="Forensics not found")
        return {
            "success": True,
            "data": forensics
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{forensics_id}")
async def delete_forensics(forensics_id: str) -> Dict[str, Any]:
    """删除审计取证单
    
    删除审计取证单。
    """
    try:
        success = audit_forensics_manager.delete_forensics(forensics_id)
        if not success:
            raise HTTPException(status_code=404, detail="Forensics not found")
        return {
            "success": True,
            "message": "Forensics deleted successfully"
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{forensics_id}/legal-provisions")
async def generate_legal_provisions(
    forensics_id: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """生成法规定性
    
    为审计取证单生成法规定性。
    """
    try:
        provisions = audit_forensics_manager.generate_legal_provisions(forensics_id)
        return {
            "success": True,
            "data": provisions
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{forensics_id}/ai-assistance")
async def get_ai_assistance(forensics_id: str, query: str) -> Dict[str, Any]:
    """获取AI辅助
    
    获取审计取证单的AI辅助。
    """
    try:
        result = audit_forensics_manager.get_ai_assistance(forensics_id, query)
        return {
            "success": True,
            "data": {
                "response": result
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/statistics/summary")
async def get_forensics_statistics(current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """获取取证单统计信息
    
    获取审计取证单的统计信息。
    """
    try:
        stats = audit_forensics_manager.get_forensics_statistics()
        return {
            "success": True,
            "data": stats
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
