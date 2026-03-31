import json
import os
from pathlib import Path
from typing import Dict, List, Any

from app.modules.core.config import config
from app.modules.core.logger import logger


class AuditRulesDatabase:
    """审计规则数据库"""

    def __init__(self):
        self.rules_path = config.AUDIT_RULES_PATH
        self.rules = []
        self._load_rules()

    def _load_rules(self):
        """加载审计规则"""
        try:
            if self.rules_path.exists():
                with open(self.rules_path, 'r', encoding='utf-8') as f:
                    self.rules = json.load(f)
                logger.info(f"加载审计规则成功，共 {len(self.rules)} 条规则")
            else:
                # 如果规则文件不存在，使用默认规则
                self.rules = self._get_default_rules()
                self._save_rules()
                logger.info(f"创建默认审计规则，共 {len(self.rules)} 条规则")
        except Exception as e:
            logger.error(f"加载审计规则失败: {e}")
            self.rules = self._get_default_rules()

    def _save_rules(self):
        """保存审计规则"""
        try:
            # 确保目录存在
            self.rules_path.parent.mkdir(exist_ok=True)
            
            with open(self.rules_path, 'w', encoding='utf-8') as f:
                json.dump(self.rules, f, ensure_ascii=False, indent=2)
            logger.info(f"保存审计规则成功，共 {len(self.rules)} 条规则")
        except Exception as e:
            logger.error(f"保存审计规则失败: {e}")

    def _get_default_rules(self) -> List[Dict[str, Any]]:
        """获取默认审计规则"""
        return [
            {
                "id": "rule_001",
                "name": "大额交易检测",
                "description": "检测超过阈值的大额交易",
                "threshold": 100000,
                "severity": "high",
                "category": "financial",
                "enabled": True
            },
            {
                "id": "rule_002",
                "name": "异常交易模式检测",
                "description": "检测异常的交易模式",
                "pattern": "repeated_transactions",
                "severity": "medium",
                "category": "financial",
                "enabled": True
            },
            {
                "id": "rule_003",
                "name": "合规性检查",
                "description": "检查交易是否符合合规要求",
                "regulations": ["anti_money_laundering", "tax_compliance"],
                "severity": "high",
                "category": "compliance",
                "enabled": True
            },
            {
                "id": "rule_004",
                "name": "风险评估",
                "description": "评估交易风险等级",
                "risk_factors": ["transaction_amount", "frequency", "counterparty"],
                "severity": "medium",
                "category": "risk",
                "enabled": True
            },
            {
                "id": "rule_005",
                "name": "内部控制检查",
                "description": "检查内部控制措施是否有效",
                "controls": ["approval_process", "segregation_of_duties"],
                "severity": "low",
                "category": "internal_control",
                "enabled": True
            }
        ]

    def get_all_rules(self) -> List[Dict[str, Any]]:
        """获取所有审计规则"""
        return self.rules

    def get_rule_by_id(self, rule_id: str) -> Dict[str, Any]:
        """根据ID获取审计规则"""
        for rule in self.rules:
            if rule.get("id") == rule_id:
                return rule
        return None

    def get_rules_by_category(self, category: str) -> List[Dict[str, Any]]:
        """根据类别获取审计规则"""
        return [rule for rule in self.rules if rule.get("category") == category]

    def get_enabled_rules(self) -> List[Dict[str, Any]]:
        """获取启用的审计规则"""
        return [rule for rule in self.rules if rule.get("enabled", True)]

    def add_rule(self, rule: Dict[str, Any]) -> bool:
        """添加审计规则"""
        try:
            # 生成规则ID
            if "id" not in rule:
                rule["id"] = f"rule_{len(self.rules) + 1:03d}"
            
            # 验证规则结构
            required_fields = ["name", "description", "severity", "category"]
            for field in required_fields:
                if field not in rule:
                    logger.error(f"规则缺少必要字段: {field}")
                    return False
            
            self.rules.append(rule)
            self._save_rules()
            logger.info(f"添加审计规则成功: {rule['name']}")
            return True
        except Exception as e:
            logger.error(f"添加审计规则失败: {e}")
            return False

    def update_rule(self, rule_id: str, updates: Dict[str, Any]) -> bool:
        """更新审计规则"""
        try:
            for i, rule in enumerate(self.rules):
                if rule.get("id") == rule_id:
                    self.rules[i].update(updates)
                    self._save_rules()
                    logger.info(f"更新审计规则成功: {rule_id}")
                    return True
            logger.error(f"审计规则不存在: {rule_id}")
            return False
        except Exception as e:
            logger.error(f"更新审计规则失败: {e}")
            return False

    def delete_rule(self, rule_id: str) -> bool:
        """删除审计规则"""
        try:
            self.rules = [rule for rule in self.rules if rule.get("id") != rule_id]
            self._save_rules()
            logger.info(f"删除审计规则成功: {rule_id}")
            return True
        except Exception as e:
            logger.error(f"删除审计规则失败: {e}")
            return False

    def enable_rule(self, rule_id: str) -> bool:
        """启用审计规则"""
        return self.update_rule(rule_id, {"enabled": True})

    def disable_rule(self, rule_id: str) -> bool:
        """禁用审计规则"""
        return self.update_rule(rule_id, {"enabled": False})

    def get_rule_count(self) -> int:
        """获取规则数量"""
        return len(self.rules)

    def get_rule_count_by_category(self) -> Dict[str, int]:
        """按类别获取规则数量"""
        category_count = {}
        for rule in self.rules:
            category = rule.get("category", "uncategorized")
            category_count[category] = category_count.get(category, 0) + 1
        return category_count

    def get_rule_count_by_severity(self) -> Dict[str, int]:
        """按严重程度获取规则数量"""
        severity_count = {}
        for rule in self.rules:
            severity = rule.get("severity", "low")
            severity_count[severity] = severity_count.get(severity, 0) + 1
        return severity_count


# 全局审计规则数据库实例
audit_rules_database = AuditRulesDatabase()
