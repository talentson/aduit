"""
增强审计规则管理器
支持动态加载、优先级管理、冲突检测、版本控制
"""

import json
import os
import re
from typing import Any, Dict, List, Optional, Set, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from app.core.logger import logger


@dataclass
class AuditRule:
    """审计规则"""

    id: str
    name: str
    category: str
    sub_category: str = ""
    description: str = ""
    keywords: List[str] = field(default_factory=list)
    patterns: List[str] = field(default_factory=list)
    severity: str = "一般"
    priority: int = 0
    regulation_basis: List[str] = field(default_factory=list)
    handling_suggestion: str = ""
    is_active: bool = True
    version: str = "1.0"
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "sub_category": self.sub_category,
            "description": self.description,
            "keywords": self.keywords,
            "patterns": self.patterns,
            "severity": self.severity,
            "priority": self.priority,
            "regulation_basis": self.regulation_basis,
            "handling_suggestion": self.handling_suggestion,
            "is_active": self.is_active,
            "version": self.version,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AuditRule":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


@dataclass
class RuleMatchResult:
    """规则匹配结果"""

    rule: AuditRule
    match_score: float
    matched_keywords: List[str]
    matched_patterns: List[str]
    context: str = ""


class EnhancedAuditRulesManager:
    """增强审计规则管理器"""

    def __init__(self, rules_dir: str = "app/data/audit_rules"):
        self.rules_dir = Path(rules_dir)
        self.rules: Dict[str, AuditRule] = {}
        self.category_index: Dict[str, Set[str]] = {}
        self.keyword_index: Dict[str, Set[str]] = {}
        self.pattern_cache: Dict[str, re.Pattern] = {}
        self._load_rules()

    def _load_rules(self) -> None:
        """加载所有规则"""
        self._load_default_rules()

        if self.rules_dir.exists():
            for rule_file in self.rules_dir.glob("*.json"):
                try:
                    self._load_rules_from_file(str(rule_file))
                except Exception as e:
                    logger.warning(f"加载规则文件失败 {rule_file}: {e}")

        logger.info(f"审计规则加载完成: {len(self.rules)} 条规则")

    def _load_default_rules(self) -> None:
        """加载默认规则"""
        default_rules = self._get_default_rules()
        for rule_data in default_rules:
            rule = AuditRule.from_dict(rule_data)
            self._add_rule(rule)

    def _load_rules_from_file(self, file_path: str) -> None:
        """从文件加载规则"""
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        rules_data = data if isinstance(data, list) else data.get("rules", [])
        for rule_data in rules_data:
            rule = AuditRule.from_dict(rule_data)
            self._add_rule(rule)

    def _add_rule(self, rule: AuditRule) -> None:
        """添加规则"""
        self.rules[rule.id] = rule

        if rule.category not in self.category_index:
            self.category_index[rule.category] = set()
        self.category_index[rule.category].add(rule.id)

        for keyword in rule.keywords:
            keyword_lower = keyword.lower()
            if keyword_lower not in self.keyword_index:
                self.keyword_index[keyword_lower] = set()
            self.keyword_index[keyword_lower].add(rule.id)

        for pattern in rule.patterns:
            try:
                self.pattern_cache[pattern] = re.compile(pattern, re.IGNORECASE)
            except re.error:
                logger.warning(f"无效的正则表达式: {pattern}")

    def match_rules(
        self,
        text: str,
        category: Optional[str] = None,
        top_k: int = 10,
    ) -> List[RuleMatchResult]:
        """匹配规则"""
        text_lower = text.lower()
        candidate_rules: Dict[str, float] = {}

        for keyword in self.keyword_index:
            if keyword in text_lower:
                for rule_id in self.keyword_index[keyword]:
                    if rule_id not in candidate_rules:
                        candidate_rules[rule_id] = 0.0
                    candidate_rules[rule_id] += 1.0

        results = []
        for rule_id, keyword_score in candidate_rules.items():
            rule = self.rules.get(rule_id)
            if not rule or not rule.is_active:
                continue

            if category and rule.category != category:
                continue

            matched_keywords = [kw for kw in rule.keywords if kw in text_lower]
            matched_patterns = []
            pattern_score = 0.0

            for pattern_str, pattern_re in self.pattern_cache.items():
                if pattern_str in rule.patterns:
                    matches = pattern_re.findall(text)
                    if matches:
                        matched_patterns.append(pattern_str)
                        pattern_score += len(matches) * 2.0

            total_score = keyword_score + pattern_score
            if total_score > 0:
                results.append(
                    RuleMatchResult(
                        rule=rule,
                        match_score=total_score,
                        matched_keywords=matched_keywords,
                        matched_patterns=matched_patterns,
                        context=text[:200],
                    )
                )

        results.sort(key=lambda x: x.match_score, reverse=True)
        return results[:top_k]

    def detect_conflicts(self) -> List[Tuple[str, str, str]]:
        """检测规则冲突"""
        conflicts = []
        rule_list = list(self.rules.values())

        for i, rule1 in enumerate(rule_list):
            for rule2 in rule_list[i + 1 :]:
                if rule1.category != rule2.category:
                    continue

                common_keywords = set(rule1.keywords) & set(rule2.keywords)
                if len(common_keywords) >= 2:
                    conflicts.append(
                        (
                            rule1.id,
                            rule2.id,
                            f"共享关键词: {', '.join(common_keywords)}",
                        )
                    )

        return conflicts

    def get_rules_by_category(self, category: str) -> List[AuditRule]:
        """获取分类规则"""
        rule_ids = self.category_index.get(category, set())
        return [self.rules[rid] for rid in rule_ids if rid in self.rules]

    def get_all_categories(self) -> List[str]:
        """获取所有分类"""
        return list(self.category_index.keys())

    def add_rule(self, rule: AuditRule) -> bool:
        """添加新规则"""
        if rule.id in self.rules:
            logger.warning(f"规则已存在: {rule.id}")
            return False
        self._add_rule(rule)
        return True

    def update_rule(self, rule_id: str, updates: Dict[str, Any]) -> bool:
        """更新规则"""
        if rule_id not in self.rules:
            return False
        rule = self.rules[rule_id]
        for key, value in updates.items():
            if hasattr(rule, key):
                setattr(rule, key, value)
        rule.updated_at = datetime.now().isoformat()
        return True

    def deactivate_rule(self, rule_id: str) -> bool:
        """停用规则"""
        if rule_id not in self.rules:
            return False
        self.rules[rule_id].is_active = False
        return True

    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        active_count = sum(1 for r in self.rules.values() if r.is_active)
        severity_dist = {}
        for rule in self.rules.values():
            severity_dist[rule.severity] = severity_dist.get(rule.severity, 0) + 1

        return {
            "total_rules": len(self.rules),
            "active_rules": active_count,
            "inactive_rules": len(self.rules) - active_count,
            "categories": len(self.category_index),
            "severity_distribution": severity_dist,
        }

    def _get_default_rules(self) -> List[Dict[str, Any]]:
        """获取默认审计规则"""
        return [
            {
                "id": "R001",
                "name": "未招标直接委托",
                "category": "procurement",
                "sub_category": "招投标管理",
                "description": "应当招标的项目未进行招标，直接委托实施",
                "keywords": ["未招标", "直接委托", "应招未招", "规避招标"],
                "patterns": [r"未.{0,5}招标.{0,10}委托", r"应招未招"],
                "severity": "重大",
                "priority": 10,
                "regulation_basis": [
                    "《招标投标法》第三条",
                    "《政府采购法》第二十六条",
                ],
                "handling_suggestion": "责令改正，对单位处以罚款，对责任人给予处分",
            },
            {
                "id": "R002",
                "name": "超预算支出",
                "category": "budget",
                "sub_category": "预算执行",
                "description": "实际支出超过预算安排",
                "keywords": ["超预算", "超支", "预算外"],
                "patterns": [r"超.{0,3}预算.{0,5}\d+.{0,3}(万|元)"],
                "severity": "重要",
                "priority": 8,
                "regulation_basis": ["《预算法》第五十七条"],
                "handling_suggestion": "调整预算或追回资金",
            },
            {
                "id": "R003",
                "name": "大额现金支付",
                "category": "cash",
                "sub_category": "现金管理",
                "description": "大额支出使用现金支付，违反现金管理规定",
                "keywords": ["现金支付", "大额现金", "现金结算"],
                "patterns": [r"现金.{0,5}支付.{0,5}\d+.{0,3}(万|元)"],
                "severity": "一般",
                "priority": 5,
                "regulation_basis": ["《现金管理暂行条例》第五条"],
                "handling_suggestion": "加强现金管理，大额支出使用银行转账",
            },
            {
                "id": "R004",
                "name": "白条入账",
                "category": "accounting",
                "sub_category": "会计核算",
                "description": "使用非正式凭证入账，无合规发票",
                "keywords": ["白条", "无发票", "非正式凭证", "收据入账"],
                "patterns": [r"白条.{0,5}入账", r"无.{0,3}发票.{0,5}报销"],
                "severity": "重要",
                "priority": 7,
                "regulation_basis": ["《会计法》第十四条"],
                "handling_suggestion": "补充合规凭证，调整账务",
            },
            {
                "id": "R005",
                "name": "固定资产未入账",
                "category": "assets",
                "sub_category": "资产管理",
                "description": "购置的固定资产未登记入账",
                "keywords": ["未入账", "账外资产", "固定资产未登记"],
                "patterns": [r"固定资产.{0,10}未.{0,5}入账"],
                "severity": "重要",
                "priority": 7,
                "regulation_basis": ["《政府会计准则第3号——固定资产》"],
                "handling_suggestion": "补记固定资产，完善资产管理制度",
            },
            {
                "id": "R006",
                "name": "虚列支出",
                "category": "fraud",
                "sub_category": "财务舞弊",
                "description": "虚列支出套取资金",
                "keywords": ["虚列", "虚报", "套取", "虚假支出"],
                "patterns": [r"虚列.{0,5}支出", r"虚报.{0,5}费用"],
                "severity": "重大",
                "priority": 10,
                "regulation_basis": ["《财政违法行为处罚处分条例》第六条"],
                "handling_suggestion": "追回资金，给予处分，涉嫌犯罪移送司法机关",
            },
            {
                "id": "R007",
                "name": "往来款长期挂账",
                "category": "receivable",
                "sub_category": "往来款项",
                "description": "应收应付款项长期未清理",
                "keywords": ["长期挂账", "往来款", "应收款", "应付款"],
                "patterns": [r"(应收|应付).{0,10}长期.{0,5}挂账"],
                "severity": "一般",
                "priority": 4,
                "regulation_basis": ["《政府会计制度》"],
                "handling_suggestion": "清理往来款项，该核销的核销",
            },
            {
                "id": "R008",
                "name": "政府采购程序违规",
                "category": "procurement",
                "sub_category": "政府采购",
                "description": "政府采购未按规定程序执行",
                "keywords": ["采购程序", "未公示", "程序违规"],
                "patterns": [r"采购.{0,10}程序.{0,5}违规"],
                "severity": "重要",
                "priority": 8,
                "regulation_basis": ["《政府采购法》第二十六条"],
                "handling_suggestion": "责令改正，对责任人给予处分",
            },
            {
                "id": "R009",
                "name": "专项资金挪用",
                "category": "special_fund",
                "sub_category": "专项资金",
                "description": "专项资金未按规定用途使用",
                "keywords": ["挪用", "专项资金", "改变用途"],
                "patterns": [r"挪用.{0,10}资金", r"改变.{0,5}用途"],
                "severity": "重大",
                "priority": 10,
                "regulation_basis": ["《财政违法行为处罚处分条例》第六条"],
                "handling_suggestion": "追回资金，给予处分",
            },
            {
                "id": "R010",
                "name": "合同管理不规范",
                "category": "contract",
                "sub_category": "合同管理",
                "description": "合同签订、执行、管理不规范",
                "keywords": ["合同", "未签合同", "合同管理"],
                "patterns": [r"未.{0,5}签.{0,3}合同"],
                "severity": "一般",
                "priority": 4,
                "regulation_basis": ["《合同法》"],
                "handling_suggestion": "完善合同管理制度",
            },
        ]


enhanced_audit_rules_manager = EnhancedAuditRulesManager()
