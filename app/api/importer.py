from functools import lru_cache
from typing import List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from pydantic import BaseModel

from app.core.logger import logger
from app.services.audit_roles import (
    AIAuditAssistant,
    AuditMainAuditor,
    AuditMember,
    AuditTeamLeader,
)
from app.api.deps import get_current_active_user
from app.services.knowledge_importer import KnowledgeImporter

router = APIRouter(

    dependencies=[Depends(get_current_active_user)]

)


@lru_cache()
def get_importer() -> KnowledgeImporter:
    return KnowledgeImporter()


@lru_cache()
def get_ai_assistant() -> AIAuditAssistant:
    return AIAuditAssistant()


class ImportRequest(BaseModel):
    file_paths: List[str]


class WebFetchRequest(BaseModel):
    url: str


class AddMemberRequest(BaseModel):
    name: str
    role_type: str = "auditor"


class ChatRequest(BaseModel):
    message: str
    user_role: str = "guest"


@router.post("/importer/scan")
async def scan_folder(
    folder_path: str = Body(...),
    extensions: List[str] = Body(None),
    importer: KnowledgeImporter = Depends(get_importer),
):
    """
    扫描本地文件夹中的文档
    
    Args:
        folder_path: 要扫描的文件夹路径
        extensions: 要扫描的文件扩展名列表，如 [".pdf", ".docx", ".txt"]
    
    Returns:
        扫描结果，包含找到的文件列表
    """
async def scan_folder(
    folder_path: str = Body(...),
    extensions: List[str] = Body(None),
    importer: KnowledgeImporter = Depends(get_importer),
):
    """扫描本地文件夹"""
    try:
        results = importer.scan_local_files(folder_path, extensions)
        return {"total": len(results), "files": results}
    except Exception as e:
        logger.error(f"扫描文件夹失败: {e}")
        raise HTTPException(status_code=500, detail="扫描失败")


@router.post("/importer/import")
async def import_files(request: ImportRequest, importer: KnowledgeImporter = Depends(get_importer)):
    """批量导入文件到知识库"""
    try:
        result = importer.batch_import(request.file_paths)
        return result
    except Exception as e:
        logger.error(f"导入文件失败: {e}")
        raise HTTPException(status_code=500, detail="导入失败")


@router.post("/importer/fetch-web")
async def fetch_webpage(
    request: WebFetchRequest, importer: KnowledgeImporter = Depends(get_importer)
):
    """抓取网页内容"""
    try:
        result = importer.fetch_webpage(request.url)
        return result
    except Exception as e:
        logger.error(f"抓取网页失败: {e}")
        raise HTTPException(status_code=500, detail="抓取失败")


@router.get("/importer/list")
async def list_imported(
    keyword: str = Query(""), importer: KnowledgeImporter = Depends(get_importer)
):
    """列出已导入的知识条目"""
    try:
        results = importer.search_imported(keyword)
        return {"total": len(results), "items": results}
    except Exception as e:
        logger.error(f"列出导入内容失败: {e}")
        raise HTTPException(status_code=500, detail="查询失败")


@router.post("/importer/clear")
async def clear_imported(importer: KnowledgeImporter = Depends(get_importer)):
    """清空已导入列表"""
    try:
        importer.clear_imported()
        return {"message": "已清空"}
    except Exception as e:
        logger.error(f"清空失败: {e}")
        raise HTTPException(status_code=500, detail="清空失败")


@router.get("/roles/team")
async def get_team(ai_assistant: AIAuditAssistant = Depends(get_ai_assistant)):
    """获取审计团队结构"""
    return ai_assistant.get_team_structure()


@router.post("/roles/member")
async def add_member(
    request: AddMemberRequest, ai_assistant: AIAuditAssistant = Depends(get_ai_assistant)
):
    """添加审计成员"""
    try:
        member = ai_assistant.add_member(request.name, request.role_type)
        return {"success": True, "member": member.get_info()}
    except Exception as e:
        logger.error(f"添加成员失败: {e}")
        raise HTTPException(status_code=500, detail="添加失败")


@router.delete("/roles/member/{member_id}")
async def remove_member(member_id: str, ai_assistant: AIAuditAssistant = Depends(get_ai_assistant)):
    """移除审计成员"""
    try:
        success = ai_assistant.remove_member(member_id)
        return {"success": success}
    except Exception as e:
        logger.error(f"移除成员失败: {e}")
        raise HTTPException(status_code=500, detail="移除失败")


@router.post("/roles/chat")
async def chat(request: ChatRequest, ai_assistant: AIAuditAssistant = Depends(get_ai_assistant)):
    """AI审计助手对话"""
    try:
        response = ai_assistant.process_user_request(request.message, request.user_role)
        return response
    except Exception as e:
        logger.error(f"对话处理失败: {e}")
        raise HTTPException(status_code=500, detail="对话失败")


@router.get("/roles/history")
async def get_history(
    limit: int = Query(10), ai_assistant: AIAuditAssistant = Depends(get_ai_assistant)
):
    """获取对话历史"""
    return {"history": ai_assistant.get_conversation_history(limit)}


@router.post("/roles/history/clear")
async def clear_history(ai_assistant: AIAuditAssistant = Depends(get_ai_assistant)):
    """清空对话历史"""
    try:
        ai_assistant.clear_conversation()
        return {"message": "对话历史已清空"}
    except Exception as e:
        logger.error(f"清空历史失败: {e}")
        raise HTTPException(status_code=500, detail="清空失败")


@router.post("/roles/plan")
async def create_plan(
    project_info: dict, ai_assistant: AIAuditAssistant = Depends(get_ai_assistant)
):
    """主审创建实施方案"""
    try:
        main_auditor = ai_assistant.main_auditor
        plan = main_auditor.create_implementation_plan(project_info)
        return plan
    except Exception as e:
        logger.error(f"创建方案失败: {e}")
        raise HTTPException(status_code=500, detail="创建失败")


@router.post("/roles/notification")
async def create_notification(
    project_info: dict, ai_assistant: AIAuditAssistant = Depends(get_ai_assistant)
):
    """主审创建审计通知书"""
    try:
        main_auditor = ai_assistant.main_auditor
        notification = main_auditor.create_notification(project_info)
        return notification
    except Exception as e:
        logger.error(f"创建通知书失败: {e}")
        raise HTTPException(status_code=500, detail="创建失败")
