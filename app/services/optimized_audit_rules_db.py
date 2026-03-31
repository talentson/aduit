"""
审计规则数据库 - 深度优化版本

优化内容:
1. 统一规则数据源，消除重复
2. 添加索引缓存，加速查询
3. 添加LRU缓存，减少重复计算
4. 添加性能监控
5. 增强错误处理
6. 支持规则持久化
"""

import json
import os
import re
import time
import hashlib
from typing import Any, Dict, List, Optional, Set, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from collections import OrderedDict
from functools import lru_cache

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


class LRUCache:
    """简单的LRU缓存"""

    def __init__(self, max_size: int = 1000):
        self.max_size = max_size
        self._cache: OrderedDict = OrderedDict()

    def get(self, key: str) -> Optional[Any]:
        if key not in self._cache:
            return None
        self._cache.move_to_end(key)
        return self._cache[key]

    def put(self, key: str, value: Any) -> None:
        if key in self._cache:
            self._cache.move_to_end(key)
        else:
            if len(self._cache) >= self.max_size:
                self._cache.popitem(last=False)
        self._cache[key] = value

    def clear(self) -> None:
        self._cache.clear()

    def size(self) -> int:
        return len(self._cache)


class PerformanceMonitor:
    """性能监控器"""

    def __init__(self):
        self._metrics: Dict[str, List[float]] = {}
        self._count: Dict[str, int] = {}

    def record(self, operation: str, duration_ms: float) -> None:
        if operation not in self._metrics:
            self._metrics[operation] = []
            self._count[operation] = 0
        self._metrics[operation].append(duration_ms)
        self._count[operation] += 1
        if len(self._metrics[operation]) > 1000:
            self._metrics[operation] = self._metrics[operation][-1000:]

    def get_stats(self, operation: str) -> Dict[str, Any]:
        if operation not in self._metrics or not self._metrics[operation]:
            return {"count": 0, "avg_ms": 0, "min_ms": 0, "max_ms": 0}
        metrics = self._metrics[operation]
        return {
            "count": self._count[operation],
            "avg_ms": round(sum(metrics) / len(metrics), 2),
            "min_ms": round(min(metrics), 2),
            "max_ms": round(max(metrics), 2),
        }

    def get_all_stats(self) -> Dict[str, Dict[str, Any]]:
        return {op: self.get_stats(op) for op in self._metrics}


class OptimizedAuditRulesDatabase:
    """优化后的审计规则数据库"""

    _instance: Optional["OptimizedAuditRulesDatabase"] = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self, rules_dir: str = "app/data", cache_size: int = 1000):
        if self._initialized:
            return
        self._initialized = True

        self.rules_dir = Path(rules_dir)
        self.cache_size = cache_size

        self.rules: Dict[str, AuditRule] = {}
        self.category_index: Dict[str, Set[str]] = {}
        self.keyword_index: Dict[str, Set[str]] = {}
        self.pattern_cache: Dict[str, re.Pattern] = {}

        self._match_cache = LRUCache(max_size=cache_size)
        self._perf_monitor = PerformanceMonitor()

        self._load_timestamp = time.time()
        self._rules_version = self._compute_version()

        self._load_rules()
        logger.info(f"优化审计规则数据库初始化完成: {len(self.rules)} 条规则")

    def _compute_version(self) -> str:
        """计算规则库版本"""
        data = f"{len(self.rules)}_{self._load_timestamp}"
        return hashlib.md5(data.encode()).hexdigest()[:8]

    def _load_rules(self) -> None:
        """加载所有规则"""
        start = time.time()

        self._load_default_rules()
        self._load_rules_from_json()
        self._build_indexes()

        duration = (time.time() - start) * 1000
        self._perf_monitor.record("load_rules", duration)
        logger.info(f"规则加载完成，耗时: {duration:.2f}ms")

    def _load_default_rules(self) -> None:
        """加载默认规则"""
        default_rules = self._get_default_rules()
        for rule_data in default_rules:
            rule = AuditRule.from_dict(rule_data)
            if rule.is_active:
                self._add_rule(rule)
        logger.info(f"加载了 {len(default_rules)} 条默认规则")

    def _load_rules_from_json(self) -> None:
        """从JSON文件加载规则（去重）"""
        existing_ids = set(self.rules.keys())
        loaded_count = 0

        json_files = [
            self.rules_dir / "audit_rules.json",
            Path("app/data/audit_rules.json"),
            Path("data/audit_rules.json"),
        ]

        for json_file in json_files:
            if not json_file.exists():
                continue

            try:
                with open(json_file, "r", encoding="utf-8") as f:
                    data = json.load(f)

                rules_data = data if isinstance(data, list) else data.get("rules", [])
                for rule_data in rules_data:
                    rule = AuditRule.from_dict(rule_data)
                    if rule.id not in existing_ids and rule.is_active:
                        self._add_rule(rule)
                        existing_ids.add(rule.id)
                        loaded_count += 1

                logger.info(f"从 {json_file} 加载了 {loaded_count} 条规则")
            except Exception as e:
                logger.warning(f"加载规则文件失败 {json_file}: {e}")

    def _build_indexes(self) -> None:
        """构建索引"""
        start = time.time()

        self.category_index.clear()
        self.keyword_index.clear()

        for rule_id, rule in self.rules.items():
            if rule.category not in self.category_index:
                self.category_index[rule.category] = set()
            self.category_index[rule.category].add(rule_id)

            for keyword in rule.keywords:
                kw_lower = keyword.lower()
                if kw_lower not in self.keyword_index:
                    self.keyword_index[kw_lower] = set()
                self.keyword_index[kw_lower].add(rule_id)

            for pattern in rule.patterns:
                if pattern not in self.pattern_cache:
                    try:
                        self.pattern_cache[pattern] = re.compile(pattern, re.IGNORECASE)
                    except re.error:
                        logger.warning(f"无效正则: {pattern}")

        duration = (time.time() - start) * 1000
        self._perf_monitor.record("build_indexes", duration)

    def _add_rule(self, rule: AuditRule) -> None:
        """添加规则"""
        self.rules[rule.id] = rule

    def match_rules(
        self,
        text: str,
        category: Optional[str] = None,
        top_k: int = 10,
        use_cache: bool = True,
    ) -> List[RuleMatchResult]:
        """匹配规则（带缓存优化）"""
        start = time.time()

        cache_key = f"{text[:100]}_{category}_{top_k}"
        if use_cache:
            cached = self._match_cache.get(cache_key)
            if cached is not None:
                self._perf_monitor.record("match_cache_hit", 0)
                return cached

        text_lower = text.lower()
        candidate_rules: Dict[str, float] = {}

        for keyword, rule_ids in self.keyword_index.items():
            if keyword in text_lower:
                for rule_id in rule_ids:
                    candidate_rules[rule_id] = candidate_rules.get(rule_id, 0) + 1.0

        results = []
        for rule_id, keyword_score in candidate_rules.items():
            rule = self.rules.get(rule_id)
            if not rule or not rule.is_active:
                continue
            if category and rule.category != category:
                continue

            matched_keywords = [kw for kw in rule.keywords if kw.lower() in text_lower]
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
        results = results[:top_k]

        if use_cache:
            self._match_cache.put(cache_key, results)

        duration = (time.time() - start) * 1000
        self._perf_monitor.record("match_rules", duration)

        return results

    def search_rules(
        self,
        keyword: str = "",
        category: str = "",
        severity: str = "",
        limit: int = 100,
    ) -> List[AuditRule]:
        """搜索规则"""
        start = time.time()
        results = []

        for rule in self.rules.values():
            if not rule.is_active:
                continue
            if keyword:
                kw_lower = keyword.lower()
                if kw_lower not in rule.name.lower() and kw_lower not in rule.description.lower():
                    if not any(kw_lower in k.lower() for k in rule.keywords):
                        continue
            if category and rule.category != category:
                continue
            if severity and rule.severity != severity:
                continue
            results.append(rule)

        results = results[:limit]
        duration = (time.time() - start) * 1000
        self._perf_monitor.record("search_rules", duration)

        return results

    def get_rule_by_id(self, rule_id: str) -> Optional[AuditRule]:
        """根据ID获取规则"""
        return self.rules.get(rule_id)

    def get_rules_by_category(self, category: str) -> List[AuditRule]:
        """获取分类规则"""
        rule_ids = self.category_index.get(category, set())
        return [self.rules[rid] for rid in rule_ids if rid in self.rules]

    def get_all_categories(self) -> List[str]:
        """获取所有分类"""
        return list(self.category_index.keys())

    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        active_count = sum(1 for r in self.rules.values() if r.is_active)
        severity_dist: Dict[str, int] = {}
        category_dist: Dict[str, int] = {}

        for rule in self.rules.values():
            severity_dist[rule.severity] = severity_dist.get(rule.severity, 0) + 1
            category_dist[rule.category] = category_dist.get(rule.category, 0) + 1

        return {
            "total_rules": len(self.rules),
            "active_rules": active_count,
            "inactive_rules": len(self.rules) - active_count,
            "categories": len(self.category_index),
            "keywords": len(self.keyword_index),
            "severity_distribution": severity_dist,
            "category_distribution": category_dist,
            "cache_size": self._match_cache.size(),
            "performance": self._perf_monitor.get_all_stats(),
            "version": self._rules_version,
            "load_timestamp": self._load_timestamp,
        }

    def detect_conflicts(self) -> List[Tuple[str, str, str]]:
        """检测规则冲突"""
        conflicts = []
        checked = set()

        for rule1_id, rule1 in self.rules.items():
            if not rule1.is_active:
                continue
            for rule2_id, rule2 in self.rules.items():
                if rule1_id >= rule2_id:
                    continue
                if not rule2.is_active:
                    continue
                if rule1.category != rule2.category:
                    continue

                common_keywords = set(rule1.keywords) & set(rule2.keywords)
                if len(common_keywords) >= 2:
                    conflicts.append((
                        rule1_id,
                        rule2_id,
                        f"共享关键词: {', '.join(list(common_keywords)[:5])}",
                    ))

        return conflicts

    def clear_cache(self) -> None:
        """清空缓存"""
        self._match_cache.clear()
        logger.info("缓存已清空")

    def reload_rules(self) -> bool:
        """重新加载规则"""
        try:
            self.rules.clear()
            self.category_index.clear()
            self.keyword_index.clear()
            self.pattern_cache.clear()
            self._match_cache.clear()
            self._load_rules()
            self._rules_version = self._compute_version()
            logger.info("规则重新加载完成")
            return True
        except Exception as e:
            logger.error(f"重新加载规则失败: {e}")
            return False

    def _get_default_rules(self) -> List[Dict[str, Any]]:
        """获取默认审计规则"""
        return [
            {
                "id": "FA001",
                "name": "违反政府投资管理相关政策规定",
                "category": "fixed_assets",
                "sub_category": "重大政策措施和决策部署贯彻落实",
                "description": "投融资体制改革与其他领域改革不协同；贯彻落实投资项目'三个清单'管理制度不到位",
                "keywords": ["投融资体制改革", "三个清单", "歧视性政策", "政府投资"],
                "patterns": [r"三个清单", r"投融资体制"],
                "severity": "重要",
                "priority": 8,
                "regulation_basis": [
                    "《中共中央 国务院关于深化投融资体制改革的意见》",
                    "《政府投资条例》第六条",
                ],
                "handling_suggestion": "责令改正，对负有责任的领导人员和直接责任人员依法给予处分",
                "is_active": True,
            },
            {
                "id": "FA010",
                "name": "项目违规举债产生政府性债务风险",
                "category": "fixed_assets",
                "sub_category": "建设资金管理和会计核算",
                "description": "政府部门以文件、会议纪要等形式违规举债，落实项目配套财政资金；政府部门以担保函、承诺函等形式为建设项目融资提供担保",
                "keywords": ["违规举债", "政府性债务", "担保函", "承诺函"],
                "patterns": [r"违规举债", r"担保函", r"承诺函"],
                "severity": "重大",
                "priority": 10,
                "regulation_basis": ["《预算法》,《地方政府隐性债务问责办法》"],
                "handling_suggestion": "责令改正，对责任人给予处分，追究问责",
                "is_active": True,
            },
            {
                "id": "FA011",
                "name": "滞留、截留、转移、侵占、挪用建设资金",
                "category": "fixed_assets",
                "sub_category": "建设资金管理和会计核算",
                "description": "滞留、截留建设资金；转移、侵占、挪用建设资金",
                "keywords": ["滞留", "截留", "转移", "侵占", "挪用"],
                "patterns": [r"截留.*资金", r"挪用.*资金", r"转移.*资金"],
                "severity": "重大",
                "priority": 10,
                "regulation_basis": ["《财政违法行为处罚处分条例》第六条", "《政府投资条例》"],
                "handling_suggestion": "责令改正，追回被截留、侵占、挪用的资金；收缴财政；对责任人给予行政处分",
                "is_active": True,
            },
            {
                "id": "FA012",
                "name": "骗取国家建设资金",
                "category": "fixed_assets",
                "sub_category": "建设资金管理和会计核算",
                "description": "通过编制虚假材料、虚构项目等方式骗取国家建设资金；将同一项目多头申报、重复申报，骗取国家建设资金",
                "keywords": ["套取", "骗取", "虚假项目", "多头申报", "重复申报"],
                "patterns": [r"骗取.*资金", r"套取.*资金", r"重复申报"],
                "severity": "重大",
                "priority": 10,
                "regulation_basis": ["《财政违法行为处罚处分条例》第六条", "《刑法》"],
                "handling_suggestion": "追回被骗取的资金，没收违法所得，罚款；追究刑事责任",
                "is_active": True,
            },
            {
                "id": "FA016",
                "name": "未按规定招标",
                "category": "fixed_assets",
                "sub_category": "招标投标及合同管理",
                "description": "项目和设备材料采购等未按规定招标；项目化整为零规避招标；利用划分标段规避招标",
                "keywords": ["未招标", "化整为零", "规避招标", "拆分项目"],
                "patterns": [r"未招标", r"规避招标", r"化整为零"],
                "severity": "重大",
                "priority": 10,
                "regulation_basis": [
                    "《招标投标法》第三条",
                    "《政府采购法》第七条",
                    "《必须招标的工程项目规定》",
                ],
                "handling_suggestion": "责令改正，处项目金额千分之五以上千分之十以下的罚款；对责任人给予处分",
                "is_active": True,
            },
            {
                "id": "FA018",
                "name": "违规串通投标",
                "category": "fixed_assets",
                "sub_category": "招标投标及合同管理",
                "description": "投标人相互串通投标；投标人与招标人串通投标；投标人向招标人或评标委员会成员行贿谋取中标",
                "keywords": ["串通投标", "围标", "陪标", "行贿"],
                "patterns": [r"串通投标", r"围标", r"陪标"],
                "severity": "重大",
                "priority": 10,
                "regulation_basis": ["《招标投标法》第三十二条", "《政府采购法》第七十七条"],
                "handling_suggestion": "中标无效，没收投标保证金；对责任人给予处分；追究刑事责任",
                "is_active": True,
            },
            {
                "id": "BE002",
                "name": "截留隐瞒收入",
                "category": "budget_execution",
                "sub_category": "收入管理",
                "description": "将应纳入单位预算管理的收入截留、隐匿或设立账外账",
                "keywords": ["截留收入", "坐收坐支", "私设小金库", "隐瞒收入"],
                "patterns": [r"截留收入", r"私设小金库", r"隐瞒收入"],
                "severity": "重大",
                "priority": 10,
                "regulation_basis": ["《财政违法行为处罚处分条例》第四条"],
                "handling_suggestion": "收缴隐瞒收入；追究相关责任人责任；对单位处以罚款",
                "is_active": True,
            },
            {
                "id": "BE003",
                "name": "虚列支出套取资金",
                "category": "budget_execution",
                "sub_category": "支出管理",
                "description": "通过虚构业务、伪造凭证等方式套取财政资金",
                "keywords": ["虚列支出", "套取资金", "虚报冒领"],
                "patterns": [r"虚列支出", r"套取资金", r"虚报冒领"],
                "severity": "重大",
                "priority": 10,
                "regulation_basis": ["《财政违法行为处罚处分条例》第六条"],
                "handling_suggestion": "追回违规资金，收缴财政；对相关责任人给予行政处分",
                "is_active": True,
            },
            {
                "id": "BE006",
                "name": "规避招标",
                "category": "budget_execution",
                "sub_category": "政府采购",
                "description": "将应公开招标的项目拆分或采用其他方式规避招标",
                "keywords": ["未招标", "拆分项目", "规避招标", "单一来源采购不合规"],
                "patterns": [r"拆分项目", r"规避招标", r"未招标"],
                "severity": "重大",
                "priority": 10,
                "regulation_basis": ["《政府采购法》第七条", "《招标投标法》第三条"],
                "handling_suggestion": "纠正采购方式；对相关责任人进行处理；纳入不良行为记录",
                "is_active": True,
            },
            {
                "id": "BE007",
                "name": "围标串标",
                "category": "budget_execution",
                "sub_category": "政府采购",
                "description": "投标企业之间相互串通，抬高或压低报价，损害招标人利益",
                "keywords": ["围标", "串标", "陪标"],
                "patterns": [r"围标", r"串标", r"陪标"],
                "severity": "重大",
                "priority": 10,
                "regulation_basis": ["《招标投标法》第三十二条", "《政府采购法》第七十七条"],
                "handling_suggestion": "取消中标资格；没收投标保证金；处以罚款；追究刑事责任",
                "is_active": True,
            },
            {
                "id": "BE008",
                "name": "违规发放津补贴",
                "category": "budget_execution",
                "sub_category": "违反八项规定",
                "description": "违反规定擅自发放津补贴、奖金或福利",
                "keywords": ["违规发放津补贴", "乱发奖金", "违规发放福利"],
                "patterns": [r"违规发放.*津补贴", r"乱发奖金", r"违规发放福利"],
                "severity": "重大",
                "priority": 10,
                "regulation_basis": ["《中央八项规定精神及实施细则》"],
                "handling_suggestion": "清退违规发放资金；对相关责任人给予党纪政务处分",
                "is_active": True,
            },
            {
                "id": "RE001",
                "name": "非法占地",
                "category": "resource_env",
                "sub_category": "土地资源管理",
                "description": "建设单位未经批准或者采取欺骗手段骗取批准，非法占用土地；超过批准的数量占用土地",
                "keywords": ["非法占地", "未经批准", "超批准数量", "骗取批准"],
                "patterns": [r"非法占地", r"未经批准占地"],
                "severity": "重大",
                "priority": 10,
                "regulation_basis": ["《土地管理法》第七十七条", "《土地管理法实施条例》"],
                "handling_suggestion": "责令退还非法占用的土地，限期拆除地上建筑物，没收地上建筑物，罚款",
                "is_active": True,
            },
            {
                "id": "SS001",
                "name": "骗取社保基金",
                "category": "social_security",
                "sub_category": "社会保险基金管理",
                "description": "通过虚构事实、伪造材料等方式骗取社会保险基金",
                "keywords": ["骗取", "社保基金", "欺诈", "虚构"],
                "patterns": [r"骗取.*社保", r"虚构.*社保"],
                "severity": "重大",
                "priority": 10,
                "regulation_basis": ["《社会保险法》第八十七条", "《刑法》"],
                "handling_suggestion": "责令退回骗取的社会保险金；罚款；追究刑事责任",
                "is_active": True,
            },
            {
                "id": "RV002",
                "name": "套取骗取惠农资金",
                "category": "rural_village",
                "sub_category": "资金管理",
                "description": "通过编制虚假材料、虚构项目等方式套取骗取惠农资金、扶贫资金",
                "keywords": ["套取", "骗取", "惠农资金", "扶贫资金", "虚报冒领"],
                "patterns": [r"套取.*惠农", r"骗取.*扶贫", r"虚报冒领"],
                "severity": "重大",
                "priority": 10,
                "regulation_basis": ["《财政违法行为处罚处分条例》", "《扶贫资金管理办法》"],
                "handling_suggestion": "追回违规资金，收缴财政；追究责任人责任",
                "is_active": True,
            },
            {
                "id": "FD004",
                "name": "违规举债",
                "category": "fiscal_debt",
                "sub_category": "债务管理",
                "description": "政府部门以文件、会议纪要等形式违规举债，或通过变相方式举债形成隐性债务",
                "keywords": ["违规举债", "政府性债务", "变相举债", "隐性债务"],
                "patterns": [r"违规举债", r"隐性债务", r"变相举债"],
                "severity": "重大",
                "priority": 10,
                "regulation_basis": ["《预算法》,《地方政府隐性债务问责办法》"],
                "handling_suggestion": "责令改正；对责任人给予处分，追究问责",
                "is_active": True,
            },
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
                "regulation_basis": ["《招标投标法》第三条", "《政府采购法》第二十六条"],
                "handling_suggestion": "责令改正，对单位处以罚款，对责任人给予处分",
                "is_active": True,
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
                "is_active": True,
            },
        ]


optimized_audit_rules_database = OptimizedAuditRulesDatabase()
audit_rules_database = optimized_audit_rules_database
