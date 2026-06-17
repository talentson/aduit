"""Knowledge base API routes - consolidated search endpoints.

R2 重构:
  - 所有端点入口/出口使用显式 Pydantic model (见 app.api.schemas)
  - 复用 PaginatedResponse,不再每次手写
  - 兼容前端原有字段名,零行为变更
"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, get_db_transaction, get_knowledge_service
from app.api.response import api_success
from app.api.schemas import (
    IssueMatchRequest,
    KnowledgeBulkCreateItem,
    KnowledgeBulkCreateRequest,
    KnowledgeBulkCreateResponse,
    KnowledgeBulkDeleteRequest,
    KnowledgeBulkDeleteResponse,
    KnowledgeCaseDetailResponse,
    KnowledgeCategoryStats,
    KnowledgeDeleteResponse,
    KnowledgeExportItem,
    KnowledgeExportResponse,
    KnowledgeIssueDetailResponse,
    KnowledgeItemCreate,
    KnowledgeItemPageResponse,
    KnowledgeItemResponse,
    KnowledgeItemUpdate,
    KnowledgeListCursorResponse,
    KnowledgeSearchHit,
    KnowledgeSearchResponse,
    PaginatedResponse,
)
from app.core.errors import not_found, service_error, bad_request
from app.core.logging import get_logger
from app.services.knowledge_service import KnowledgeService

logger = get_logger("audit.knowledge_api")

router = APIRouter(dependencies=[Depends(get_current_user)])


# ──────────────────────────────────────────────────────────
# 内部工具
# ──────────────────────────────────────────────────────────

def _to_hit(item: dict | object) -> KnowledgeSearchHit:
    """统一把 ORM/dict 转成 KnowledgeSearchHit。"""
    if isinstance(item, dict):
        return KnowledgeSearchHit(
            id=str(item.get("id", "")),
            title=item.get("title", ""),
            content=item.get("content", ""),
            category=item.get("category", "general"),
            score=float(item.get("score", 0.0)),
            snippet=item.get("snippet"),
            source=item.get("source", "db"),
        )
    return KnowledgeSearchHit(
        id=str(getattr(item, "id", "")),
        title=getattr(item, "title", ""),
        content=getattr(item, "content", ""),
        category=getattr(item, "category", "general"),
        score=0.0,
        snippet=None,
        source="db",
    )


def _to_response(item: object) -> KnowledgeItemResponse:
    """ORM/dict → KnowledgeItemResponse。

    R25 修复:同时支持 ORM 对象和 dict(list_items_cursor 返回 dict)。
    """
    if isinstance(item, dict):
        version = item.get("version")
        return KnowledgeItemResponse(
            id=str(item.get("id", "")),
            title=item.get("title", ""),
            content=item.get("content", ""),
            category=item.get("category", "general"),
            version=int(version) if version is not None else 1,
            created_at=item.get("created_at"),
            updated_at=item.get("updated_at"),
        )
    version = getattr(item, "version", None)
    return KnowledgeItemResponse(
        id=str(getattr(item, "id", "")),
        title=getattr(item, "title", ""),
        content=getattr(item, "content", ""),
        category=getattr(item, "category", "general"),
        version=int(version) if version is not None else 1,
        created_at=(
            getattr(item, "created_at").isoformat()
            if getattr(item, "created_at", None) is not None
            else None
        ),
        updated_at=(
            getattr(item, "updated_at").isoformat()
            if getattr(item, "updated_at", None) is not None
            else None
        ),
    )


def _to_export_item(item: object) -> KnowledgeExportItem:
    """ORM/dict → KnowledgeExportItem。

    R25 修复:同时支持 ORM 对象和 dict。
    """
    if isinstance(item, dict):
        version = item.get("version")
        return KnowledgeExportItem(
            id=str(item.get("id", "")),
            title=item.get("title", ""),
            content=item.get("content", ""),
            category=item.get("category", "general"),
            version=int(version) if version is not None else 1,
            created_at=item.get("created_at"),
            updated_at=item.get("updated_at"),
        )
    version = getattr(item, "version", None)
    return KnowledgeExportItem(
        id=str(getattr(item, "id", "")),
        title=getattr(item, "title", ""),
        content=getattr(item, "content", ""),
        category=getattr(item, "category", "general"),
        version=int(version) if version is not None else 1,
        created_at=(
            getattr(item, "created_at").isoformat()
            if getattr(item, "created_at", None) is not None
            else None
        ),
        updated_at=(
            getattr(item, "updated_at").isoformat()
            if getattr(item, "updated_at", None) is not None
            else None
        ),
    )


# ──────────────────────────────────────────────────────────
# 搜索端点
# ──────────────────────────────────────────────────────────

async def _do_search(
    svc: KnowledgeService,
    session: AsyncSession,
    keyword: str,
    category: str | None = None,
    highlight: bool = False,
    top_k: int = 10,
) -> KnowledgeSearchResponse:
    t0 = time.time()
    raw = await svc.search(
        query=keyword,
        top_k=top_k,
        category=category,
        mode="hybrid",
        highlight=highlight,
        session=session,
    )
    return KnowledgeSearchResponse(
        total=len(raw),
        results=[_to_hit(r) for r in raw],
        query=keyword,
        mode="hybrid",
        took_ms=int((time.time() - t0) * 1000),
    )


def _search_endpoint(route_path: str, summary: str, default_category: str | None = None):
    """Factory for search endpoints — R2: 返回 KnowledgeSearchResponse。

    R13: 异常分层 — 内部错误抛 service_error,由全局 AppError handler 接管。
    """
    @router.get(route_path, summary=summary)
    async def _endpoint(
        request: Request,
        keyword: str = Query(""),
        category: str = Query(""),
        highlight: bool = Query(False),
        top_k: int = Query(10, ge=1, le=100),
        session: AsyncSession = Depends(get_db),
        svc: KnowledgeService = Depends(get_knowledge_service),
    ):
        try:
            cat = category or default_category or None
            data = await _do_search(svc, session, keyword, cat, highlight, top_k)
            return api_success(data=data.model_dump())
        except Exception as e:
            logger.error("搜索失败: %s", e, exc_info=True)
            raise service_error("knowledge.search", "搜索失败", {"error": str(e)})
    return _endpoint


# Consolidated search endpoints
_search_endpoint("/regulations", "搜索法规", "法规")
_search_endpoint("/issues", "搜索问题", "审计问题")
_search_endpoint("/cases", "搜索案例", "审计案例")


@router.get("/categories", summary="获取知识库分类")
async def get_categories(
    request: Request,
    session: AsyncSession = Depends(get_db),
    svc: KnowledgeService = Depends(get_knowledge_service),
):
    """获取知识库分类"""
    try:
        stats = await svc.get_stats(session)
        # 兼容旧字段: stats 可能是 dict 也可能是 ORM
        if hasattr(stats, "get"):
            # R71 修复: 适配 service 的字段名(total_items + categories[].name)
            total = int(stats.get("total", 0) or stats.get("total_items", 0) or 0)
            by_cat_raw = stats.get("by_category", {})
            if not by_cat_raw and stats.get("categories"):
                # service 返回的是 list[dict],转换为 dict
                by_cat_raw = {
                    c.get("name", ""): c.get("count", 0)
                    for c in stats["categories"] if isinstance(c, dict)
                }
            data = KnowledgeCategoryStats(
                total=total,
                by_category=dict(by_cat_raw or {}),
            )
        else:
            data = KnowledgeCategoryStats(total=0, by_category={})
        return api_success(data=data.model_dump())
    except Exception as e:
        logger.error("获取分类失败: %s", e)
        raise service_error("knowledge.categories", "获取分类失败", {"error": str(e)})


@router.post("/match", summary="关键词匹配问题")
async def match_issues(
    request: Request,
    body: IssueMatchRequest,
    session: AsyncSession = Depends(get_db),
    svc: KnowledgeService = Depends(get_knowledge_service),
):
    """根据关键词匹配问题 — R2: 用 IssueMatchRequest (统一 schema)"""
    try:
        query = " ".join(body.keywords)
        data = await _do_search(
            svc, session, query, body.category, top_k=body.top_k,
        )
        return api_success(data=data.model_dump())
    except Exception as e:
        logger.error("匹配问题失败: %s", e, exc_info=True)
        raise service_error("knowledge.match", "匹配失败", {"error": str(e)})


@router.get("/regulation/{issue_category}", summary="查找相关法规")
async def get_regulation(
    request: Request,
    issue_category: str,
    session: AsyncSession = Depends(get_db),
    svc: KnowledgeService = Depends(get_knowledge_service),
):
    """根据问题类别查找相关法规"""
    try:
        data = await _do_search(svc, session, issue_category, top_k=10)
        return api_success(data=data.model_dump())
    except Exception as e:
        logger.error("查找法规失败: %s", e, exc_info=True)
        raise service_error("knowledge.regulation", "查找失败", {"error": str(e)})


@router.get("/export", summary="导出知识库")
async def export_knowledge(
    request: Request,
    category: str = Query(""),
    format: str = Query("json"),
    session: AsyncSession = Depends(get_db),
    svc: KnowledgeService = Depends(get_knowledge_service),
):
    try:
        items = await svc.export_items(session, category=category or None, format=format)
        payload = KnowledgeExportResponse(
            total=len(items),
            items=[_to_export_item(it) for it in items],
            format=format,
            category=category or None,
        )
        return api_success(data=payload.model_dump())
    except Exception as e:
        logger.error("导出知识库失败: %s", e)
        raise service_error("knowledge.export", "导出失败", {"error": str(e)})


@router.get("/issue/{issue_id}", summary="获取问题详情")
async def get_issue_detail(
    request: Request,
    issue_id: str,
    session: AsyncSession = Depends(get_db),
    svc: KnowledgeService = Depends(get_knowledge_service),
):
    """获取问题详情 — R13: 复用 svc.get_item,避免直接创建 Repository。"""
    try:
        item = await svc.get_item(session, issue_id)
        if not item:
            raise not_found("问题", issue_id)
        raw_regs = await svc.search(query=item.title, mode="hybrid", session=session)
        payload = KnowledgeIssueDetailResponse(
            issue=_to_response(item),
            regulations=[_to_hit(r) for r in raw_regs],
        )
        return api_success(data=payload.model_dump())
    except ValueError as e:
        raise bad_request("无效的 ID 格式", {"id": str(issue_id), "error": str(e)})
    except Exception as e:
        logger.error("获取问题详情失败: %s", e, exc_info=True)
        raise service_error("knowledge.issue_detail", "获取详情失败", {"error": str(e)})


@router.get("/case/{case_id}", summary="获取案例详情")
async def get_case_detail(
    request: Request,
    case_id: str,
    session: AsyncSession = Depends(get_db),
    svc: KnowledgeService = Depends(get_knowledge_service),
):
    """获取案例详情 — R13: 复用 svc.get_item,避免直接创建 Repository。"""
    try:
        item = await svc.get_item(session, case_id)
        if not item:
            raise not_found("案例", case_id)
        payload = KnowledgeCaseDetailResponse(case=_to_response(item))
        return api_success(data=payload.model_dump())
    except ValueError as e:
        raise bad_request("无效的 ID 格式", {"id": str(case_id), "error": str(e)})
    except Exception as e:
        logger.error("获取案例详情失败: %s", e)
        raise service_error("knowledge.case_detail", "获取详情失败", {"error": str(e)})


@router.get("/list-cursor", summary="游标分页列出知识库条目")
async def list_items_cursor(
    request: Request,
    cursor: str | None = Query(None),
    limit: int = Query(20, ge=1, le=200),
    category: str | None = Query(None),
    session: AsyncSession = Depends(get_db),
    svc: KnowledgeService = Depends(get_knowledge_service),
):
    """游标分页列出知识库条目。"""
    try:
        result = await svc.list_items_cursor(
            session, limit=limit, cursor=cursor, category=category,
        )
        payload = KnowledgeListCursorResponse(
            items=[_to_response(it) for it in result["items"]],
            next_cursor=result.get("next_cursor"),
            has_more=bool(result.get("has_more", False)),
            total=int(result.get("total", 0)),
        )
        return api_success(data=payload.model_dump())
    except Exception as e:
        logger.error("获取知识列表失败: %s", e)
        raise service_error("knowledge.list_cursor", "获取列表失败", {"error": str(e)})


# ──────────────────────────────────────────────────────────
# CRUD endpoints
# ──────────────────────────────────────────────────────────

@router.post("/items", summary="Create knowledge item")
async def create_knowledge_item(
    request: Request,
    body: KnowledgeItemCreate,
    session: AsyncSession = Depends(get_db_transaction),
    svc: KnowledgeService = Depends(get_knowledge_service),
):
    """创建知识库条目"""
    try:
        item = await svc.create_item(session, body.title, body.content, body.category)
        return api_success(data=_to_response(item).model_dump())
    except Exception as e:
        logger.error("创建知识条目失败: %s", e)
        raise service_error("knowledge.create", "创建失败", {"error": str(e)})


@router.get("/items/{item_id}", summary="Get knowledge item")
async def get_knowledge_item(
    request: Request,
    item_id: str,
    session: AsyncSession = Depends(get_db),
    svc: KnowledgeService = Depends(get_knowledge_service),
):
    """根据 ID 获取知识库条目详情"""
    try:
        item = await svc.get_item(session, item_id)
        if not item:
            raise not_found("条目", item_id)
        return api_success(data=_to_response(item).model_dump())
    except ValueError as e:
        raise bad_request("无效的 ID 格式", {"id": str(item_id), "error": str(e)})
    except Exception as e:
        logger.error("获取知识条目失败: %s", e)
        raise service_error("knowledge.get", "获取失败", {"error": str(e)})


@router.put("/items/{item_id}", summary="Update knowledge item")
async def update_knowledge_item(
    request: Request,
    item_id: str,
    body: KnowledgeItemUpdate,
    session: AsyncSession = Depends(get_db_transaction),
    svc: KnowledgeService = Depends(get_knowledge_service),
):
    """更新知识库条目"""
    try:
        item = await svc.get_item(session, item_id)
        if not item:
            raise not_found("条目", item_id)
        updated = await svc.update_item(
            session, item,
            title=body.title,
            content=body.content,
            category=body.category,
        )
        return api_success(data=_to_response(updated).model_dump())
    except ValueError as e:
        raise bad_request("无效的 ID 格式", {"id": str(item_id), "error": str(e)})
    except Exception as e:
        logger.error("更新知识条目失败: %s", e)
        raise service_error("knowledge.update", "更新失败", {"error": str(e)})


@router.delete("/items/{item_id}", summary="Delete knowledge item")
async def delete_knowledge_item(
    request: Request,
    item_id: str,
    session: AsyncSession = Depends(get_db_transaction),
    svc: KnowledgeService = Depends(get_knowledge_service),
):
    """删除指定的知识库条目 — R2: 返回 KnowledgeDeleteResponse"""
    try:
        deleted = await svc.delete_item(session, item_id)
        if not deleted:
            raise not_found("条目", item_id)
        payload = KnowledgeDeleteResponse(deleted=True, id=item_id)
        return api_success(data=payload.model_dump())
    except ValueError as e:
        raise bad_request("无效的 ID 格式", {"id": str(item_id), "error": str(e)})
    except Exception as e:
        logger.error("删除知识条目失败: %s", e)
        raise service_error("knowledge.delete", "删除失败", {"error": str(e)})


@router.get("/items", summary="List knowledge items")
async def list_knowledge_items(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    category: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
    svc: KnowledgeService = Depends(get_knowledge_service),
):
    """获取知识库条目列表(分页) — R2: 用 KnowledgeItemPageResponse"""
    try:
        items, total = await svc.list_items(
            session, category=category or None, limit=page_size, offset=(page - 1) * page_size,
        )
        payload = KnowledgeItemPageResponse(
            items=[_to_response(it).model_dump() for it in items],
            total=total,
            page=page,
            page_size=page_size,
        )
        return api_success(data=payload.model_dump())
    except Exception as e:
        logger.error("获取知识列表失败: %s", e)
        raise service_error("knowledge.list", "获取列表失败", {"error": str(e)})


# ──────────────────────────────────────────────────────────
# R9: 批量操作端点
# ──────────────────────────────────────────────────────────

@router.post("/items/bulk", summary="R9 批量创建知识库条目")
async def bulk_create_items(
    request: Request,
    body: KnowledgeBulkCreateRequest,
    session: AsyncSession = Depends(get_db_transaction),
    svc: KnowledgeService = Depends(get_knowledge_service),
):
    """批量创建知识库条目,事务化保证一致性。"""
    from sqlalchemy import select
    from app.infrastructure.models import KnowledgeItem

    try:
        results: list[KnowledgeBulkCreateItem] = []
        created = skipped = failed = 0

        # skip_duplicates 模式:先批量查重
        existing_titles: set[str] = set()
        if body.skip_duplicates and body.items:
            titles = [it.title for it in body.items]
            q = select(KnowledgeItem.title).where(KnowledgeItem.title.in_(titles))
            rows = await session.execute(q)
            existing_titles = {r[0] for r in rows.all()}

        for it in body.items:
            try:
                if body.skip_duplicates and it.title in existing_titles:
                    results.append(KnowledgeBulkCreateItem(
                        title=it.title, status="skipped",
                    ))
                    skipped += 1
                    continue
                item = await svc.create_item(session, it.title, it.content, it.category)
                results.append(KnowledgeBulkCreateItem(
                    id=str(getattr(item, "id", "")),
                    title=it.title, status="created",
                ))
                created += 1
                existing_titles.add(it.title)  # 同一批次内去重
            except Exception as e:
                logger.warning("R9 bulk create '%s' failed: %s", it.title, e)
                results.append(KnowledgeBulkCreateItem(
                    title=it.title, status="failed", error=str(e),
                ))
                failed += 1

        payload = KnowledgeBulkCreateResponse(
            total=len(body.items),
            created=created,
            skipped=skipped,
            failed=failed,
            items=results,
        )
        return api_success(data=payload.model_dump())
    except Exception as e:
        logger.error("R9 bulk create 异常: %s", e, exc_info=True)
        raise service_error("knowledge.bulk_create", f"批量创建失败: {e}", {"error": str(e)})


@router.post("/items/bulk-delete", summary="R9 批量删除知识库条目")
async def bulk_delete_items(
    request: Request,
    body: KnowledgeBulkDeleteRequest,
    session: AsyncSession = Depends(get_db_transaction),
    svc: KnowledgeService = Depends(get_knowledge_service),
):
    """批量删除知识库条目,返回每条结果。"""
    failed_ids: list[str] = []
    deleted = 0
    for item_id in body.ids:
        try:
            ok = await svc.delete_item(session, item_id)
            if ok:
                deleted += 1
            else:
                failed_ids.append(item_id)
        except Exception as e:
            logger.warning("R9 bulk delete '%s' failed: %s", item_id, e)
            failed_ids.append(item_id)
    payload = KnowledgeBulkDeleteResponse(
        requested=len(body.ids),
        deleted=deleted,
        failed=len(failed_ids),
        failed_ids=failed_ids,
    )
    return api_success(data=payload.model_dump())
