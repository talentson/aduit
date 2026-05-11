"""
动态审计规则库管理系统

该模块负责：
1. 管理审计规则的生命周期
2. 支持规则的创建、更新、删除和查询
3. 支持规则的启用和禁用
4. 支持规则的版本管理
5. 与自我进化引擎集成，自动更新规则
6. 提供规则性能分析和优化建议
"""

import hashlib
import json
from app.core.logger import logger
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.logger import logger


@dataclass
class RuleConfig:
    """规则配置"""

    rules_file: str = "app/data/audit_rules.json"  # 规则文件路径
    rule_history_file: str = "app/data/rule_history.json"  # 规则历史文件路径
    rule_performance_file: str = "app/data/rule_performance.json"  # 规则性能文件路径
    max_history_size: int = 1000  # 最大历史记录数
    performance_window: int = 30  # 性能分析窗口（天）
    min_rule_confidence: float = 0.5  # 最小规则置信度


@dataclass
class AuditRule:
    """审计规则"""

    id: str  # 规则ID
    category: str  # 类别
    keywords: List[str]  # 关键词
    severity: str  # 严重程度
    regulations: List[str]  # 相关法规
    suggestion: str  # 建议
    patterns: List[str] = field(default_factory=list)  # 正则模式
    min_amount: float = 0  # 最小金额
    max_amount: float = float("inf")  # 最大金额
    context_window: int = 200  # 上下文窗口大小
    enabled: bool = True  # 是否启用
    created_at: float = field(default_factory=time.time)  # 创建时间
    updated_at: float = field(default_factory=time.time)  # 更新时间
    version: int = 1  # 版本号


@dataclass
class RuleHistory:
    """规则历史记录"""

    rule_id: str  # 规则ID
    version: int  # 版本号
    action: str  # 操作类型（create, update, delete, enable, disable）
    timestamp: float  # 操作时间
    old_rule: Optional[Dict[str, Any]] = None  # 旧规则
    new_rule: Optional[Dict[str, Any]] = None  # 新规则
    user: str = "system"  # 操作用户


@dataclass
class RulePerformance:
    """规则性能"""

    rule_id: str  # 规则ID
    matches: int = 0  # 匹配次数
    false_positives: int = 0  # 误报次数
    true_positives: int = 0  # 真报次数
    last_used: float = 0  # 最后使用时间
    confidence: float = 0.5  # 规则置信度
    performance_score: float = 0.0  # 性能分数


class AuditRulesManager:
    """审计规则管理器"""

    def __init__(self, config: Optional[RuleConfig] = None):
        self.config = config or RuleConfig()
        self.rules: Dict[str, AuditRule] = {}
        self.rule_history: List[RuleHistory] = []
        self.rule_performance: Dict[str, RulePerformance] = {}
        self._load_rules()
        self._load_history()
        self._load_performance()
        logger.info("审计规则管理器初始化完成")

    def _load_rules(self):
        """加载规则"""
        try:
            rules_file = Path(self.config.rules_file)
            if rules_file.exists():
                with open(rules_file, "r", encoding="utf-8") as f:
                    rules_data = json.load(f)
                    for rule_data in rules_data:
                        rule = AuditRule(
                            id=rule_data["id"],
                            category=rule_data["category"],
                            keywords=rule_data["keywords"],
                            severity=rule_data["severity"],
                            regulations=rule_data["regulations"],
                            suggestion=rule_data["suggestion"],
                            patterns=rule_data.get("patterns", []),
                            min_amount=rule_data.get("min_amount", 0),
                            max_amount=rule_data.get("max_amount", float("inf")),
                            context_window=rule_data.get("context_window", 200),
                            enabled=rule_data.get("enabled", True),
                            created_at=rule_data.get("created_at", time.time()),
                            updated_at=rule_data.get("updated_at", time.time()),
                            version=rule_data.get("version", 1),
                        )
                        self.rules[rule.id] = rule

            # 如果没有规则，创建默认规则
            if not self.rules:
                logger.warning("未找到规则文件，创建默认规则")
                self._create_default_rules()

            logger.info(f"加载了 {len(self.rules)} 条规则")
        except Exception as e:
            logger.error(f"加载规则失败: {e}")
            # 加载失败时创建默认规则
            self._create_default_rules()

    def _create_default_rules(self):
        """创建默认规则"""
        default_rules = [
            {
                "id": "R001",
                "category": "财务违规",
                "keywords": ["虚列支出", "套取资金", "虚报冒领", "骗取财政"],
                "severity": "重大",
                "regulations": ["《财政违法行为处罚处分条例》第六条"],
                "suggestion": "追回违规资金，依法依规处理",
                "patterns": ["虚[列报增]支出", "套取.*资金", "骗取.*[财金]政"],
                "context_window": 300,
                "enabled": True,
            },
            {
                "id": "R002",
                "category": "预算管理",
                "keywords": ["超预算", "无预算", "预算调整未经批准"],
                "severity": "重要",
                "regulations": ["《预算法》第五十七条", "《部门预算管理暂行办法》"],
                "suggestion": "规范预算编制和调整程序",
                "patterns": ["[超无]预算", "预算调整未经批准"],
                "context_window": 200,
                "enabled": True,
            },
            {
                "id": "R003",
                "category": "资产管理",
                "keywords": ["资产闲置", "资产流失", "未入账", "账实不符"],
                "severity": "重要",
                "regulations": ["《行政事业单位国有资产管理条例》"],
                "suggestion": "加强资产管理，确保账实相符",
                "patterns": ["资产[闲置流失]", "[未未]入账", "账实不符"],
                "context_window": 250,
                "enabled": True,
            },
            {
                "id": "R004",
                "category": "采购违规",
                "keywords": ["未招标", "围标", "串标", "拆分项目规避招标"],
                "severity": "重大",
                "regulations": ["《政府采购法》第七条", "《招标投标法》第三条"],
                "suggestion": "严格执行招标投标程序",
                "patterns": ["[未未]招标", "[围串]标", "拆分项目.*规避招标"],
                "context_window": 300,
                "enabled": True,
            },
            {
                "id": "R005",
                "category": "违反八项规定",
                "keywords": ["违规发放津补贴", "违规吃喝", "公款旅游", "超标接待"],
                "severity": "重大",
                "regulations": ["《中央八项规定精神及实施细则》"],
                "suggestion": "清退违规费用，追究相关责任",
                "patterns": ["违规发放.*津补贴", "违规吃喝", "公款旅游"],
                "context_window": 200,
                "enabled": True,
            },
        ]

        for rule_data in default_rules:
            rule = AuditRule(
                id=rule_data["id"],
                category=rule_data["category"],
                keywords=rule_data["keywords"],
                severity=rule_data["severity"],
                regulations=rule_data["regulations"],
                suggestion=rule_data["suggestion"],
                patterns=rule_data.get("patterns", []),
                min_amount=rule_data.get("min_amount", 0),
                max_amount=rule_data.get("max_amount", float("inf")),
                context_window=rule_data.get("context_window", 200),
                enabled=rule_data.get("enabled", True),
            )
            self.rules[rule.id] = rule

        # 保存默认规则
        self._save_rules()
        logger.info(f"创建了 {len(default_rules)} 条默认规则")

    def _save_rules(self):
        """保存规则"""
        try:
            rules_file = Path(self.config.rules_file)
            rules_data = []
            for rule in self.rules.values():
                rules_data.append(
                    {
                        "id": rule.id,
                        "category": rule.category,
                        "keywords": rule.keywords,
                        "severity": rule.severity,
                        "regulations": rule.regulations,
                        "suggestion": rule.suggestion,
                        "patterns": rule.patterns,
                        "min_amount": rule.min_amount,
                        "max_amount": rule.max_amount,
                        "context_window": rule.context_window,
                        "enabled": rule.enabled,
                        "created_at": rule.created_at,
                        "updated_at": rule.updated_at,
                        "version": rule.version,
                    }
                )

            with open(rules_file, "w", encoding="utf-8") as f:
                json.dump(rules_data, f, ensure_ascii=False, indent=2)

            logger.info("规则保存成功")
        except Exception as e:
            logger.error(f"保存规则失败: {e}")

    def _load_history(self):
        """加载规则历史"""
        try:
            history_file = Path(self.config.rule_history_file)
            if history_file.exists():
                with open(history_file, "r", encoding="utf-8") as f:
                    history_data = json.load(f)
                    for history_item in history_data:
                        history = RuleHistory(
                            rule_id=history_item["rule_id"],
                            version=history_item["version"],
                            action=history_item["action"],
                            timestamp=history_item["timestamp"],
                            old_rule=history_item.get("old_rule"),
                            new_rule=history_item.get("new_rule"),
                            user=history_item.get("user", "system"),
                        )
                        self.rule_history.append(history)

            # 限制历史记录数量
            if len(self.rule_history) > self.config.max_history_size:
                self.rule_history = self.rule_history[-self.config.max_history_size :]

            logger.info(f"加载了 {len(self.rule_history)} 条规则历史记录")
        except Exception as e:
            logger.error(f"加载规则历史失败: {e}")

    def _save_history(self):
        """保存规则历史"""
        try:
            history_file = Path(self.config.rule_history_file)
            history_data = []

            # 限制历史记录数量
            recent_history = self.rule_history[-self.config.max_history_size :]

            for history in recent_history:
                history_data.append(
                    {
                        "rule_id": history.rule_id,
                        "version": history.version,
                        "action": history.action,
                        "timestamp": history.timestamp,
                        "old_rule": history.old_rule,
                        "new_rule": history.new_rule,
                        "user": history.user,
                    }
                )

            with open(history_file, "w", encoding="utf-8") as f:
                json.dump(history_data, f, ensure_ascii=False, indent=2)

            logger.info("规则历史保存成功")
        except Exception as e:
            logger.error(f"保存规则历史失败: {e}")

    def _load_performance(self):
        """加载规则性能数据"""
        try:
            performance_file = Path(self.config.rule_performance_file)
            if performance_file.exists():
                with open(performance_file, "r", encoding="utf-8") as f:
                    performance_data = json.load(f)
                    for rule_id, perf_data in performance_data.items():
                        performance = RulePerformance(
                            rule_id=rule_id,
                            matches=perf_data.get("matches", 0),
                            false_positives=perf_data.get("false_positives", 0),
                            true_positives=perf_data.get("true_positives", 0),
                            last_used=perf_data.get("last_used", 0),
                            confidence=perf_data.get("confidence", 0.5),
                            performance_score=perf_data.get("performance_score", 0.0),
                        )
                        self.rule_performance[rule_id] = performance

            logger.info(f"加载了 {len(self.rule_performance)} 条规则性能数据")
        except Exception as e:
            logger.error(f"加载规则性能数据失败: {e}")

    def _save_performance(self):
        """保存规则性能数据"""
        try:
            performance_file = Path(self.config.rule_performance_file)
            performance_data = {}
            for rule_id, performance in self.rule_performance.items():
                performance_data[rule_id] = {
                    "matches": performance.matches,
                    "false_positives": performance.false_positives,
                    "true_positives": performance.true_positives,
                    "last_used": performance.last_used,
                    "confidence": performance.confidence,
                    "performance_score": performance.performance_score,
                }

            with open(performance_file, "w", encoding="utf-8") as f:
                json.dump(performance_data, f, ensure_ascii=False, indent=2)

            logger.info("规则性能数据保存成功")
        except Exception as e:
            logger.error(f"保存规则性能数据失败: {e}")

    def _add_history(
        self,
        rule_id: str,
        version: int,
        action: str,
        old_rule: Optional[Dict[str, Any]] = None,
        new_rule: Optional[Dict[str, Any]] = None,
        user: str = "system",
    ):
        """添加规则历史记录"""
        history = RuleHistory(
            rule_id=rule_id,
            version=version,
            action=action,
            timestamp=time.time(),
            old_rule=old_rule,
            new_rule=new_rule,
            user=user,
        )
        self.rule_history.append(history)
        self._save_history()

    def create_rule(self, rule_data: Dict[str, Any], user: str = "system") -> AuditRule:
        """
        创建新规则

        Args:
            rule_data: 规则数据
            user: 操作用户

        Returns:
            创建的规则
        """
        try:
            # 生成规则ID
            rule_id = f"R{hashlib.md5((rule_data['category'] + str(time.time())).encode()).hexdigest()[:6]}"

            # 创建规则
            rule = AuditRule(
                id=rule_id,
                category=rule_data["category"],
                keywords=rule_data["keywords"],
                severity=rule_data["severity"],
                regulations=rule_data["regulations"],
                suggestion=rule_data["suggestion"],
                patterns=rule_data.get("patterns", []),
                min_amount=rule_data.get("min_amount", 0),
                max_amount=rule_data.get("max_amount", float("inf")),
                context_window=rule_data.get("context_window", 200),
                enabled=rule_data.get("enabled", True),
            )

            # 添加到规则库
            self.rules[rule.id] = rule

            # 保存规则
            self._save_rules()

            # 添加历史记录
            self._add_history(rule.id, rule.version, "create", None, self._rule_to_dict(rule), user)

            logger.info(f"成功创建规则 {rule.id}")
            return rule
        except Exception as e:
            logger.error(f"创建规则失败: {e}")
            raise

    def update_rule(
        self, rule_id: str, rule_data: Dict[str, Any], user: str = "system"
    ) -> AuditRule:
        """
        更新规则

        Args:
            rule_id: 规则ID
            rule_data: 更新的规则数据
            user: 操作用户

        Returns:
            更新后的规则
        """
        try:
            if rule_id not in self.rules:
                raise ValueError(f"规则 {rule_id} 不存在")

            # 获取旧规则
            old_rule = self.rules[rule_id]
            old_rule_dict = self._rule_to_dict(old_rule)

            # 更新规则
            updated_rule = old_rule
            updated_rule.category = rule_data.get("category", old_rule.category)
            updated_rule.keywords = rule_data.get("keywords", old_rule.keywords)
            updated_rule.severity = rule_data.get("severity", old_rule.severity)
            updated_rule.regulations = rule_data.get("regulations", old_rule.regulations)
            updated_rule.suggestion = rule_data.get("suggestion", old_rule.suggestion)
            updated_rule.patterns = rule_data.get("patterns", old_rule.patterns)
            updated_rule.min_amount = rule_data.get("min_amount", old_rule.min_amount)
            updated_rule.max_amount = rule_data.get("max_amount", old_rule.max_amount)
            updated_rule.context_window = rule_data.get("context_window", old_rule.context_window)
            updated_rule.enabled = rule_data.get("enabled", old_rule.enabled)
            updated_rule.updated_at = time.time()
            updated_rule.version += 1

            # 保存规则
            self._save_rules()

            # 添加历史记录
            self._add_history(
                rule_id,
                updated_rule.version,
                "update",
                old_rule_dict,
                self._rule_to_dict(updated_rule),
                user,
            )

            logger.info(f"成功更新规则 {rule_id}")
            return updated_rule
        except Exception as e:
            logger.error(f"更新规则失败: {e}")
            raise

    def delete_rule(self, rule_id: str, user: str = "system") -> bool:
        """
        删除规则

        Args:
            rule_id: 规则ID
            user: 操作用户

        Returns:
            是否删除成功
        """
        try:
            if rule_id not in self.rules:
                raise ValueError(f"规则 {rule_id} 不存在")

            # 获取规则
            rule = self.rules[rule_id]
            rule_dict = self._rule_to_dict(rule)

            # 删除规则
            del self.rules[rule_id]

            # 保存规则
            self._save_rules()

            # 添加历史记录
            self._add_history(rule_id, rule.version, "delete", rule_dict, None, user)

            # 删除性能数据
            if rule_id in self.rule_performance:
                del self.rule_performance[rule_id]
                self._save_performance()

            logger.info(f"成功删除规则 {rule_id}")
            return True
        except Exception as e:
            logger.error(f"删除规则失败: {e}")
            return False

    def enable_rule(self, rule_id: str, user: str = "system") -> AuditRule:
        """
        启用规则

        Args:
            rule_id: 规则ID
            user: 操作用户

        Returns:
            启用后的规则
        """
        try:
            if rule_id not in self.rules:
                raise ValueError(f"规则 {rule_id} 不存在")

            # 获取规则
            rule = self.rules[rule_id]
            old_rule_dict = self._rule_to_dict(rule)

            # 启用规则
            rule.enabled = True
            rule.updated_at = time.time()
            rule.version += 1

            # 保存规则
            self._save_rules()

            # 添加历史记录
            self._add_history(
                rule_id, rule.version, "enable", old_rule_dict, self._rule_to_dict(rule), user
            )

            logger.info(f"成功启用规则 {rule_id}")
            return rule
        except Exception as e:
            logger.error(f"启用规则失败: {e}")
            raise

    def disable_rule(self, rule_id: str, user: str = "system") -> AuditRule:
        """
        禁用规则

        Args:
            rule_id: 规则ID
            user: 操作用户

        Returns:
            禁用后的规则
        """
        try:
            if rule_id not in self.rules:
                raise ValueError(f"规则 {rule_id} 不存在")

            # 获取规则
            rule = self.rules[rule_id]
            old_rule_dict = self._rule_to_dict(rule)

            # 禁用规则
            rule.enabled = False
            rule.updated_at = time.time()
            rule.version += 1

            # 保存规则
            self._save_rules()

            # 添加历史记录
            self._add_history(
                rule_id, rule.version, "disable", old_rule_dict, self._rule_to_dict(rule), user
            )

            logger.info(f"成功禁用规则 {rule_id}")
            return rule
        except Exception as e:
            logger.error(f"禁用规则失败: {e}")
            raise

    def get_rule(self, rule_id: str) -> Optional[AuditRule]:
        """
        获取规则

        Args:
            rule_id: 规则ID

        Returns:
            规则对象或None
        """
        return self.rules.get(rule_id)

    def get_all_rules(self, enabled_only: bool = False) -> List[AuditRule]:
        """
        获取所有规则

        Args:
            enabled_only: 是否只返回启用的规则

        Returns:
            规则列表
        """
        if enabled_only:
            return [rule for rule in self.rules.values() if rule.enabled]
        else:
            return list(self.rules.values())

    def get_rules_by_category(self, category: str, enabled_only: bool = False) -> List[AuditRule]:
        """
        按类别获取规则

        Args:
            category: 类别
            enabled_only: 是否只返回启用的规则

        Returns:
            规则列表
        """
        if enabled_only:
            return [
                rule for rule in self.rules.values() if rule.category == category and rule.enabled
            ]
        else:
            return [rule for rule in self.rules.values() if rule.category == category]

    def update_rule_performance(self, rule_id: str, is_match: bool, is_true_positive: bool):
        """
        更新规则性能数据

        Args:
            rule_id: 规则ID
            is_match: 是否匹配
            is_true_positive: 是否为真报
        """
        try:
            if rule_id not in self.rule_performance:
                self.rule_performance[rule_id] = RulePerformance(rule_id=rule_id)

            performance = self.rule_performance[rule_id]

            if is_match:
                performance.matches += 1
                if is_true_positive:
                    performance.true_positives += 1
                else:
                    performance.false_positives += 1

            performance.last_used = time.time()

            # 计算置信度
            total_matches = performance.true_positives + performance.false_positives
            if total_matches > 0:
                performance.confidence = performance.true_positives / total_matches

            # 计算性能分数
            performance.performance_score = self._calculate_performance_score(performance)

            # 保存性能数据
            self._save_performance()
        except Exception as e:
            logger.error(f"更新规则性能数据失败: {e}")

    def _calculate_performance_score(self, performance: RulePerformance) -> float:
        """
        计算规则性能分数

        Args:
            performance: 规则性能对象

        Returns:
            性能分数
        """
        score = 0.0

        # 基于准确率
        total_matches = performance.true_positives + performance.false_positives
        if total_matches > 0:
            accuracy = performance.true_positives / total_matches
            score += accuracy * 0.6

        # 基于匹配次数
        usage_score = min(performance.matches / 100, 1.0)  # 最多1分
        score += usage_score * 0.2

        # 基于最近使用
        days_since_used = (time.time() - performance.last_used) / (24 * 3600)
        recency_score = max(0, 1 - days_since_used / 30)  # 30天内使用过的规则得分高
        score += recency_score * 0.2

        return min(score, 1.0)

    def analyze_rule_performance(self) -> Dict[str, Any]:
        """
        分析规则性能

        Returns:
            性能分析结果
        """
        analysis = {
            "total_rules": len(self.rules),
            "enabled_rules": len([r for r in self.rules.values() if r.enabled]),
            "performance_summary": {
                "high_performing": [],
                "medium_performing": [],
                "low_performing": [],
                "unused": [],
            },
            "category_performance": defaultdict(
                lambda: {"total_rules": 0, "enabled_rules": 0, "average_score": 0.0, "rules": []}
            ),
            "recommendations": [],
        }

        # 分析每条规则的性能
        total_score = 0.0
        scored_rules = 0

        for rule_id, performance in self.rule_performance.items():
            rule = self.rules.get(rule_id)
            if not rule:
                continue

            # 按性能分组
            if performance.performance_score >= 0.8:
                analysis["performance_summary"]["high_performing"].append(
                    {
                        "rule_id": rule_id,
                        "category": rule.category,
                        "score": performance.performance_score,
                        "matches": performance.matches,
                        "accuracy": (
                            performance.true_positives
                            / (performance.true_positives + performance.false_positives)
                            if (performance.true_positives + performance.false_positives) > 0
                            else 0
                        ),
                    }
                )
            elif performance.performance_score >= 0.4:
                analysis["performance_summary"]["medium_performing"].append(
                    {
                        "rule_id": rule_id,
                        "category": rule.category,
                        "score": performance.performance_score,
                        "matches": performance.matches,
                        "accuracy": (
                            performance.true_positives
                            / (performance.true_positives + performance.false_positives)
                            if (performance.true_positives + performance.false_positives) > 0
                            else 0
                        ),
                    }
                )
            else:
                analysis["performance_summary"]["low_performing"].append(
                    {
                        "rule_id": rule_id,
                        "category": rule.category,
                        "score": performance.performance_score,
                        "matches": performance.matches,
                        "accuracy": (
                            performance.true_positives
                            / (performance.true_positives + performance.false_positives)
                            if (performance.true_positives + performance.false_positives) > 0
                            else 0
                        ),
                    }
                )

            # 按类别分析
            category = rule.category
            analysis["category_performance"][category]["total_rules"] += 1
            if rule.enabled:
                analysis["category_performance"][category]["enabled_rules"] += 1
            analysis["category_performance"][category][
                "average_score"
            ] += performance.performance_score
            analysis["category_performance"][category]["rules"].append(
                {
                    "rule_id": rule_id,
                    "score": performance.performance_score,
                    "matches": performance.matches,
                }
            )

            # 累计分数
            total_score += performance.performance_score
            scored_rules += 1

        # 计算类别平均分数
        for category, data in analysis["category_performance"].items():
            if data["total_rules"] > 0:
                data["average_score"] /= data["total_rules"]

        # 识别未使用的规则
        for rule_id, rule in self.rules.items():
            if rule_id not in self.rule_performance:
                analysis["performance_summary"]["unused"].append(
                    {"rule_id": rule_id, "category": rule.category, "enabled": rule.enabled}
                )

        # 生成建议
        analysis["recommendations"] = self._generate_performance_recommendations(analysis)

        return analysis

    def _generate_performance_recommendations(self, analysis: Dict[str, Any]) -> List[str]:
        """
        生成性能改进建议

        Args:
            analysis: 性能分析结果

        Returns:
            建议列表
        """
        recommendations = []

        # 分析低性能规则
        low_performing = analysis["performance_summary"]["low_performing"]
        if low_performing:
            recommendations.append(f"优化或禁用 {len(low_performing)} 条低性能规则")

        # 分析未使用的规则
        unused = analysis["performance_summary"]["unused"]
        if unused:
            recommendations.append(f"检查 {len(unused)} 条未使用的规则，考虑禁用或删除")

        # 分析类别性能
        category_performance = analysis["category_performance"]
        low_category_scores = []
        for category, data in category_performance.items():
            if data["average_score"] < 0.5 and data["total_rules"] > 3:
                low_category_scores.append(category)

        if low_category_scores:
            recommendations.append(
                f"关注 {', '.join(low_category_scores)} 类别的规则性能，可能需要重新设计"
            )

        return recommendations

    def _rule_to_dict(self, rule: AuditRule) -> Dict[str, Any]:
        """
        将规则对象转换为字典

        Args:
            rule: 规则对象

        Returns:
            规则字典
        """
        return {
            "id": rule.id,
            "category": rule.category,
            "keywords": rule.keywords,
            "severity": rule.severity,
            "regulations": rule.regulations,
            "suggestion": rule.suggestion,
            "patterns": rule.patterns,
            "min_amount": rule.min_amount,
            "max_amount": rule.max_amount,
            "context_window": rule.context_window,
            "enabled": rule.enabled,
            "created_at": rule.created_at,
            "updated_at": rule.updated_at,
            "version": rule.version,
        }

    def get_rule_history(self, rule_id: Optional[str] = None) -> List[RuleHistory]:
        """
        获取规则历史

        Args:
            rule_id: 规则ID（可选）

        Returns:
            历史记录列表
        """
        if rule_id:
            return [h for h in self.rule_history if h.rule_id == rule_id]
        else:
            return self.rule_history

    def get_performance_data(self, rule_id: Optional[str] = None) -> Dict[str, Any]:
        """
        获取性能数据

        Args:
            rule_id: 规则ID（可选）

        Returns:
            性能数据
        """
        if rule_id:
            if rule_id in self.rule_performance:
                return {
                    rule_id: {
                        "matches": self.rule_performance[rule_id].matches,
                        "false_positives": self.rule_performance[rule_id].false_positives,
                        "true_positives": self.rule_performance[rule_id].true_positives,
                        "last_used": self.rule_performance[rule_id].last_used,
                        "confidence": self.rule_performance[rule_id].confidence,
                        "performance_score": self.rule_performance[rule_id].performance_score,
                    }
                }
            else:
                return {}
        else:
            performance_data = {}
            for rule_id, performance in self.rule_performance.items():
                performance_data[rule_id] = {
                    "matches": performance.matches,
                    "false_positives": performance.false_positives,
                    "true_positives": performance.true_positives,
                    "last_used": performance.last_used,
                    "confidence": performance.confidence,
                    "performance_score": performance.performance_score,
                }
            return performance_data

    def get_manager_statistics(self) -> Dict[str, Any]:
        """
        获取管理器统计信息

        Returns:
            统计信息
        """
        return {
            "total_rules": len(self.rules),
            "enabled_rules": len([r for r in self.rules.values() if r.enabled]),
            "disabled_rules": len([r for r in self.rules.values() if not r.enabled]),
            "total_history": len(self.rule_history),
            "rules_with_performance": len(self.rule_performance),
            "config": {
                "rules_file": self.config.rules_file,
                "rule_history_file": self.config.rule_history_file,
                "rule_performance_file": self.config.rule_performance_file,
                "max_history_size": self.config.max_history_size,
                "performance_window": self.config.performance_window,
                "min_rule_confidence": self.config.min_rule_confidence,
            },
        }


# 全局实例
audit_rules_manager = AuditRulesManager()
