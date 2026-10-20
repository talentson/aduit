"""Knowledge base API routes - consolidated search endpoints.

R2 重构:
  - 所有端点入口/出口使用显式 Pydantic model (见 app.api.schemas)
  - 复用 PaginatedResponse,不再每次手写
  - 兼容前端原有字段名,零行为变更
"""
from __future__ import annotations

import asyncio
import time
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, get_db_transaction, get_knowledge_service, require_admin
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
)
from app.core.errors import bad_request, not_found, service_error, unavailable
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.offload import run_blocking
from app.core.permissions import Action, Resource, require_action
from app.services.knowledge_service import KnowledgeService, reindex_status

logger = get_logger("audit.knowledge_api")

router = APIRouter(dependencies=[Depends(get_current_user)])


# ──────────────────────────────────────────────────────────
# 内部工具
# ──────────────────────────────────────────────────────────

def _to_hit(item: dict | object) -> KnowledgeSearchHit:
    """统一把 ORM/dict/向量搜索结果 转成 KnowledgeSearchHit。"""
    if isinstance(item, dict):
        metadata = item.get("metadata", {}) or {}
        title = item.get("title") or metadata.get("title", "")
        content = item.get("content", "")
        category = item.get("category") or metadata.get("category", "general")
        return KnowledgeSearchHit(
            id=str(item.get("id", "")),
            title=title,
            content=content,
            category=category,
            score=float(item.get("score", 0.0)),
            snippet=item.get("snippet") or content[:200] if content else None,
            source=item.get("source", "db"),
        )
    return KnowledgeSearchHit(
        id=str(getattr(item, "id", "")),
        title=getattr(item, "title", ""),
        content=getattr(item, "content", ""),
        category=getattr(item, "category", "general"),
        score=0.0,
        snippet=getattr(item, "content", "")[:200] if getattr(item, "content", "") else None,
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
            item.created_at.isoformat()
            if getattr(item, "created_at", None) is not None
            else None
        ),
        updated_at=(
            item.updated_at.isoformat()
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
            item.created_at.isoformat()
            if getattr(item, "created_at", None) is not None
            else None
        ),
        updated_at=(
            item.updated_at.isoformat()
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
    # 每请求真值走**返回值**（收口轮工作项 3 / 整枝 Important #2）：
    # 以前这里是 `await svc.search(...)` 之后再 `await svc.vector_index_state()`（又一次 await），
    # 然后才读 `svc.last_search_vector_hits()` —— 那个值挂在容器单例上，
    # 两个并发检索会互相顶掉，`vector_used` 因此会说出**别人**的向量命中情况。
    # 单例上的诊断只留给 /stats、/health、/init-status 这类带外读点。
    raw, vector_path = await svc.search_with_provenance(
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
        # Task 4：调用方不必再轮询 /stats 就能看出"这个空结果值不值得信"。
        # `vector_index_state()` 是 async 而且是刻意的（修复轮 1 / F-1）：它先经 store 的
        # 公开读数口 `fresh_count()` 当场读一次条数，再贴标签 —— 否则索引被外部掏空后
        # 这里会继续用写后缓存值说 `healthy`。
        # `vector_used` 来自上面那次调用的 `vector_path`，**不再**跨 await 读实例属性。
        index_state=await svc.vector_index_state(),
        vector_used=(vector_path.hits or 0) > 0,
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
        except AppError:
            raise
        except Exception as e:
            logger.error("搜索失败: %s", e, exc_info=True)
            raise service_error("knowledge.search", "搜索失败", {"error": str(e)})
    return _endpoint


# Consolidated search endpoints
_search_endpoint("/regulations", "搜索法规", "法规")
_search_endpoint("/issues", "搜索问题", "审计问题")
_search_endpoint("/cases", "搜索案例", "审计案例")


@router.get("/search", summary="搜索知识库")
async def search_knowledge(
    request: Request,
    query: str = Query(""),
    category: str = Query(""),
    top_k: int = Query(10, ge=1, le=100),
    session: AsyncSession = Depends(get_db),
    svc: KnowledgeService = Depends(get_knowledge_service),
):
    """通用知识库搜索 — 跨分类全文检索。"""
    try:
        data = await _do_search(svc, session, query, category or None, False, top_k)
        return api_success(data=data.model_dump())
    except AppError:
        raise
    except Exception as e:
        logger.error("搜索失败: %s", e, exc_info=True)
        raise service_error("knowledge.search", "搜索失败", {"error": str(e)})


@router.get("/categories", summary="获取知识库分类")
async def get_categories(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db),
    svc: KnowledgeService = Depends(get_knowledge_service),
):
    """获取知识库分类"""
    try:
        # R38: aggregated category stats change infrequently; allow short client-side
        # caching to cut repeated DB aggregation queries on dashboard refreshes.
        response.headers["Cache-Control"] = "max-age=60, must-revalidate"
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
    except AppError:
        raise
    except Exception as e:
        logger.error("获取分类失败: %s", e)
        raise service_error("knowledge.categories", "获取分类失败", {"error": str(e)})


@router.get("/stats", summary="获取知识库统计信息")
async def get_knowledge_stats(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db),
    svc: KnowledgeService = Depends(get_knowledge_service),
):
    """获取知识库统计信息 — 包含总数、分类统计、向量状态等"""
    try:
        response.headers["Cache-Control"] = "max-age=60, must-revalidate"
        stats = await svc.get_stats(session)

        g = None
        graph_stats = {"entities": 0, "relations": 0}
        # 图谱统计取不到 ≠ 图谱是空的：这两种答案必须能在响应里分辨出来。
        graph_error: str | None = None
        try:
            from app.core.knowledge_graph import get_global_graph
            g = get_global_graph()
            graph_stats = g.stats()
        except AppError:
            raise
        except Exception as e:  # noqa: BLE001 - 兜底保留，但不再 `pass`
            graph_error = f"{type(e).__name__}: {e}"
            logger.warning(
                "知识图谱统计不可用，本轮按 0 上报（graph_status=unavailable，"
                "不是\"图谱里没有\"）: %s", graph_error
            )

        total = int(stats.get("total", 0) or stats.get("total_items", 0) or 0)
        categories = []
        by_category = {}
        if stats.get("categories"):
            categories = stats["categories"]
            by_category = {
                c.get("name", ""): c.get("count", 0)
                for c in categories if isinstance(c, dict)
            }

        data = {
            "total": total,
            "total_items": total,
            "categories": categories,
            "by_category": by_category,
            # vector_status / vector_detail 来自 vector_store.state()
            # （available + 条数 + 最后错误），不再由 `_initialized` 旗标推导。
            "vector_status": stats.get("vector_status", "unknown"),
            "vector_detail": stats.get("vector_detail", {}),
            "vector_count": stats.get("vector_count", -1),
            "embedding": stats.get("embedding", "unknown"),
            "semantic_embedding": stats.get("semantic_embedding", getattr(svc, "_is_semantic", False)),
            "bm25_ready": svc._bm25_index.get("initialized", False),
            "graph_stats": graph_stats,
            "graph_status": "ok" if graph_error is None else "unavailable",
            "graph_error": graph_error,
        }
        return api_success(data=data)
    except AppError:
        raise
    except Exception as e:
        logger.error("获取知识库统计失败: %s", e, exc_info=True)
        raise service_error("knowledge.stats", "获取统计失败", {"error": str(e)})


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
    except AppError:
        raise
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
    except AppError:
        raise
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
    except AppError:
        raise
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
    except AppError:
        raise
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
    except AppError:
        raise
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
    except AppError:
        raise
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
    except AppError:
        raise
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
    except AppError:
        # R81-R90: re-raise AppError (NotFound, Validation, etc.) so the
        # global error handler maps them to the correct status code instead
        # of being swallowed by the generic handler below.
        raise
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
    except AppError:
        # R81-R90: re-raise AppError so correct status code is preserved.
        raise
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
    except AppError:
        # R81-R90: re-raise AppError so correct status code is preserved.
        raise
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
    except AppError:
        raise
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
            except AppError:
                raise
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
    except AppError:
        raise
    except Exception as e:
        logger.error("R9 bulk create 异常: %s", e, exc_info=True)
        raise service_error("knowledge.bulk_create", f"批量创建失败: {e}", {"error": str(e)})


@router.post("/items/bulk-delete", summary="R9 批量删除知识库条目")
async def bulk_delete_items(
    request: Request,
    body: KnowledgeBulkDeleteRequest,
    session: AsyncSession = Depends(get_db_transaction),
    svc: KnowledgeService = Depends(get_knowledge_service),
    user: dict = Depends(require_action(Resource.KNOWLEDGE, Action.DELETE)),
):
    """批量删除知识库条目,返回每条结果。

    仅 admin（权限矩阵 KNOWLEDGE/DELETE）：全局知识库是所有审计项目共用的底料，
    此前任意登录用户可清空。
    """
    failed_ids: list[str] = []
    deleted = 0
    for item_id in body.ids:
        try:
            ok = await svc.delete_item(session, item_id)
            if ok:
                deleted += 1
            else:
                failed_ids.append(item_id)
        except AppError:
            raise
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


# ──────────────────────────────────────────────────────────
# 知识库升级新增端点 (2026-07-02)
# ──────────────────────────────────────────────────────────

from pydantic import BaseModel, Field


class QARequest(BaseModel):
    question: str
    category: str | None = None
    top_k: int = 5
    use_web: bool = False
    auto_web: bool = True


class QASourceItem(BaseModel):
    id: str
    title: str
    snippet: str
    score: float
    category: str = ""
    url: str = ""
    source_type: str = "local"


class QAResponseModel(BaseModel):
    answer: str
    sources: list[QASourceItem]
    intent: str = ""
    entity: str = ""
    confidence: float = 0.0
    graph_answer: str = ""
    took_ms: int = 0
    used_llm: bool = False
    web_used: bool = False
    web_sources: list[QASourceItem] = []


class WebSearchRequest(BaseModel):
    query: str
    top_k: int = 5


class WebSearchResultItem(BaseModel):
    title: str
    url: str
    snippet: str


class WebSearchResponseModel(BaseModel):
    query: str
    results: list[WebSearchResultItem]
    total: int = 0
    message: str = ""
    took_ms: int = 0
    from_cache: bool = False
    error: str = ""


class InitStatusResponse(BaseModel):
    initialized: bool
    total_items: int
    categories: dict[str, int]
    vector_status: str
    semantic_embedding: bool
    bm25_ready: bool
    graph_stats: dict
    errors: list[str]
    # Phase 2 Task 3: 来自 vector_store.state() 的原始快照
    # （available / embedding / count / last_error），供运维分辨
    # "空索引""索引死了""没匹配上"三种答案。
    vector_detail: dict[str, Any] = Field(default_factory=dict)


@router.post("/qa", summary="知识库智能问答")
async def knowledge_qa(
    body: QARequest,
    session: AsyncSession = Depends(get_db),
    svc: KnowledgeService = Depends(get_knowledge_service),
):
    """RAG智能问答 — 融合混合检索+图谱推理+可选网络搜索。"""
    try:
        from app.services.knowledge_qa import KnowledgeQAService
        qa_svc = KnowledgeQAService(knowledge_service=svc)
        result = await qa_svc.answer(
            body.question,
            category=body.category,
            top_k=body.top_k,
            use_web=body.use_web,
            auto_web=body.auto_web,
        )

        def _to_source(s):
            return QASourceItem(
                id=s.item_id, title=s.title, snippet=s.snippet,
                score=round(s.score, 4), category=s.category,
                url=getattr(s, "url", ""), source_type=getattr(s, "source_type", "local"),
            )

        sources = [_to_source(s) for s in result.sources]
        web_sources = [_to_source(s) for s in result.web_sources]
        payload = QAResponseModel(
            answer=result.answer,
            sources=sources,
            web_sources=web_sources,
            intent=result.intent,
            entity=result.entity,
            confidence=round(result.confidence, 3),
            graph_answer=result.graph_answer,
            took_ms=result.took_ms,
            used_llm=result.used_llm,
            web_used=result.web_used,
        )
        return api_success(data=payload.model_dump())
    except AppError:
        raise
    except Exception as e:
        logger.error("智能问答失败: %s", e, exc_info=True)
        raise service_error("knowledge.qa", "问答失败", {"error": str(e)})


@router.post("/web-search", summary="网络搜索")
async def web_search(
    body: WebSearchRequest,
):
    """独立网络搜索端点(DuckDuckGo)。"""
    try:
        from app.services.web_search import get_web_search_service
        ws = get_web_search_service()
        if ws is None:
            return api_success(data=WebSearchResponseModel(
                query=body.query, results=[], total=0, message="网络搜索服务不可用",
            ))
        resp = await ws.search(body.query, top_k=body.top_k)
        results = [
            WebSearchResultItem(title=r.title, url=r.url, snippet=r.snippet)
            for r in resp.results
        ]
        payload = WebSearchResponseModel(
            query=resp.query,
            results=results,
            total=len(results),
            message="",
            took_ms=resp.took_ms,
            from_cache=resp.from_cache,
            error=resp.error,
        )
        return api_success(data=payload.model_dump())
    except AppError:
        raise
    except Exception as e:
        logger.error("网络搜索失败: %s", e, exc_info=True)
        raise service_error("knowledge.web_search", "网络搜索失败", {"error": str(e)})


@router.post("/upload", summary="上传知识文件（支持多文件/文件夹）")
async def upload_knowledge_files(
    request: Request,
    session: AsyncSession = Depends(get_db_transaction),
    svc: KnowledgeService = Depends(get_knowledge_service),
):
    """批量上传知识文件并导入，支持文件夹结构。

    支持文本类(TXT/MD/JSON/CSV/XML)、Office(DOCX/XLSX/PPTX)、
    网页(HTML/RTF)、OpenDocument(ODS/ODT/ODP)、电子书(EPUB)、PDF 等格式。

    文件夹上传时，前端通过 webkitRelativePath 传递相对路径，
    后端自动从文件名中提取文件夹路径作为分类标签。
    """
    from pathlib import Path

    from app.services.document_service import DocumentService
    from app.services.knowledge_parser import KnowledgeParser

    try:
        form = await request.form()
        files = form.getlist("files")
        category = form.get("category", "general")
        if isinstance(category, str):
            cat = category or "general"
        else:
            cat = "general"
        # 文件夹上传：前端传递的文件夹相对路径
        folder_path = form.get("folder_path", "")
        if not isinstance(folder_path, str):
            folder_path = ""

        parser = KnowledgeParser()
        doc_svc = DocumentService()
        # 文本类扩展名: 可直接用 KnowledgeParser 解析
        text_extensions = {".txt", ".md", ".json", ".csv", ".xml"}
        created = 0
        skipped = 0
        errors: list[str] = []
        results: list[dict] = []

        for file in files:
            # 逐个文件的落盘/解析都是同步工作：每条目先让出一拍，
            # 一次导入几十个文件时心跳与健康检查仍可插进来
            await asyncio.sleep(0)
            if not hasattr(file, "filename") or not file.filename:
                continue
            filename = file.filename

            # 从文件名中提取文件夹路径（浏览器通过 webkitRelativePath 传入）
            # 例如: "法规文件/税法/增值税法.pdf" → 文件夹路径="法规文件/税法", 文件名="增值税法.pdf"
            file_category = cat
            actual_filename = filename
            if "/" in filename or "\\" in filename:
                parts = filename.replace("\\", "/").split("/")
                if len(parts) > 1:
                    # 提取文件夹路径作为分类
                    file_category = "/".join(parts[:-1])
                    actual_filename = parts[-1]

            # 如果显式传了 folder_path 且文件名无路径，则用 folder_path 作为分类
            if folder_path and file_category == cat:
                file_category = folder_path

            ext = Path(actual_filename).suffix.lower()
            if ext not in parser.SUPPORTED_EXTENSIONS:
                errors.append(f"不支持的格式: {filename}")
                skipped += 1
                results.append({
                    "filename": filename,
                    "status": "skipped",
                    "reason": f"不支持的格式: {ext}",
                    "category": file_category,
                })
                continue
            try:
                if ext in text_extensions:
                    # 文本类: 直接用 KnowledgeParser 解析
                    content = await file.read()
                    text = content.decode("utf-8", errors="ignore")
                    items = parser.parse_text(actual_filename, text, file_category)
                else:
                    # 二进制类: 先落盘再用 DocumentService 提取文本
                    content = await file.read()
                    import uuid as _uuid
                    upload_dir = Path(doc_svc._upload_dir)
                    upload_dir.mkdir(parents=True, exist_ok=True)
                    tmp_path = upload_dir / f"kb_upload_{_uuid.uuid4().hex}{ext}"
                    # 写盘（整份文档的字节）走解析线程池；extract_text 内部本来就
                    # 是 run_blocking，所以这一段没有一个同步 IO 留在事件循环上。
                    try:
                        await run_blocking(
                            tmp_path.write_bytes, content, label="knowledge.upload.write"
                        )
                    except AppError as we:
                        # 逐文件容错（修复轮 1 F-1）：`run_blocking` 把线程里的任何异常
                        # （磁盘满、权限、只读挂载）统一翻成 503 形状的 `AppError`，
                        # 而旧姿势 `except AppError: raise` 会让**一份写不进盘的文件
                        # 否决整批导入**（同批其余文件连解析都不会开始）。失败原因进本端点
                        # 既有的 skip/reason 记账：不静默、不升级成整批 503。
                        logger.warning("跳过无法落盘的导入文件 %s: %s", filename, we)
                        errors.append(f"{filename}: {we.message}")
                        skipped += 1
                        results.append({
                            "filename": filename,
                            "status": "skipped",
                            "reason": f"落盘失败: {we.message}",
                            "category": file_category,
                        })
                        try:
                            tmp_path.unlink()
                        except OSError:
                            # 半截临时文件的清理：能删就删，删不掉也不能把它变成整批的错
                            pass
                        continue
                    try:
                        text = await doc_svc.extract_text(str(tmp_path))
                    except AppError as pe:
                        # 逐文件容错：一份坏文件不得否决整批导入（Phase 2 可用性目标）。
                        # 显式失败原因进本端点既有的 skip/reason 记账，不静默、不升级为 503。
                        logger.warning("跳过无法解析的文件 %s: %s", filename, pe)
                        errors.append(f"{filename}: {pe.message}")
                        skipped += 1
                        results.append({
                            "filename": filename,
                            "status": "skipped",
                            "reason": f"解析失败: {pe.message}",
                            "category": file_category,
                        })
                        continue
                    finally:
                        try:
                            tmp_path.unlink()
                        except OSError:
                            pass
                    if not text.strip():
                        errors.append(f"{filename}: 无法提取文本内容")
                        skipped += 1
                        results.append({
                            "filename": filename,
                            "status": "skipped",
                            "reason": "无法提取文本内容",
                            "category": file_category,
                        })
                        continue
                    items = parser.parse_text(actual_filename, text, file_category)

                for item in items:
                    title = item.get("title", "").strip()
                    text_content = item.get("content", "").strip()
                    if not title or not text_content:
                        skipped += 1
                        continue
                    if len(title) > 500:
                        title = title[:500]
                    await svc.create_item(session, title, text_content, item.get("category", file_category))
                    created += 1

                results.append({
                    "filename": filename,
                    "status": "created",
                    "category": file_category,
                })
            except AppError:
                raise
            except Exception as e:
                errors.append(f"{filename}: {e}")
                logger.warning("上传文件解析失败 %s: %s", filename, e)
                results.append({
                    "filename": filename,
                    "status": "error",
                    "reason": str(e),
                    "category": file_category,
                })

        svc._invalidate_bm25_index()
        payload = {
            "created": created,
            "skipped": skipped,
            "errors": errors,
            "total": len(files) if files else 0,
            "items": results,
        }
        return api_success(data=payload)
    except AppError:
        raise
    except Exception as e:
        logger.error("文件上传失败: %s", e, exc_info=True)
        raise service_error("knowledge.upload", "上传失败", {"error": str(e)})


@router.post("/reindex", summary="重建向量索引")
async def reindex_vectors(
    session: AsyncSession = Depends(get_db),
    svc: KnowledgeService = Depends(get_knowledge_service),
    admin: dict = Depends(require_admin),
):
    """重建所有向量索引(管理员操作)。

    Phase 2 Task 4：响应体交出的是四个真值，不是"打算写几条"。
    核对不过（`mismatch > 0`，或 `collection_count < 0` = collection 的条数根本
    读不出来）时 **503 + 同样的四个数**，而不是 200 + 一个漂亮的数字：
    "已索引 3524 条"而索引里一条都没有，在审计产品里是说谎。
    鉴权仍走既有 `require_admin` 依赖（本任务不扩鉴权面）。

    修复轮 1 / F-3：`status` 不再恒等于 `"ok"`。库里 0 条时这一轮**没建任何东西**，
    报 `status: "empty"`；条数读不出来（含 `repo is None` 的早退）报 `unverified`。
    四个数与 HTTP 状态码的判据都没动 —— 改的只是"这一轮算什么"这句话。
    """
    try:
        counts = await svc.sync_all_vectors()
        svc._invalidate_bm25_index()
        status = reindex_status(counts)
        if counts["mismatch"] > 0 or counts["collection_count"] < 0:
            unreadable = (
                "；collection 条数读不出来（-1 = 索引是坏的，不是空的）"
                if counts["collection_count"] < 0
                else ""
            )
            raise unavailable(
                "vector_store",
                f"索引重建未通过核对：打算写 {counts['requested']} 条，"
                f"存储收下 {counts['written']} 条，"
                f"collection 实际 {counts['collection_count']} 条，"
                f"对不上 {counts['mismatch']} 条{unreadable}。",
                details={**counts, "status": status},
            )
        if status == "empty":
            logger.warning(
                "重建索引：库里 0 条，没东西可建（status=empty，不等于验收通过）。"
                "若这是换机后的第一次重建，请先确认 knowledge_init 的播种真的发生过"
                "（KNOWN_GAPS N15 换机清单第①步）。"
            )
        return api_success(
            data={
                **counts,
                # 旧键保留为 `written` 的同义别名，免得既有脚本/curl 断在这一步。
                "indexed": counts["written"],
                "status": status,
            }
        )
    except AppError:
        raise
    except Exception as e:
        logger.error("重建索引失败: %s", e, exc_info=True)
        raise service_error("knowledge.reindex", "重建索引失败", {"error": str(e)})


@router.get("/init-status", summary="初始化状态检查")
async def init_status(
    session: AsyncSession = Depends(get_db),
    svc: KnowledgeService = Depends(get_knowledge_service),
):
    """检查知识库初始化状态。"""
    try:
        stats = await svc.get_stats(session)
        g = None
        graph_stats = {"entities": 0, "relations": 0}
        errors: list[str] = []
        try:
            from app.core.knowledge_graph import get_global_graph
            g = get_global_graph()
            graph_stats = g.stats()
        except AppError:
            raise
        except Exception as e:  # noqa: BLE001 - 兜底保留，但记账到 errors，不再 `pass`
            reason = f"{type(e).__name__}: {e}"
            logger.warning("知识图谱统计不可用，本轮按 0 上报（init-status.errors 已记账）: %s", reason)
            errors.append(f"graph_stats: {reason}")

        is_init = False
        try:
            initializer = getattr(svc, "_initializer", None)
            if initializer:
                is_init = initializer.is_initialized
        except AppError:
            raise
        except Exception as e:  # noqa: BLE001 - 兜底保留，但要说清楚读不到
            reason = f"{type(e).__name__}: {e}"
            logger.warning("知识库初始化器状态读不到，按未初始化上报: %s", reason)
            errors.append(f"initializer: {reason}")

        vector_detail = stats.get("vector_detail", {})
        last_vector_error = vector_detail.get("last_error") or getattr(
            svc, "_last_vector_error", None
        )
        if last_vector_error:
            # 索引死了必须在 errors 里点名，不能只让 vector_status 说 unavailable
            errors.append(f"vector: {last_vector_error}")

        payload = InitStatusResponse(
            initialized=is_init,
            total_items=int(stats.get("total_items", stats.get("total", 0)) or 0),
            categories={c.get("name", ""): c.get("count", 0) for c in stats.get("categories", []) if isinstance(c, dict)},
            vector_status=stats.get("vector_status", "unknown"),
            semantic_embedding=bool(stats.get("semantic_embedding", getattr(svc, "_is_semantic", False))),
            bm25_ready=svc._bm25_index.get("initialized", False),
            graph_stats=graph_stats,
            errors=errors,
            vector_detail=vector_detail,
        )
        return api_success(data=payload.model_dump())
    except AppError:
        raise
    except Exception as e:
        logger.error("获取初始化状态失败: %s", e, exc_info=True)
        raise service_error("knowledge.init_status", "获取状态失败", {"error": str(e)})
