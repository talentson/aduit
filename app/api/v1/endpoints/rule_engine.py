"""
规则引擎API
"""

from typing import List, Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Query

from app.services.rule_engine import rule_engine, Rule, RuleCondition, RuleAction

router = APIRouter(prefix="/rule-engine", tags=["rule_engine"])


@router.get("/rules", response_model=List[Dict[str, Any]])
def get_rules(category: Optional[str] = None):
    """
    获取规则列表
    """
    try:
        if category:
            rules = rule_engine.get_rules_by_category(category)
        else:
            rules = rule_engine.get_all_rules()
        return [rule.to_dict() for rule in rules]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取规则失败: {str(e)}")


@router.get("/rules/{rule_id}", response_model=Dict[str, Any])
def get_rule(rule_id: str):
    """
    获取指定规则
    """
    try:
        rule = rule_engine.get_rule(rule_id)
        if not rule:
            raise HTTPException(status_code=404, detail="规则不存在")
        return rule.to_dict()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取规则失败: {str(e)}")


@router.post("/rules", response_model=Dict[str, Any])
def create_rule(rule_data: Dict[str, Any]):
    """
    创建规则
    """
    try:
        rule = Rule.from_dict(rule_data)
        created_rule = rule_engine.add_rule(rule)
        return created_rule.to_dict()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"创建规则失败: {str(e)}")


@router.put("/rules/{rule_id}", response_model=Dict[str, Any])
def update_rule(rule_id: str, rule_data: Dict[str, Any]):
    """
    更新规则
    """
    try:
        # 移除规则ID，避免更新
        rule_data.pop("rule_id", None)
        updated_rule = rule_engine.update_rule(rule_id, **rule_data)
        if not updated_rule:
            raise HTTPException(status_code=404, detail="规则不存在")
        return updated_rule.to_dict()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"更新规则失败: {str(e)}")


@router.delete("/rules/{rule_id}")
def delete_rule(rule_id: str):
    """
    删除规则
    """
    try:
        success = rule_engine.delete_rule(rule_id)
        if not success:
            raise HTTPException(status_code=404, detail="规则不存在")
        return {"message": "规则删除成功"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"删除规则失败: {str(e)}")


@router.post("/evaluate", response_model=List[Dict[str, Any]])
def evaluate_rules(data: Dict[str, Any]):
    """
    评估规则
    """
    try:
        results = rule_engine.evaluate_rules(data)
        return results
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"评估规则失败: {str(e)}")


@router.get("/conflicts", response_model=List[Dict[str, Any]])
def detect_conflicts():
    """
    检测规则冲突
    """
    try:
        conflicts = rule_engine.detect_conflicts()
        return conflicts
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"检测规则冲突失败: {str(e)}")


@router.post("/optimize", response_model=List[Dict[str, Any]])
def optimize_rules():
    """
    优化规则
    """
    try:
        optimizations = rule_engine.optimize_rules()
        return optimizations
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"优化规则失败: {str(e)}")
