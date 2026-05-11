"""
统一审计分析引擎 - 整合所有审计分析功能

该模块统一了原有的多个审计分析实现，提供一致的接口和增强的功能：
1. 规则引擎分析（基于关键词和正则表达式）
2. 语义匹配分析（基于语义相似度）
3. 上下文感知分析
4. 多策略融合分析
5. 智能去重和合并
6. 增强的容错机制
7. 自我进化学习能力
"""

import concurrent.futures
import hashlib
from app.core.logger import logger
import re
import time
from collections import defaultdict
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple, Union

import numpy as np

from app.ai.self_evolution import evolution_engine
from app.services.audit_data_collector import audit_data_collector
from app.services.audit_rules_manager import audit_rules_manager

# 配置日志
# logger migrated to app.core.logger
class AnalysisStrategy(Enum):
    """分析策略枚举"""

    RULE_BASED = "rule_based"  # 基于规则的分析
    SEMANTIC = "semantic"  # 语义分析
    CONTEXT_AWARE = "context_aware"  # 上下文感知
    HYBRID = "hybrid"  # 混合策略
    ENHANCED = "enhanced"  # 增强分析


class MatchType(Enum):
    """匹配类型"""

    EXACT = "exact"  # 精确匹配
    FUZZY = "fuzzy"  # 模糊匹配
    SEMANTIC = "semantic"  # 语义匹配
    PATTERN = "pattern"  # 正则匹配
    CONTEXT = "context"  # 上下文匹配


@dataclass
class AuditRule:
    """审计规则数据类"""

    id: str
    category: str
    keywords: List[str]
    severity: str
    regulations: List[str]
    suggestion: str
    patterns: List[str] = field(default_factory=list)
    min_amount: float = 0
    max_amount: float = float("inf")
    context_window: int = 200  # 上下文窗口大小
    enabled: bool = True


@dataclass
class MatchResult:
    """匹配结果数据类"""

    rule_id: str
    rule_category: str
    match_type: MatchType
    confidence: float  # 置信度 0-1
    matched_text: str
    context: str
    position: int
    keywords_matched: List[str]
    pattern_matched: Optional[str] = None
    semantic_similarity: Optional[float] = None


@dataclass
class AuditIssue:
    """统一的审计问题数据类"""

    issue_id: str
    category: str
    description: str
    severity: str
    confidence: float  # 整体置信度
    evidence: List[Dict[str, Any]]
    regulations: List[str]
    suggestion: str
    match_results: List[MatchResult]
    related_issues: List[str] = field(default_factory=list)
    amount: Optional[float] = None
    locations: List[str] = field(default_factory=list)
    document_refs: List[str] = field(default_factory=list)  # 引用的文档
    processing_time: float = 0  # 处理耗时


@dataclass
class AnalysisConfig:
    """分析配置"""

    strategy: AnalysisStrategy = AnalysisStrategy.HYBRID
    min_confidence: float = 0.3
    max_issues_per_category: int = 50
    enable_deduplication: bool = True
    context_window_size: int = 200
    semantic_threshold: float = 0.7
    fuzzy_threshold: float = 0.8
    parallel_processing: bool = True
    max_workers: int = 4
    enable_fallback: bool = True  # 是否启用降级策略


class RuleMatcher:
    """规则匹配器 - 高效匹配审计规则"""

    def __init__(self, rules: List[AuditRule]):
        self.rules = [rule for rule in rules if rule.enabled]
        self._keyword_index = defaultdict(list)
        self._pattern_cache = {}
        self._build_index()

    def _build_index(self):
        """构建关键词索引，提升匹配效率"""
        for rule in self.rules:
            # 构建关键词倒排索引
            for keyword in rule.keywords:
                self._keyword_index[keyword.lower()].append(rule)

            # 预编译正则表达式
            for pattern in rule.patterns:
                try:
                    compiled = re.compile(pattern, re.IGNORECASE)
                    self._pattern_cache[(rule.id, pattern)] = compiled
                except re.error as e:
                    logger.warning(f"正则表达式编译失败 {pattern}: {e}")

    def match_exact(self, text: str) -> List[MatchResult]:
        """精确关键词匹配"""
        text_lower = text.lower()
        matches = []

        matched_rules = set()
        for keyword, rules in self._keyword_index.items():
            if keyword in text_lower:
                for rule in rules:
                    if rule.id not in matched_rules:
                        matched_rules.add(rule.id)
                        found_keywords = [k for k in rule.keywords if k.lower() in text_lower]

                        # 计算置信度（基于匹配关键词数量）
                        confidence = min(len(found_keywords) / len(rule.keywords), 1.0)

                        match_result = MatchResult(
                            rule_id=rule.id,
                            rule_category=rule.category,
                            match_type=MatchType.EXACT,
                            confidence=confidence,
                            matched_text=keyword,
                            context=self._extract_context(text, keyword, rule.context_window),
                            position=text_lower.find(keyword),
                            keywords_matched=found_keywords,
                        )
                        matches.append(match_result)

        return matches

    def match_patterns(self, text: str) -> List[MatchResult]:
        """正则模式匹配"""
        matches = []

        for (rule_id, pattern), compiled in self._pattern_cache.items():
            found_matches = list(compiled.finditer(text))
            if found_matches:
                rule = next((r for r in self.rules if r.id == rule_id), None)
                if rule:
                    for match in found_matches:
                        match_result = MatchResult(
                            rule_id=rule.id,
                            rule_category=rule.category,
                            match_type=MatchType.PATTERN,
                            confidence=0.9,  # 正则匹配通常置信度较高
                            matched_text=match.group(),
                            context=self._extract_context(text, match.group(), rule.context_window),
                            position=match.start(),
                            keywords_matched=[],
                            pattern_matched=pattern,
                        )
                        matches.append(match_result)

        return matches

    def _extract_context(self, text: str, matched_text: str, window_size: int) -> str:
        """提取匹配文本的上下文"""
        pos = text.find(matched_text)
        if pos == -1:
            return ""

        start = max(0, pos - window_size // 2)
        end = min(len(text), pos + len(matched_text) + window_size // 2)
        return text[start:end].strip()


class SemanticMatcher:
    """语义匹配器 - 基于语义相似度的匹配"""

    def __init__(self):
        self.word_vectors = {}
        self.semantic_threshold = 0.7
        self.initialized = False

    def initialize(self, vector_model_path: Optional[str] = None):
        """初始化语义模型"""
        try:
            if vector_model_path and Path(vector_model_path).exists():
                self._load_vectors(vector_model_path)
            else:
                self._init_simple_vectors()
            self.initialized = True
            logger.info("语义匹配器初始化成功")
        except Exception as e:
            logger.warning(f"语义模型初始化失败，使用简化版本: {e}")
            self._init_simple_vectors()

    def _init_simple_vectors(self):
        """初始化简单词向量（基于关键词）"""
        keyword_synonyms = {
            "虚列支出": ["虚报支出", "虚假支出", "虚构支出", "虚增支出"],
            "套取资金": ["骗取资金", "冒领资金", "骗取财政资金", "套取财政资金"],
            "超预算": ["预算超支", "超出预算", "预算超标"],
            "资产闲置": ["资产浪费", "资产空置", "资产未使用"],
            "违规发放": ["违规支出", "违规支付", "违规使用"],
            "围标串标": ["串通投标", "围标", "串标"],
            "合同违规": ["合同违法", "违规合同", "合同不合规"],
        }

        # 构建简单的语义网络
        for main_word, synonyms in keyword_synonyms.items():
            self.word_vectors[main_word] = {main_word: 1.0}
            for syn in synonyms:
                self.word_vectors[syn] = {main_word: 0.9}

    def calculate_similarity(self, text1: str, text2: str) -> float:
        """计算两段文本的语义相似度"""
        if not self.initialized:
            return 0.0

        # 简单的基于关键词的相似度计算
        words1 = set(text1.lower().split())
        words2 = set(text2.lower().split())

        max_similarity = 0.0
        for word1 in words1:
            for word2 in words2:
                similarity = self._word_similarity(word1, word2)
                max_similarity = max(max_similarity, similarity)

        return max_similarity

    def _word_similarity(self, word1: str, word2: str) -> float:
        """计算两个词的相似度"""
        if word1 == word2:
            return 1.0

        # 查找语义向量
        vec1 = self.word_vectors.get(word1, {})
        vec2 = self.word_vectors.get(word2, {})

        if not vec1 or not vec2:
            return 0.0

        # 计算最大相似度
        max_sim = 0.0
        for concept1, sim1 in vec1.items():
            if concept1 in vec2:
                sim2 = vec2[concept1]
                max_sim = max(max_sim, min(sim1, sim2))

        return max_sim

    def match_semantic(self, text: str, rules: List[AuditRule]) -> List[MatchResult]:
        """语义匹配"""
        matches = []
        text_lower = text.lower()

        for rule in rules:
            max_similarity = 0.0
            best_keyword = ""

            # 与所有关键词计算相似度
            for keyword in rule.keywords:
                similarity = self.calculate_similarity(text_lower, keyword.lower())
                if similarity > max_similarity:
                    max_similarity = similarity
                    best_keyword = keyword

            # 如果相似度超过阈值，则认为匹配
            if max_similarity >= self.semantic_threshold:
                match_result = MatchResult(
                    rule_id=rule.id,
                    rule_category=rule.category,
                    match_type=MatchType.SEMANTIC,
                    confidence=max_similarity,
                    matched_text=best_keyword,
                    context=self._extract_context(text, best_keyword, rule.context_window),
                    position=text_lower.find(best_keyword.lower()),
                    keywords_matched=[best_keyword],
                    semantic_similarity=max_similarity,
                )
                matches.append(match_result)

        return matches

    def _extract_context(self, text: str, matched_text: str, window_size: int) -> str:
        """提取上下文"""
        pos = text.lower().find(matched_text.lower())
        if pos == -1:
            return ""

        start = max(0, pos - window_size // 2)
        end = min(len(text), pos + len(matched_text) + window_size // 2)
        return text[start:end].strip()


class IssueDeduplicator:
    """问题去重器"""

    def __init__(self, similarity_threshold: float = 0.8):
        self.similarity_threshold = similarity_threshold

    def deduplicate(self, issues: List[AuditIssue]) -> List[AuditIssue]:
        """去除重复问题"""
        if len(issues) <= 1:
            return issues

        unique_issues = []
        processed_hashes = set()

        for issue in issues:
            # 基于内容哈希去重
            content_hash = self._calculate_issue_hash(issue)
            if content_hash not in processed_hashes:
                # 检查语义相似度
                is_duplicate = False
                for existing_issue in unique_issues:
                    if self._are_issues_similar(issue, existing_issue):
                        # 合并相似问题
                        merged_issue = self._merge_issues(existing_issue, issue)
                        unique_issues.remove(existing_issue)
                        unique_issues.append(merged_issue)
                        is_duplicate = True
                        break

                if not is_duplicate:
                    unique_issues.append(issue)
                    processed_hashes.add(content_hash)

        return unique_issues

    def _calculate_issue_hash(self, issue: AuditIssue) -> str:
        """计算问题内容哈希"""
        content = f"{issue.category}|{issue.description}|{issue.severity}"
        return hashlib.md5(content.encode()).hexdigest()

    def _are_issues_similar(self, issue1: AuditIssue, issue2: AuditIssue) -> bool:
        """判断两个问题是否相似"""
        # 类别必须相同
        if issue1.category != issue2.category:
            return False

        # 描述相似度
        desc_similarity = self._text_similarity(issue1.description, issue2.description)
        return desc_similarity >= self.similarity_threshold

    def _text_similarity(self, text1: str, text2: str) -> float:
        """简单文本相似度计算"""
        words1 = set(text1.lower().split())
        words2 = set(text2.lower().split())

        if not words1 and not words2:
            return 1.0
        if not words1 or not words2:
            return 0.0

        intersection = len(words1.intersection(words2))
        union = len(words1.union(words2))
        return intersection / union if union > 0 else 0.0

    def _merge_issues(self, issue1: AuditIssue, issue2: AuditIssue) -> AuditIssue:
        """合并两个相似问题"""
        # 合并证据
        merged_evidence = issue1.evidence + [e for e in issue2.evidence if e not in issue1.evidence]

        # 合并匹配结果
        merged_matches = issue1.match_results + [
            m for m in issue2.match_results if m not in issue1.match_results
        ]

        # 合并文档引用
        merged_refs = list(set(issue1.document_refs + issue2.document_refs))

        # 取较高的置信度
        merged_confidence = max(issue1.confidence, issue2.confidence)

        return AuditIssue(
            issue_id=f"{issue1.issue_id}_merged",
            category=issue1.category,
            description=issue1.description,  # 保留第一个的描述
            severity=max(
                issue1.severity,
                issue2.severity,
                key=lambda x: {"重大": 3, "重要": 2, "一般": 1}.get(x, 0),
            ),
            confidence=merged_confidence,
            evidence=merged_evidence,
            regulations=list(set(issue1.regulations + issue2.regulations)),
            suggestion=issue1.suggestion,
            match_results=merged_matches,
            related_issues=list(set(issue1.related_issues + issue2.related_issues)),
            document_refs=merged_refs,
            processing_time=max(issue1.processing_time, issue2.processing_time),
        )


class UnifiedAuditAnalyzer:
    """统一审计分析引擎"""

    def __init__(self, config: Optional[AnalysisConfig] = None):
        self.config = config or AnalysisConfig()
        self.rule_matcher = None
        self.semantic_matcher = SemanticMatcher()
        self.deduplicator = IssueDeduplicator()
        self.rules = self._load_rules()
        self._initialize_components()
        logger.info("统一审计分析引擎初始化完成")

    def _load_rules(self) -> List[AuditRule]:
        """从规则管理器加载审计规则"""
        try:
            # 从规则管理器获取规则
            manager_rules = audit_rules_manager.get_all_rules(enabled_only=True)

            # 转换为AuditRule对象
            rules = []
            for manager_rule in manager_rules:
                rule = AuditRule(
                    id=manager_rule.id,
                    category=manager_rule.category,
                    keywords=manager_rule.keywords,
                    severity=manager_rule.severity,
                    regulations=manager_rule.regulations,
                    suggestion=manager_rule.suggestion,
                    patterns=manager_rule.patterns,
                    min_amount=manager_rule.min_amount,
                    max_amount=manager_rule.max_amount,
                    context_window=manager_rule.context_window,
                    enabled=manager_rule.enabled,
                )
                rules.append(rule)

            # 如果没有规则，使用默认规则
            if not rules:
                logger.warning("未从规则管理器加载到规则，使用默认规则")
                rules = self._init_default_rules()

            logger.info(f"加载了 {len(rules)} 条规则")
            return rules
        except Exception as e:
            logger.error(f"加载规则失败: {e}")
            return self._init_default_rules()

    def _init_default_rules(self) -> List[AuditRule]:
        """初始化默认审计规则"""
        return [
            AuditRule(
                id="R001",
                category="财务违规",
                keywords=["虚列支出", "套取资金", "虚报冒领", "骗取财政"],
                severity="重大",
                regulations=["《财政违法行为处罚处分条例》第六条"],
                suggestion="追回违规资金，依法依规处理",
                patterns=[r"虚[列报增]支出", r"套取.*资金", r"骗取.*[财金]政"],
                context_window=300,
            ),
            AuditRule(
                id="R002",
                category="预算管理",
                keywords=["超预算", "无预算", "预算调整未经批准"],
                severity="重要",
                regulations=["《预算法》第五十七条", "《部门预算管理暂行办法》"],
                suggestion="规范预算编制和调整程序",
                patterns=[r"[超无]预算", r"预算调整未经批准"],
                context_window=200,
            ),
            AuditRule(
                id="R003",
                category="资产管理",
                keywords=["资产闲置", "资产流失", "未入账", "账实不符"],
                severity="重要",
                regulations=["《行政事业单位国有资产管理条例》"],
                suggestion="加强资产管理，确保账实相符",
                patterns=[r"资产[闲置流失]", r"[未未]入账", r"账实不符"],
                context_window=250,
            ),
            AuditRule(
                id="R004",
                category="采购违规",
                keywords=["未招标", "围标", "串标", "拆分项目规避招标"],
                severity="重大",
                regulations=["《政府采购法》第七条", "《招标投标法》第三条"],
                suggestion="严格执行招标投标程序",
                patterns=[r"[未未]招标", r"[围串]标", r"拆分项目.*规避招标"],
                context_window=300,
            ),
            AuditRule(
                id="R005",
                category="违反八项规定",
                keywords=["违规发放津补贴", "违规吃喝", "公款旅游", "超标接待"],
                severity="重大",
                regulations=["《中央八项规定精神及实施细则》"],
                suggestion="清退违规费用，追究相关责任",
                patterns=[r"违规发放.*津补贴", r"违规吃喝", r"公款旅游"],
                context_window=200,
            ),
            AuditRule(
                id="R006",
                category="财务管理",
                keywords=["白条入账", "现金管理不规范", "公款私存", "挪用公款"],
                severity="重要",
                regulations=["《现金管理暂行条例》", "《会计法》第十四条"],
                suggestion="规范财务收支和现金管理",
                patterns=[r"白条入账", r"现金管理不规范", r"公款私存"],
                context_window=200,
            ),
            AuditRule(
                id="R007",
                category="收入管理",
                keywords=["截留收入", "坐收坐支", "私设小金库", "隐瞒收入"],
                severity="重大",
                regulations=["《财政违法行为处罚处分条例》第四条"],
                suggestion="追缴隐瞒收入，规范收入收缴",
                patterns=[r"截留收入", r"坐收坐支", r"私设小金库"],
                context_window=250,
            ),
            AuditRule(
                id="R008",
                category="合同管理",
                keywords=["合同未签订", "先施工后招标", "合同变更未经批准"],
                severity="一般",
                regulations=["《合同法》第十条", "《政府采购法》第四十六条"],
                suggestion="规范合同签订和变更程序",
                patterns=[r"合同[未未]签订", r"先施工后招标"],
                context_window=200,
            ),
        ]

    def _initialize_components(self):
        """初始化各组件"""
        try:
            self.rule_matcher = RuleMatcher(self.rules)
            self.semantic_matcher.initialize()
            logger.info("分析组件初始化成功")
        except Exception as e:
            logger.error(f"分析组件初始化失败: {e}")
            # 降级到基本功能
            self.rule_matcher = RuleMatcher([r for r in self.rules if r.enabled][:3])

    def analyze(
        self,
        parsed_data: Dict[str, Any],
        project_name: str,
        audit_target: str,
        audit_period: str,
        strategy: Optional[AnalysisStrategy] = None,
    ) -> Dict[str, Any]:
        """
        统一分析入口

        Args:
            parsed_data: 解析后的文档数据
            project_name: 项目名称
            audit_target: 被审计单位
            audit_period: 审计期间
            strategy: 分析策略（可选，默认使用配置中的策略）

        Returns:
            分析结果，包含问题列表、优先级排序和风险评估
        """
        start_time = time.time()
        strategy = strategy or self.config.strategy

        try:
            logger.info(f"开始审计分析，策略: {strategy.value}")

            # 提取所有文本内容
            all_text = self._extract_all_text(parsed_data)
            if not all_text.strip():
                logger.warning("未找到有效文本内容")
                return {
                    "issues": [],
                    "prioritized_issues": [],
                    "risk_assessment": {},
                    "statistics": {
                        "total_issues": 0,
                        "processing_time": 0,
                        "strategy": strategy.value,
                    },
                }

            # 根据策略执行分析
            issues = []
            if strategy == AnalysisStrategy.RULE_BASED:
                issues = self._analyze_rule_based(all_text, parsed_data)
            elif strategy == AnalysisStrategy.SEMANTIC:
                issues = self._analyze_semantic(all_text, parsed_data)
            elif strategy == AnalysisStrategy.CONTEXT_AWARE:
                issues = self._analyze_context_aware(all_text, parsed_data)
            elif strategy == AnalysisStrategy.HYBRID:
                issues = self._analyze_hybrid(all_text, parsed_data)
            elif strategy == AnalysisStrategy.ENHANCED:
                issues = self._analyze_enhanced(all_text, parsed_data)

            # 后处理
            issues = self._post_process_issues(issues, parsed_data)

            # 转换问题为字典格式用于进化引擎
            issues_dict = []
            for issue in issues:
                issue_dict = {
                    "issue_id": issue.issue_id,
                    "category": issue.category,
                    "description": issue.description,
                    "severity": issue.severity,
                    "confidence": issue.confidence,
                    "evidence": issue.evidence,
                    "regulations": issue.regulations,
                    "suggestion": issue.suggestion,
                    "amount": issue.amount,
                }
                issues_dict.append(issue_dict)

            # 使用进化引擎进行优先级排序
            prioritized_issues_dict = evolution_engine.prioritize_issues(issues_dict)

            # 评估风险
            risk_assessment = evolution_engine.assess_risk(prioritized_issues_dict)

            # 收集学习数据
            audit_id = f"audit_{hashlib.md5((project_name + audit_target + audit_period).encode()).hexdigest()[:8]}"
            audit_data_collector.collect_data(
                audit_id=audit_id,
                project_name=project_name,
                audit_target=audit_target,
                audit_period=audit_period,
                start_date=time.strftime("%Y-%m-%d"),
                end_date=time.strftime("%Y-%m-%d"),
                issues=issues_dict,
            )

            # 更新规则性能
            for issue in issues:
                for match_result in issue.match_results:
                    audit_rules_manager.update_rule_performance(
                        rule_id=match_result.rule_id,
                        is_match=True,
                        is_true_positive=True,  # 假设所有匹配都是真报，实际应用中需要人工验证
                    )

            processing_time = time.time() - start_time
            logger.info(f"分析完成，发现 {len(issues)} 个问题，耗时 {processing_time:.2f}秒")

            return {
                "issues": issues,
                "prioritized_issues": prioritized_issues_dict,
                "risk_assessment": risk_assessment,
                "statistics": {
                    "total_issues": len(issues),
                    "processing_time": processing_time,
                    "strategy": strategy.value,
                },
            }

        except Exception as e:
            logger.error(f"审计分析失败: {e}")
            if self.config.enable_fallback:
                logger.info("尝试降级分析...")
                fallback_issues = self._fallback_analysis(
                    parsed_data, project_name, audit_target, audit_period
                )

                # 转换为字典格式
                fallback_issues_dict = []
                for issue in fallback_issues:
                    issue_dict = {
                        "issue_id": issue.issue_id,
                        "category": issue.category,
                        "description": issue.description,
                        "severity": issue.severity,
                        "confidence": issue.confidence,
                        "evidence": issue.evidence,
                        "regulations": issue.regulations,
                        "suggestion": issue.suggestion,
                        "amount": issue.amount,
                    }
                    fallback_issues_dict.append(issue_dict)

                return {
                    "issues": fallback_issues,
                    "prioritized_issues": fallback_issues_dict,
                    "risk_assessment": {},
                    "statistics": {
                        "total_issues": len(fallback_issues),
                        "processing_time": time.time() - start_time,
                        "strategy": "fallback",
                    },
                }
            else:
                raise

    def _extract_all_text(self, parsed_data: Dict) -> str:
        """提取所有文本内容"""
        texts = []

        # 从文档中提取文本
        for doc in parsed_data.get("documents", []):
            if isinstance(doc, dict):
                texts.append(doc.get("text", ""))
            else:
                texts.append(str(doc))

        # 从文本列表中提取
        for txt in parsed_data.get("texts", []):
            if isinstance(txt, dict):
                texts.append(txt.get("text", ""))
            else:
                texts.append(str(txt))

        # 从表格数据中提取
        for table in parsed_data.get("tables", []):
            if isinstance(table, dict) and "data" in table:
                for row in table["data"]:
                    if isinstance(row, dict):
                        texts.extend(str(v) for v in row.values() if v)
                    else:
                        texts.append(str(row))

        return "\n".join(filter(None, texts))

    def _analyze_rule_based(self, text: str, parsed_data: Dict) -> List[AuditIssue]:
        """基于规则的分析"""
        logger.info("执行基于规则的分析")

        # 精确匹配
        exact_matches = self.rule_matcher.match_exact(text)

        # 正则匹配
        pattern_matches = self.rule_matcher.match_patterns(text)

        # 合并所有匹配结果
        all_matches = exact_matches + pattern_matches

        # 转换为问题对象
        issues = self._matches_to_issues(all_matches, parsed_data)

        return issues

    def _analyze_semantic(self, text: str, parsed_data: Dict) -> List[AuditIssue]:
        """语义分析"""
        logger.info("执行语义分析")

        # 语义匹配
        semantic_matches = self.semantic_matcher.match_semantic(text, self.rules)

        issues = self._matches_to_issues(semantic_matches, parsed_data)
        return issues

    def _analyze_context_aware(self, text: str, parsed_data: Dict) -> List[AuditIssue]:
        """上下文感知分析"""
        logger.info("执行上下文感知分析")

        # 结合多种匹配方式
        exact_matches = self.rule_matcher.match_exact(text)
        pattern_matches = self.rule_matcher.match_patterns(text)
        semantic_matches = self.semantic_matcher.match_semantic(text, self.rules)

        # 上下文增强处理
        enhanced_matches = self._enhance_with_context(
            exact_matches + pattern_matches + semantic_matches, text
        )

        issues = self._matches_to_issues(enhanced_matches, parsed_data)
        return issues

    def _analyze_hybrid(self, text: str, parsed_data: Dict) -> List[AuditIssue]:
        """混合策略分析"""
        logger.info("执行混合策略分析")

        issues = []

        # 并行执行多种分析
        if self.config.parallel_processing:
            with concurrent.futures.ThreadPoolExecutor(
                max_workers=self.config.max_workers
            ) as executor:
                futures = [
                    executor.submit(self._analyze_rule_based, text, parsed_data),
                    executor.submit(self._analyze_semantic, text, parsed_data),
                    executor.submit(self._analyze_context_aware, text, parsed_data),
                ]

                for future in concurrent.futures.as_completed(futures):
                    try:
                        sub_issues = future.result(timeout=30)
                        issues.extend(sub_issues)
                    except Exception as e:
                        logger.error(f"子分析任务失败: {e}")
        else:
            # 串行执行
            issues.extend(self._analyze_rule_based(text, parsed_data))
            issues.extend(self._analyze_semantic(text, parsed_data))
            issues.extend(self._analyze_context_aware(text, parsed_data))

        return issues

    def _analyze_enhanced(self, text: str, parsed_data: Dict) -> List[AuditIssue]:
        """增强分析（最高级别）"""
        logger.info("执行增强分析")

        # 执行混合分析
        issues = self._analyze_hybrid(text, parsed_data)

        # 额外的增强处理
        enhanced_issues = self._enhance_issues(issues, text, parsed_data)

        return enhanced_issues

    def _matches_to_issues(self, matches: List[MatchResult], parsed_data: Dict) -> List[AuditIssue]:
        """将匹配结果转换为问题对象"""
        issues = []

        # 按规则分组
        rule_groups = defaultdict(list)
        for match in matches:
            rule_groups[match.rule_id].append(match)

        # 为每个规则创建问题
        for rule_id, rule_matches in rule_groups.items():
            rule = next((r for r in self.rules if r.id == rule_id), None)
            if not rule:
                continue

            # 合并匹配结果
            combined_evidence = []
            combined_contexts = []
            max_confidence = 0.0

            for match in rule_matches:
                evidence_item = {
                    "matched_text": match.matched_text,
                    "context": match.context,
                    "position": match.position,
                    "match_type": match.match_type.value,
                    "confidence": match.confidence,
                }
                combined_evidence.append(evidence_item)
                combined_contexts.append(match.context)
                max_confidence = max(max_confidence, match.confidence)

            # 过滤低置信度问题
            if max_confidence < self.config.min_confidence:
                continue

            # 创建问题对象
            issue = AuditIssue(
                issue_id=f"{rule_id}_{hashlib.md5(str(rule_matches).encode()).hexdigest()[:8]}",
                category=rule.category,
                description=f"发现{rule.category}相关问题",
                severity=rule.severity,
                confidence=max_confidence,
                evidence=combined_evidence,
                regulations=rule.regulations,
                suggestion=rule.suggestion,
                match_results=rule_matches,
                document_refs=self._extract_document_refs(parsed_data),
            )

            issues.append(issue)

        return issues

    def _enhance_with_context(self, matches: List[MatchResult], text: str) -> List[MatchResult]:
        """使用上下文信息增强匹配结果"""
        enhanced_matches = []

        for match in matches:
            # 增强上下文信息
            extended_context = self._extend_context(text, match.context, match.position)
            match.context = extended_context

            # 调整置信度基于上下文
            context_score = self._evaluate_context_quality(extended_context)
            match.confidence = min(match.confidence * context_score, 1.0)

            enhanced_matches.append(match)

        return enhanced_matches

    def _extend_context(self, full_text: str, context: str, position: int) -> str:
        """扩展上下文"""
        if not context or position < 0:
            return context

        # 扩展上下文窗口
        window_size = self.config.context_window_size
        start = max(0, position - window_size)
        end = min(len(full_text), position + window_size)

        return full_text[start:end].strip()

    def _evaluate_context_quality(self, context: str) -> float:
        """评估上下文质量"""
        if not context:
            return 0.5

        score = 1.0

        # 惩罚过短的上下文
        if len(context) < 50:
            score *= 0.7

        # 奖励包含完整句子的上下文
        if context.count("。") >= 1 or context.count(".") >= 1:
            score *= 1.2

        # 惩罚纯数字或符号的上下文
        if re.match(r"^[\d\s\-\+\.\,]+$", context.strip()):
            score *= 0.5

        return min(score, 1.0)

    def _enhance_issues(
        self, issues: List[AuditIssue], text: str, parsed_data: Dict
    ) -> List[AuditIssue]:
        """增强问题分析结果"""
        enhanced_issues = []

        for issue in issues:
            # 增强问题描述
            enhanced_desc = self._enhance_description(issue, text)
            issue.description = enhanced_desc

            # 提取金额信息
            amounts = self._extract_amounts(issue, text)
            if amounts:
                issue.amount = max(amounts) if amounts else None

            # 提取位置信息
            locations = self._extract_locations(issue, text)
            issue.locations = locations

            enhanced_issues.append(issue)

        return enhanced_issues

    def _enhance_description(self, issue: AuditIssue, text: str) -> str:
        """增强问题描述"""
        base_desc = issue.description

        # 基于匹配的关键词丰富描述
        if issue.match_results:
            keywords = []
            for match in issue.match_results:
                keywords.extend(match.keywords_matched)

            if keywords:
                keyword_str = "、".join(list(set(keywords))[:3])
                return f"{base_desc}：涉及{keyword_str}"

        return base_desc

    def _extract_amounts(self, issue: AuditIssue, text: str) -> List[float]:
        """提取金额信息"""
        amounts = []

        # 在上下文中查找金额
        for match in issue.match_results:
            context = match.context
            # 匹配常见的金额格式
            amount_patterns = [
                r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:万元|亿元|元)",
                r"[￥$]\s*(\d+(?:,\d{3})*(?:\.\d+)?)",
                r"金额[为是]\s*(\d+(?:,\d{3})*(?:\.\d+)?)",
            ]

            for pattern in amount_patterns:
                matches = re.findall(pattern, context)
                for match_str in matches:
                    try:
                        # 清理并转换为数字
                        clean_num = float(match_str.replace(",", ""))
                        amounts.append(clean_num)
                    except ValueError:
                        continue

        return amounts

    def _extract_locations(self, issue: AuditIssue, text: str) -> List[str]:
        """提取位置信息"""
        locations = []

        # 基于常见地名模式提取
        location_pattern = r"(?:省|市|县|区|镇|村)[\u4e00-\u9fa5]{1,5}"
        matches = re.findall(location_pattern, text)
        locations = list(set(matches))[:5]  # 去重并限制数量

        return locations

    def _extract_document_refs(self, parsed_data: Dict) -> List[str]:
        """提取文档引用"""
        refs = []

        # 从解析的数据中提取文件名
        for doc in parsed_data.get("documents", []):
            if isinstance(doc, dict) and "file_path" in doc:
                refs.append(Path(doc["file_path"]).name)

        for txt in parsed_data.get("texts", []):
            if isinstance(txt, dict) and "file_path" in txt:
                refs.append(Path(txt["file_path"]).name)

        return list(set(refs))

    def _post_process_issues(self, issues: List[AuditIssue], parsed_data: Dict) -> List[AuditIssue]:
        """问题后处理"""
        # 按置信度过滤
        filtered_issues = [
            issue for issue in issues if issue.confidence >= self.config.min_confidence
        ]

        # 去重
        if self.config.enable_deduplication:
            filtered_issues = self.deduplicator.deduplicate(filtered_issues)

        # 按类别限制数量
        category_limited = []
        category_count = defaultdict(int)

        for issue in filtered_issues:
            if category_count[issue.category] < self.config.max_issues_per_category:
                category_limited.append(issue)
                category_count[issue.category] += 1

        # 按严重程度排序
        severity_order = {"重大": 3, "重要": 2, "一般": 1}
        category_limited.sort(key=lambda x: (-severity_order.get(x.severity, 0), -x.confidence))

        return category_limited

    def _fallback_analysis(
        self, parsed_data: Dict, project_name: str, audit_target: str, audit_period: str
    ) -> List[AuditIssue]:
        """降级分析策略"""
        logger.info("执行降级分析策略")

        try:
            # 使用最基本的规则匹配
            basic_rules = [r for r in self.rules if r.enabled][:3]  # 只使用前3个规则
            basic_matcher = RuleMatcher(basic_rules)

            all_text = self._extract_all_text(parsed_data)
            if not all_text.strip():
                return []

            matches = basic_matcher.match_exact(all_text)
            issues = self._matches_to_issues(matches, parsed_data)

            logger.info(f"降级分析完成，发现 {len(issues)} 个问题")
            return issues

        except Exception as e:
            logger.error(f"降级分析也失败: {e}")
            return []  # 返回空列表而不是抛出异常

    def get_analysis_statistics(self) -> Dict[str, Any]:
        """获取分析统计信息"""
        return {
            "total_rules": len(self.rules),
            "enabled_rules": len([r for r in self.rules if r.enabled]),
            "semantic_model_initialized": self.semantic_matcher.initialized,
            "config": {
                "strategy": self.config.strategy.value,
                "min_confidence": self.config.min_confidence,
                "enable_deduplication": self.config.enable_deduplication,
                "parallel_processing": self.config.parallel_processing,
            },
        }


# 兼容性接口 - 保持与原有接口的一致性
class AuditAnalyzer(UnifiedAuditAnalyzer):
    """向后兼容的审计分析器"""

    def __init__(self):
        # 使用默认配置
        config = AnalysisConfig(strategy=AnalysisStrategy.HYBRID)
        super().__init__(config)

    def analyze(
        self, parsed_data: Dict[str, Any], project_name: str, audit_target: str, audit_period: str
    ) -> List[Dict]:
        """兼容旧接口的分析方法"""
        result = super().analyze(parsed_data, project_name, audit_target, audit_period)
        issues = result.get("issues", [])

        # 转换为旧格式
        legacy_issues = []
        for issue in issues:
            legacy_issue = {
                "issue_id": issue.issue_id,
                "category": issue.category,
                "description": issue.description,
                "severity": issue.severity,
                "evidence": [e["matched_text"] for e in issue.evidence],
                "regulations": issue.regulations,
                "suggestion": issue.suggestion,
                "match_score": issue.confidence,
            }
            legacy_issues.append(legacy_issue)

        return legacy_issues


# 全局实例
unified_analyzer = UnifiedAuditAnalyzer()
