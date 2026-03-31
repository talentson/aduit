from fastapi import APIRouter, Query, Depends, HTTPException
from typing import Optional, List
from functools import lru_cache

from app.services.knowledge_base import AuditKnowledgeBase
from app.services.unified_audit_analyzer import AuditAnalyzer
from app.core.logger import logger
from pydantic import BaseModel

from app.api.deps import get_current_active_user

router = APIRouter(

    dependencies=[Depends(get_current_active_user)]

)


@lru_cache()
def get_knowledge_base() -> AuditKnowledgeBase:
    return AuditKnowledgeBase()


def get_audit_analyzer() -> AuditAnalyzer:
    return AuditAnalyzer()


class IssueSearchRequest(BaseModel):
    keywords: List[str]
    category: Optional[str] = None
    severity: Optional[str] = None


@router.get("/regulations")
async def search_regulations(
    keyword: str = Query(""),
    category: str = Query(""),
    kb: AuditKnowledgeBase = Depends(get_knowledge_base),
):
    """搜索审计法规"""
    try:
        results = kb.search_regulations(keyword, category)
        return {"total": len(results), "results": results}
    except Exception as e:
        logger.error(f"搜索法规失败: {e}")
        raise HTTPException(status_code=500, detail="搜索失败")


@router.get("/issues")
async def search_issues(
    keyword: str = Query(""),
    category: str = Query(""),
    severity: str = Query(""),
    kb: AuditKnowledgeBase = Depends(get_knowledge_base),
):
    """搜索审计问题库"""
    try:
        results = kb.search_issues(keyword, category, severity)
        return {"total": len(results), "results": results}
    except Exception as e:
        logger.error(f"搜索问题失败: {e}")
        raise HTTPException(status_code=500, detail="搜索失败")


@router.get("/cases")
async def search_cases(
    keyword: str = Query(""),
    category: str = Query(""),
    kb: AuditKnowledgeBase = Depends(get_knowledge_base),
):
    """搜索审计案例"""
    try:
        results = kb.search_cases(keyword, category)
        return {"total": len(results), "results": results}
    except Exception as e:
        logger.error(f"搜索案例失败: {e}")
        raise HTTPException(status_code=500, detail="搜索失败")


@router.get("/categories")
async def get_categories(kb: AuditKnowledgeBase = Depends(get_knowledge_base)):
    """获取知识库分类"""
    return kb.get_all_categories()


@router.post("/match")
async def match_issues(
    request: IssueSearchRequest, kb: AuditKnowledgeBase = Depends(get_knowledge_base)
):
    """根据关键词匹配问题"""
    try:
        results = kb.get_issue_by_keywords(request.keywords)
        return {"total": len(results), "results": results}
    except Exception as e:
        logger.error(f"匹配问题失败: {e}")
        raise HTTPException(status_code=500, detail="匹配失败")


@router.get("/regulation/{issue_category}")
async def get_regulation(
    issue_category: str, kb: AuditKnowledgeBase = Depends(get_knowledge_base)
):
    """根据问题类别查找相关法规"""
    try:
        results = kb.get_regulation_by_issue(issue_category)
        return {"total": len(results), "results": results}
    except Exception as e:
        logger.error(f"查找法规失败: {e}")
        raise HTTPException(status_code=500, detail="查找失败")


@router.get("/export")
async def export_knowledge(
    knowledge_type: str = Query("all"),
    kb: AuditKnowledgeBase = Depends(get_knowledge_base),
):
    """导出知识库"""
    return kb.export_knowledge(knowledge_type)


@router.get("/issue/{issue_id}")
async def get_issue_detail(
    issue_id: str, kb: AuditKnowledgeBase = Depends(get_knowledge_base)
):
    """获取问题详情"""
    # 从统一知识库中搜索匹配的问题
    results = kb.search_knowledge(
        query="",  # 空查询获取所有结果
        top_k=1000,
        category="审计问题",
    )

    # 查找匹配ID的问题
    for issue in results:
        if issue["id"] == issue_id:
            # 获取相关法规
            regulations = kb.get_regulation_by_issue(issue["category"])
            return {"issue": issue, "regulations": regulations}

    raise HTTPException(status_code=404, detail="问题不存在")


@router.get("/case/{case_id}")
async def get_case_detail(
    case_id: str, kb: AuditKnowledgeBase = Depends(get_knowledge_base)
):
    """获取案例详情"""
    # 从统一知识库中搜索匹配的案例
    results = kb.search_knowledge(
        query="",  # 空查询获取所有结果
        top_k=1000,
        category="审计案例",
    )

    # 查找匹配ID的案例
    for case in results:
        if case["id"] == case_id:
            return {"case": case}

    raise HTTPException(status_code=404, detail="案例不存在")
