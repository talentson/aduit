"""
增强版规则引擎服务
支持规则推理、优先级管理、冲突检测和智能应用
"""

import json
from typing import Dict, List, Optional, Any
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, field

from app.core.logger import logger
from app.services.audit_rules_database import audit_rules_database


@dataclass
class RuleCondition:
    """规则条件"""
    condition_id: str
    field: str
    operator: str  # eq, neq, contains, not_contains, gt, lt, gte, lte
    value: Any
    logical_operator: str = "AND"  # AND, OR
    
    def evaluate(self, data: Dict[str, Any]) -> bool:
        """评估条件"""
        if self.field not in data:
            return False
        
        actual_value = data[self.field]
        
        if self.operator == "eq":
            return actual_value == self.value
        elif self.operator == "neq":
            return actual_value != self.value
        elif self.operator == "contains":
            return str(self.value) in str(actual_value)
        elif self.operator == "not_contains":
            return str(self.value) not in str(actual_value)
        elif self.operator == "gt":
            return actual_value > self.value
        elif self.operator == "lt":
            return actual_value < self.value
        elif self.operator == "gte":
            return actual_value >= self.value
        elif self.operator == "lte":
            return actual_value <= self.value
        return False


@dataclass
class RuleAction:
    """规则动作"""
    action_id: str
    action_type: str  # alert, classify, recommend, block
    parameters: Dict[str, Any]
    
    def execute(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """执行动作"""
        if self.action_type == "classify":
            return {
                "action": "classify",
                "category": self.parameters.get("category"),
                "severity": self.parameters.get("severity")
            }
        elif self.action_type == "alert":
            return {
                "action": "alert",
                "message": self.parameters.get("message"),
                "level": self.parameters.get("level", "warning")
            }
        elif self.action_type == "recommend":
            return {
                "action": "recommend",
                "recommendations": self.parameters.get("recommendations", [])
            }
        elif self.action_type == "block":
            return {
                "action": "block",
                "reason": self.parameters.get("reason")
            }
        return {}


@dataclass
class Rule:
    """规则"""
    rule_id: str
    name: str
    category: str
    sub_category: str
    description: str
    severity: str
    priority: int = 0  # 优先级，数值越高优先级越高
    conditions: List[RuleCondition] = field(default_factory=list)
    actions: List[RuleAction] = field(default_factory=list)
    regulation_basis: List[str] = field(default_factory=list)
    handling: str = ""
    keywords: List[str] = field(default_factory=list)
    status: str = "active"  # active, inactive, deprecated
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "rule_id": self.rule_id,
            "name": self.name,
            "category": self.category,
            "sub_category": self.sub_category,
            "description": self.description,
            "severity": self.severity,
            "priority": self.priority,
            "conditions": [
                {
                    "condition_id": c.condition_id,
                    "field": c.field,
                    "operator": c.operator,
                    "value": c.value,
                    "logical_operator": c.logical_operator
                }
                for c in self.conditions
            ],
            "actions": [
                {
                    "action_id": a.action_id,
                    "action_type": a.action_type,
                    "parameters": a.parameters
                }
                for a in self.actions
            ],
            "regulation_basis": self.regulation_basis,
            "handling": self.handling,
            "keywords": self.keywords,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat()
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Rule":
        """从字典创建"""
        conditions = []
        for cond_data in data.get("conditions", []):
            condition = RuleCondition(
                condition_id=cond_data["condition_id"],
                field=cond_data["field"],
                operator=cond_data["operator"],
                value=cond_data["value"],
                logical_operator=cond_data.get("logical_operator", "AND")
            )
            conditions.append(condition)
        
        actions = []
        for action_data in data.get("actions", []):
            action = RuleAction(
                action_id=action_data["action_id"],
                action_type=action_data["action_type"],
                parameters=action_data["parameters"]
            )
            actions.append(action)
        
        return cls(
            rule_id=data["rule_id"],
            name=data["name"],
            category=data["category"],
            sub_category=data.get("sub_category", ""),
            description=data["description"],
            severity=data["severity"],
            priority=data.get("priority", 0),
            conditions=conditions,
            actions=actions,
            regulation_basis=data.get("regulation_basis", []),
            handling=data.get("handling", ""),
            keywords=data.get("keywords", []),
            status=data.get("status", "active"),
            created_at=datetime.fromisoformat(data.get("created_at")) if data.get("created_at") else datetime.now(),
            updated_at=datetime.fromisoformat(data.get("updated_at")) if data.get("updated_at") else datetime.now()
        )
    
    def evaluate(self, data: Dict[str, Any]) -> bool:
        """评估规则"""
        if self.status != "active":
            return False
        
        if not self.conditions:
            return True
        
        result = True
        for i, condition in enumerate(self.conditions):
            if i == 0:
                result = condition.evaluate(data)
            else:
                if condition.logical_operator == "AND":
                    result = result and condition.evaluate(data)
                else:  # OR
                    result = result or condition.evaluate(data)
        
        return result
    
    def execute(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """执行规则动作"""
        results = []
        for action in self.actions:
            result = action.execute(data)
            if result:
                results.append(result)
        return results


class RuleEngine:
    """规则引擎 (支持懒加载)"""
    
    def __init__(self, lazy_load: bool = True):
        self.rules: Dict[str, Rule] = {}
        self.category_index: Dict[str, List[str]] = {}
        self.priority_index: Dict[int, List[str]] = {}
        self.data_path = Path("app/data/rules_engine.json")
        self._loaded = False
        self._lazy_load = lazy_load
        if not lazy_load:
            self._initialize()
    
    def _initialize(self):
        if self._loaded:
            return
        self._loaded = True
        self._load_rules()
        self._initialize_from_audit_rules()
    
    def _ensure_loaded(self):
        if self._lazy_load and not self._loaded:
            self._initialize()
    
    def _load_rules(self):
        """加载规则"""
        try:
            if self.data_path.exists():
                with open(self.data_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for rule_data in data.get("rules", []):
                        rule = Rule.from_dict(rule_data)
                        self.rules[rule.rule_id] = rule
                        self._add_to_indexes(rule)
                logger.info(f"加载规则引擎数据成功: {len(self.rules)} 条规则")
        except Exception as e:
            logger.warning(f"加载规则引擎数据失败: {e}")
    
    def _save_rules(self):
        """保存规则"""
        try:
            data = {
                "rules": [rule.to_dict() for rule in self.rules.values()],
                "updated_at": datetime.now().isoformat()
            }
            with open(self.data_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            logger.info("保存规则引擎数据成功")
        except Exception as e:
            logger.error(f"保存规则引擎数据失败: {e}")
    
    def _add_to_indexes(self, rule: Rule):
        """添加到索引"""
        # 类别索引
        if rule.category not in self.category_index:
            self.category_index[rule.category] = []
        if rule.rule_id not in self.category_index[rule.category]:
            self.category_index[rule.category].append(rule.rule_id)
        
        # 优先级索引
        if rule.priority not in self.priority_index:
            self.priority_index[rule.priority] = []
        if rule.rule_id not in self.priority_index[rule.priority]:
            self.priority_index[rule.priority].append(rule.rule_id)
    
    def _remove_from_indexes(self, rule_id: str):
        """从索引中移除"""
        rule = self.rules.get(rule_id)
        if rule:
            # 从类别索引中移除
            if rule.category in self.category_index:
                if rule_id in self.category_index[rule.category]:
                    self.category_index[rule.category].remove(rule_id)
            
            # 从优先级索引中移除
            if rule.priority in self.priority_index:
                if rule_id in self.priority_index[rule.priority]:
                    self.priority_index[rule.priority].remove(rule_id)
    
    def _initialize_from_audit_rules(self):
        """从审计规则数据库初始化规则"""
        audit_rules = audit_rules_database.get_all_rules()
        for audit_rule in audit_rules:
            rule_id = audit_rule["id"]
            if rule_id not in self.rules:
                # 创建规则条件
                conditions = []
                for keyword in audit_rule.get("keywords", []):
                    condition = RuleCondition(
                        condition_id=f"cond_{rule_id}_{len(conditions)}",
                        field="description",
                        operator="contains",
                        value=keyword
                    )
                    conditions.append(condition)
                
                # 创建规则动作
                actions = [
                    RuleAction(
                        action_id=f"action_{rule_id}_1",
                        action_type="classify",
                        parameters={
                            "category": audit_rule["category"],
                            "severity": audit_rule["severity"]
                        }
                    ),
                    RuleAction(
                        action_id=f"action_{rule_id}_2",
                        action_type="recommend",
                        parameters={
                            "recommendations": [audit_rule["handling"]]
                        }
                    )
                ]
                
                # 创建规则
                rule = Rule(
                    rule_id=rule_id,
                    name=audit_rule["name"],
                    category=audit_rule["category"],
                    sub_category=audit_rule.get("sub_category", ""),
                    description=audit_rule["description"],
                    severity=audit_rule["severity"],
                    priority=5 if audit_rule["severity"] == "重大" else 3 if audit_rule["severity"] == "重要" else 1,
                    conditions=conditions,
                    actions=actions,
                    regulation_basis=audit_rule.get("regulation_basis", []),
                    handling=audit_rule.get("handling", ""),
                    keywords=audit_rule.get("keywords", []),
                    status="active"
                )
                
                self.rules[rule_id] = rule
                self._add_to_indexes(rule)
        
        if audit_rules:
            self._save_rules()
            logger.info(f"从审计规则数据库初始化规则成功: {len(audit_rules)} 条规则")
    
    def add_rule(self, rule: Rule) -> Rule:
        """添加规则"""
        self.rules[rule.rule_id] = rule
        self._add_to_indexes(rule)
        self._save_rules()
        logger.info(f"添加规则成功: {rule.rule_id}")
        return rule
    
    def update_rule(self, rule_id: str, **kwargs) -> Optional[Rule]:
        """更新规则"""
        rule = self.rules.get(rule_id)
        if not rule:
            return None
        
        # 更新规则属性
        for key, value in kwargs.items():
            if hasattr(rule, key):
                setattr(rule, key, value)
        
        rule.updated_at = datetime.now()
        self._remove_from_indexes(rule_id)
        self._add_to_indexes(rule)
        self._save_rules()
        logger.info(f"更新规则成功: {rule_id}")
        return rule
    
    def delete_rule(self, rule_id: str) -> bool:
        """删除规则"""
        if rule_id not in self.rules:
            return False
        
        self._remove_from_indexes(rule_id)
        del self.rules[rule_id]
        self._save_rules()
        logger.info(f"删除规则成功: {rule_id}")
        return True
    
    def get_rule(self, rule_id: str) -> Optional[Rule]:
        """获取规则"""
        self._ensure_loaded()
        return self.rules.get(rule_id)
    
    def get_rules_by_category(self, category: str) -> List[Rule]:
        """根据类别获取规则"""
        self._ensure_loaded()
        rules = []
        for rule_id in self.category_index.get(category, []):
            rule = self.rules.get(rule_id)
            if rule:
                rules.append(rule)
        return rules
    
    def get_all_rules(self) -> List[Rule]:
        """获取所有规则"""
        self._ensure_loaded()
        return list(self.rules.values())
    
    def evaluate_rules(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """评估规则"""
        self._ensure_loaded()
        results = []
        
        # 按优先级排序规则
        sorted_priorities = sorted(self.priority_index.keys(), reverse=True)
        
        for priority in sorted_priorities:
            for rule_id in self.priority_index.get(priority, []):
                rule = self.rules.get(rule_id)
                if rule and rule.evaluate(data):
                    action_results = rule.execute(data)
                    for action_result in action_results:
                        results.append({
                            "rule_id": rule_id,
                            "rule_name": rule.name,
                            "severity": rule.severity,
                            "priority": rule.priority,
                            "action_result": action_result
                        })
        
        return results
    
    def detect_conflicts(self) -> List[Dict[str, Any]]:
        """检测规则冲突"""
        conflicts = []
        
        # 检查同一类别下的规则冲突
        for category, rule_ids in self.category_index.items():
            rules = [self.rules[rid] for rid in rule_ids if rid in self.rules]
            
            # 检查规则之间的冲突
            for i in range(len(rules)):
                for j in range(i + 1, len(rules)):
                    rule1 = rules[i]
                    rule2 = rules[j]
                    
                    # 检查是否存在相同的条件但不同的动作
                    if self._has_conflicting_conditions(rule1, rule2) and \
                       self._has_conflicting_actions(rule1, rule2):
                        conflicts.append({
                            "rule1": rule1.to_dict(),
                            "rule2": rule2.to_dict(),
                            "conflict_type": "条件冲突",
                            "description": "两条规则具有相似的条件但执行不同的动作"
                        })
        
        return conflicts
    
    def _has_conflicting_conditions(self, rule1: Rule, rule2: Rule) -> bool:
        """检查规则条件是否冲突"""
        # 简单检查：是否有相同的关键词
        keywords1 = set(rule1.keywords)
        keywords2 = set(rule2.keywords)
        return len(keywords1.intersection(keywords2)) > 0
    
    def _has_conflicting_actions(self, rule1: Rule, rule2: Rule) -> bool:
        """检查规则动作是否冲突"""
        # 检查是否有不同的分类或严重程度
        for action1 in rule1.actions:
            for action2 in rule2.actions:
                if action1.action_type == "classify" and action2.action_type == "classify":
                    cat1 = action1.parameters.get("category")
                    cat2 = action2.parameters.get("category")
                    sev1 = action1.parameters.get("severity")
                    sev2 = action2.parameters.get("severity")
                    if cat1 != cat2 or sev1 != sev2:
                        return True
        return False
    
    def optimize_rules(self) -> List[Dict[str, Any]]:
        """优化规则"""
        optimizations = []
        
        # 合并相似规则
        for category, rule_ids in self.category_index.items():
            rules = [self.rules[rid] for rid in rule_ids if rid in self.rules]
            
            # 按关键词分组
            keyword_groups = {}
            for rule in rules:
                key = tuple(sorted(rule.keywords))
                if key not in keyword_groups:
                    keyword_groups[key] = []
                keyword_groups[key].append(rule)
            
            # 合并相同关键词的规则
            for keyword_set, group_rules in keyword_groups.items():
                if len(group_rules) > 1:
                    # 选择优先级最高的规则作为基础
                    base_rule = max(group_rules, key=lambda r: r.priority)
                    
                    # 合并其他规则的动作
                    for rule in group_rules:
                        if rule.rule_id != base_rule.rule_id:
                            # 合并动作
                            for action in rule.actions:
                                if not any(a.action_type == action.action_type for a in base_rule.actions):
                                    base_rule.actions.append(action)
                            
                            # 标记为已合并
                            optimizations.append({
                                "type": "合并规则",
                                "base_rule": base_rule.rule_id,
                                "merged_rule": rule.rule_id,
                                "description": f"将规则 {rule.rule_id} 合并到规则 {base_rule.rule_id}"
                            })
                            
                            # 删除被合并的规则
                            self.delete_rule(rule.rule_id)
        
        return optimizations


# 全局实例
rule_engine = RuleEngine()