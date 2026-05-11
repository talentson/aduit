"""
Optimized Rule Engine with Lazy and Incremental Loading
Supports priority-based loading, category-based caching, and lazy initialization
"""

import json
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from datetime import datetime
from dataclasses import dataclass, field

from app.core.logger import logger


@dataclass
class RuleCondition:
    """规则条件"""
    condition_id: str
    field: str
    operator: str
    value: Any
    logical_operator: str = "AND"

    def evaluate(self, data: Dict[str, Any]) -> bool:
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
    action_type: str
    parameters: Dict[str, Any]

    def execute(self, data: Dict[str, Any]) -> Dict[str, Any]:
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
    priority: int = 0
    conditions: List[RuleCondition] = field(default_factory=list)
    actions: List[RuleAction] = field(default_factory=list)
    regulation_basis: List[str] = field(default_factory=list)
    handling: str = ""
    keywords: List[str] = field(default_factory=list)
    status: str = "active"

    def evaluate(self, data: Dict[str, Any]) -> bool:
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
                else:
                    result = result or condition.evaluate(data)
        return result

    def execute(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        results = []
        for action in self.actions:
            result = action.execute(data)
            if result:
                results.append(result)
        return results


class OptimizedRuleEngine:
    """Optimized Rule Engine with lazy and incremental loading"""

    PRIORITY_MAP = {
        "重大": 5,
        "重要": 3,
        "一般": 1,
    }

    def __init__(self, lazy_load: bool = True):
        self.rules: Dict[str, Rule] = {}
        self.category_index: Dict[str, List[str]] = {}
        self.priority_index: Dict[int, List[str]] = {}
        self.data_path = Path("app/data/rules_engine.json")
        self._loaded = False
        self._lock = threading.RLock()
        self._lazy_load = lazy_load
        self._init_time = 0.0
        self._rules_count = 0

        if not lazy_load:
            self._initialize()

    def _initialize(self):
        """Full initialization - only called when needed"""
        if self._loaded:
            return
        start = time.time()
        with self._lock:
            if self._loaded:
                return
            self._load_rules()
            self._load_audit_rules_incremental()
            self._loaded = True
            self._init_time = time.time() - start
            logger.info(f"OptimizedRuleEngine fully initialized in {self._init_time:.3f}s with {len(self.rules)} rules")

    def _ensure_loaded(self):
        """Ensure rules are loaded (lazy loading trigger)"""
        if not self._loaded:
            self._initialize()

    def _load_rules(self):
        """Load rules from JSON file"""
        try:
            if self.data_path.exists():
                with open(self.data_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for rule_data in data.get("rules", []):
                        rule = self._rule_from_dict(rule_data)
                        self.rules[rule.rule_id] = rule
                        self._add_to_indexes(rule)
                logger.info(f"Loaded {len(self.rules)} rules from rules_engine.json")
        except Exception as e:
            logger.warning(f"Failed to load rules_engine.json: {e}")

    def _load_audit_rules_incremental(self):
        """Load audit rules incrementally by priority"""
        try:
            audit_rules = self._load_audit_rules_from_db()
            high_priority_rules = []
            low_priority_rules = []

            for audit_rule in audit_rules:
                rule_id = audit_rule["id"]
                if rule_id not in self.rules:
                    severity = audit_rule.get("severity", "一般")
                    if severity in ("重大", "重要"):
                        high_priority_rules.append(audit_rule)
                    else:
                        low_priority_rules.append(audit_rule)

            for audit_rule in high_priority_rules:
                self._create_rule_from_audit(audit_rule)

            self._rules_count = len(self.rules)

            if low_priority_rules:
                import threading
                def load_low_priority():
                    for audit_rule in low_priority_rules:
                        self._create_rule_from_audit(audit_rule)
                    self._save_rules()
                    logger.info(f"Background loaded {len(low_priority_rules)} low priority rules")
                thread = threading.Thread(target=load_low_priority, daemon=True)
                thread.start()
                logger.info(f"Started background loading of {len(low_priority_rules)} low priority rules")
            else:
                self._save_rules()

            logger.info(f"Loaded {len(high_priority_rules)} high priority rules immediately, "
                       f"{len(low_priority_rules)} rules loading in background")
        except Exception as e:
            logger.warning(f"Failed to load audit rules: {e}")

    def _load_audit_rules_from_db(self) -> List[Dict[str, Any]]:
        """Load audit rules from database (lazy import)"""
        try:
            from app.services.audit_rules_database import audit_rules_database
            return audit_rules_database.get_all_rules()
        except Exception as e:
            logger.warning(f"Failed to load audit rules database: {e}")
            return []

    def _create_rule_from_audit(self, audit_rule: Dict[str, Any]):
        """Create rule from audit rule data"""
        rule_id = audit_rule["id"]
        conditions = []
        for keyword in audit_rule.get("keywords", []):
            condition = RuleCondition(
                condition_id=f"cond_{rule_id}_{len(conditions)}",
                field="description",
                operator="contains",
                value=keyword
            )
            conditions.append(condition)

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

        rule = Rule(
            rule_id=rule_id,
            name=audit_rule["name"],
            category=audit_rule["category"],
            sub_category=audit_rule.get("sub_category", ""),
            description=audit_rule["description"],
            severity=audit_rule["severity"],
            priority=self.PRIORITY_MAP.get(audit_rule["severity"], 1),
            conditions=conditions,
            actions=actions,
            regulation_basis=audit_rule.get("regulation_basis", []),
            handling=audit_rule.get("handling", ""),
            keywords=audit_rule.get("keywords", []),
            status="active"
        )

        self.rules[rule_id] = rule
        self._add_to_indexes(rule)

    def _rule_from_dict(self, data: Dict[str, Any]) -> Rule:
        """Create rule from dictionary"""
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

        return Rule(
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
            status=data.get("status", "active")
        )

    def _add_to_indexes(self, rule: Rule):
        if rule.category not in self.category_index:
            self.category_index[rule.category] = []
        if rule.rule_id not in self.category_index[rule.category]:
            self.category_index[rule.category].append(rule.rule_id)

        if rule.priority not in self.priority_index:
            self.priority_index[rule.priority] = []
        if rule.rule_id not in self.priority_index[rule.priority]:
            self.priority_index[rule.priority].append(rule.rule_id)

    def _save_rules(self):
        try:
            data = {
                "rules": [self._rule_to_dict(rule) for rule in self.rules.values()],
                "updated_at": datetime.now().isoformat()
            }
            with open(self.data_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"Failed to save rules: {e}")

    def _rule_to_dict(self, rule: Rule) -> Dict[str, Any]:
        return {
            "rule_id": rule.rule_id,
            "name": rule.name,
            "category": rule.category,
            "sub_category": rule.sub_category,
            "description": rule.description,
            "severity": rule.severity,
            "priority": rule.priority,
            "conditions": [
                {
                    "condition_id": c.condition_id,
                    "field": c.field,
                    "operator": c.operator,
                    "value": c.value,
                    "logical_operator": c.logical_operator
                }
                for c in rule.conditions
            ],
            "actions": [
                {
                    "action_id": a.action_id,
                    "action_type": a.action_type,
                    "parameters": a.parameters
                }
                for a in rule.actions
            ],
            "regulation_basis": rule.regulation_basis,
            "handling": rule.handling,
            "keywords": rule.keywords,
            "status": rule.status,
        }

    def evaluate_rules(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Evaluate rules with lazy loading"""
        self._ensure_loaded()
        results = []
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

    def get_rules_by_category(self, category: str) -> List[Rule]:
        """Get rules by category with lazy loading"""
        self._ensure_loaded()
        rules = []
        for rule_id in self.category_index.get(category, []):
            rule = self.rules.get(rule_id)
            if rule:
                rules.append(rule)
        return rules

    def get_all_rules(self) -> List[Rule]:
        """Get all rules with lazy loading"""
        self._ensure_loaded()
        return list(self.rules.values())

    def get_rule(self, rule_id: str) -> Optional[Rule]:
        """Get single rule with lazy loading"""
        self._ensure_loaded()
        return self.rules.get(rule_id)

    def get_status(self) -> Dict[str, Any]:
        """Get engine status"""
        return {
            "loaded": self._loaded,
            "rules_count": len(self.rules),
            "categories": list(self.category_index.keys()),
            "init_time": self._init_time,
            "lazy_load_enabled": self._lazy_load,
        }


optimized_rule_engine = OptimizedRuleEngine(lazy_load=True)
