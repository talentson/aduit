"""
审计规则API
支持规则查询、匹配、管理

优化版本:
- 统一使用OptimizedAuditRulesDatabase
- 添加性能监控端点
- 添加缓存管理端点
- 增强错误处理
"""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core.logger import logger

from app.api.deps import get_current_active_user

router = APIRouter(prefix="/api/v1/audit-rules", tags=["审计规则"],

    dependencies=[Depends(get_current_active_user)]

)


def get_audit_rules_db():
    """获取审计规则数据库实例（统一入口）"""
    try:
        from app.services.optimized_audit_rules_db import optimized_audit_rules_database
        return optimized_audit_rules_database
    except ImportError:
        from app.services.enhanced_audit_rules import enhanced_audit_rules_manager
        return enhanced_audit_rules_manager


class RuleMatchRequest(BaseModel):
    text: str
    category: Optional[str] = None
    top_k: int = 10


class RuleMatchResponse(BaseModel):
    matches: List[Dict[str, Any]]
    total: int
    text_preview: str


class RuleSearchRequest(BaseModel):
    keyword: str = ""
    category: str = ""
    severity: str = ""
    limit: int = 100


@router.get("/")
async def get_rules(category: Optional[str] = None):
    """获取审计规则列表"""
    try:
        db = get_audit_rules_db()

        if category:
            rules = db.get_rules_by_category(category)
        else:
            rules = list(db.rules.values()) if hasattr(db, 'rules') else []

        return {
            "success": True,
            "rules": [r.to_dict() if hasattr(r, 'to_dict') else r for r in rules if getattr(r, 'is_active', True)],
            "total": len(rules),
        }
    except Exception as e:
        logger.error(f"获取规则失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/categories")
async def get_categories():
    """获取规则分类"""
    try:
        db = get_audit_rules_db()
        categories = db.get_all_categories()
        return {
            "success": True,
            "categories": categories,
        }
    except Exception as e:
        logger.error(f"获取分类失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/match", response_model=RuleMatchResponse)
async def match_rules(request: RuleMatchRequest):
    """匹配审计规则"""
    try:
        db = get_audit_rules_db()

        results = db.match_rules(
            text=request.text,
            category=request.category,
            top_k=request.top_k,
        )

        return RuleMatchResponse(
            matches=[
                {
                    "rule_id": r.rule.id,
                    "name": r.rule.name,
                    "category": r.rule.category,
                    "severity": r.rule.severity,
                    "description": r.rule.description,
                    "match_score": r.match_score,
                    "matched_keywords": r.matched_keywords,
                    "matched_patterns": getattr(r, 'matched_patterns', []),
                    "regulation_basis": r.rule.regulation_basis,
                    "handling_suggestion": r.rule.handling_suggestion,
                }
                for r in results
            ],
            total=len(results),
            text_preview=request.text[:200],
        )
    except Exception as e:
        logger.error(f"规则匹配失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/search")
async def search_rules(request: RuleSearchRequest):
    """搜索规则"""
    try:
        db = get_audit_rules_db()

        if hasattr(db, 'search_rules'):
            rules = db.search_rules(
                keyword=request.keyword,
                category=request.category,
                severity=request.severity,
                limit=request.limit,
            )
        else:
            rules = db.get_rules_by_category(request.category) if request.category else []

        return {
            "success": True,
            "rules": [r.to_dict() if hasattr(r, 'to_dict') else r for r in rules],
            "total": len(rules),
        }
    except Exception as e:
        logger.error(f"搜索规则失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/rule/{rule_id}")
async def get_rule(rule_id: str):
    """根据ID获取规则"""
    try:
        db = get_audit_rules_db()
        rule = db.get_rule_by_id(rule_id)

        if not rule:
            raise HTTPException(status_code=404, detail=f"规则 {rule_id} 不存在")

        return {
            "success": True,
            "rule": rule.to_dict() if hasattr(rule, 'to_dict') else rule,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取规则失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/stats")
async def get_rules_stats():
    """获取规则统计"""
    try:
        db = get_audit_rules_db()
        return {
            "success": True,
            "stats": db.get_stats(),
        }
    except Exception as e:
        logger.error(f"获取统计失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/conflicts")
async def detect_conflicts():
    """检测规则冲突"""
    try:
        db = get_audit_rules_db()
        conflicts = db.detect_conflicts()
        return {
            "success": True,
            "conflicts": [
                {"rule1": c[0], "rule2": c[1], "reason": c[2]}
                for c in conflicts
            ],
            "total": len(conflicts),
        }
    except Exception as e:
        logger.error(f"冲突检测失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/cache/clear")
async def clear_cache():
    """清空缓存"""
    try:
        db = get_audit_rules_db()
        if hasattr(db, 'clear_cache'):
            db.clear_cache()
        return {
            "success": True,
            "message": "缓存已清空",
        }
    except Exception as e:
        logger.error(f"清空缓存失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/reload")
async def reload_rules():
    """重新加载规则"""
    try:
        db = get_audit_rules_db()
        if hasattr(db, 'reload_rules'):
            success = db.reload_rules()
            return {
                "success": success,
                "message": "规则重新加载完成" if success else "规则重新加载失败",
            }
        return {
            "success": False,
            "message": "当前数据库不支持热重载",
        }
    except Exception as e:
        logger.error(f"重新加载规则失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/performance")
async def get_performance():
    """获取性能统计"""
    try:
        db = get_audit_rules_db()
        stats = db.get_stats()
        return {
            "success": True,
            "performance": stats.get("performance", {}),
            "cache_size": stats.get("cache_size", 0),
        }
    except Exception as e:
        logger.error(f"获取性能统计失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
