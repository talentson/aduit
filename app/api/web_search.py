from fastapi import APIRouter, Depends, Query

from app.services.web_search import WebSearchService

from app.api.deps import get_current_active_user

router = APIRouter(

    dependencies=[Depends(get_current_active_user)]

)
web_search = WebSearchService()


@router.get("/search")
async def search_audit_info(keyword: str = Query(""), max_results: int = Query(10)):
    """全网搜索审计相关资料"""
    results = web_search.search(keyword, max_results)
    return {"keyword": keyword, "total": len(results), "results": results}


@router.get("/search/regulations")
async def search_regulations(keyword: str = Query("")):
    """搜索相关法规"""
    results = web_search.get_related_regulations(keyword)
    return {"keyword": keyword, "results": results}


@router.get("/search/cases")
async def search_cases(keyword: str = Query("")):
    """搜索相关案例"""
    results = web_search.get_related_cases(keyword)
    return {"keyword": keyword, "results": results}
