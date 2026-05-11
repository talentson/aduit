#!/usr/bin/env python3
"""
增强版审计分析器 - 集成大模型训练和规则识别能力
"""

import concurrent.futures
import hashlib
import json
import re
import threading
import time
from collections import defaultdict, Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from app.core.logger import logger
from app.services.document_parser_optimized import create_parser
from app.services.llm_service import llm_manager
from app.utils.vector import VectorDB


@dataclass
class EnhancedAuditRule:
    """增强版审计规则数据类"""

    id: str
    category: str
    keywords: List[str]
    severity: str
    regulations: List[str]
    suggestion: str
    patterns: List[str] = field(default_factory=list)
    min_amount: float = 0
    max_amount: float = float("inf")
    confidence: float = 0.8  # 规则置信度
    examples: List[str] = field(default_factory=list)  # 规则示例


@dataclass
class EnhancedAuditIssue:
    """增强版审计问题数据类"""

    issue_id: str
    category: str
    description: str
    severity: str
    evidence: List[str]
    regulations: List[str]
    suggestion: str
    match_score: float
    confidence: float = 0.0  # 问题置信度
    location: str = ""
    amount: float = 0
    context: str = ""
    rule_id: str = ""
    model_analysis: Optional[str] = None  # 大模型分析结果


class EnhancedRuleMatcher:
    """增强版规则匹配器"""

    def __init__(self, rules: List[EnhancedAuditRule]):
        self.rules = rules
        self._keyword_index = defaultdict(list)
        self._pattern_cache = {}
        self._build_index()

    def _build_index(self):
        """构建关键词索引，提升匹配效率"""
        for rule in self.rules:
            for keyword in rule.keywords:
                self._keyword_index[keyword.lower()].append(rule)

            for pattern in rule.patterns:
                try:
                    compiled = re.compile(pattern, re.IGNORECASE)
                    self._pattern_cache[(rule.id, pattern)] = compiled
                except re.error:
                    pass

    def match_keywords(self, text: str) -> List[Tuple[EnhancedAuditRule, List[str]]]:
        """增强版关键词匹配"""
        text_lower = text.lower()
        matches = []

        matched_rules = set()
        for rule in self.rules:
            found_keywords = []
            for keyword in rule.keywords:
                if keyword.lower() in text_lower:
                    found_keywords.append(keyword)
            if found_keywords:
                if rule.id not in matched_rules:
                    matched_rules.add(rule.id)
                    matches.append((rule, found_keywords))

        # 增加对常见审计问题的模式匹配
        # 检查是否有工程、采购、资金等相关内容
        if "工程" in text_lower and "金额" in text_lower:
            # 检查是否有未招标的迹象
            if "委托" in text_lower and not ("招标" in text_lower or "采购" in text_lower):
                # 查找相关规则并匹配
                for rule in self.rules:
                    if rule.id == "R004" and rule.id not in matched_rules:
                        matched_rules.add(rule.id)
                        matches.append((rule, ["未招标", "委托"]))

        # 检查是否有财务违规迹象
        if "资金" in text_lower:
            if "套取" in text_lower or "虚列" in text_lower:
                for rule in self.rules:
                    if rule.id == "R001" and rule.id not in matched_rules:
                        matched_rules.add(rule.id)
                        matches.append((rule, ["套取资金", "虚列支出"]))

        return matches

    def match_patterns(self, text: str) -> List[Tuple[EnhancedAuditRule, List[re.Match]]]:
        """增强版正则模式匹配"""
        matches = []

        for (rule_id, pattern), compiled in self._pattern_cache.items():
            found = list(compiled.finditer(text))
            if found:
                rule = next((r for r in self.rules if r.id == rule_id), None)
                if rule:
                    matches.append((rule, found))

        return matches


class EnhancedEvidenceExtractor:
    """增强版证据提取器"""

    CONTEXT_WINDOW = 300

    def extract_evidence(self, text: str, keyword: str, context_size: int = None) -> Dict[str, Any]:
        """提取关键词相关的证据上下文"""
        context_size = context_size or self.CONTEXT_WINDOW
        evidence = {"keyword": keyword, "contexts": [], "positions": [], "count": 0}

        text_lower = text.lower()
        keyword_lower = keyword.lower()

        start = 0
        while True:
            pos = text_lower.find(keyword_lower, start)
            if pos == -1:
                break

            context_start = max(0, pos - context_size)
            context_end = min(len(text), pos + len(keyword) + context_size)

            context = text[context_start:context_end]

            evidence["contexts"].append(
                {
                    "text": context,
                    "position": pos,
                    "highlight_start": pos - context_start,
                    "highlight_end": pos - context_start + len(keyword),
                }
            )
            evidence["positions"].append(pos)
            evidence["count"] += 1

            start = pos + len(keyword)

        return evidence

    def extract_amounts(self, text: str) -> List[Dict[str, Any]]:
        """提取金额信息"""
        patterns = [
            r"(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*(万元|元|亿)",
            r"(¥|￥)\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)",
            r"人民币\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*(万元|元|亿)?",
            r"金额[:：]\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*(万元|元|亿)?",
        ]

        amounts = []
        for pattern in patterns:
            for match in re.finditer(pattern, text):
                amount_str = match.group(1).replace(",", "")
                try:
                    amount = float(amount_str)
                    if "万" in match.group(0):
                        amount *= 10000
                    elif "亿" in match.group(0):
                        amount *= 100000000

                    amounts.append(
                        {
                            "original": match.group(0),
                            "amount": amount,
                            "position": match.start(),
                            "context": text[max(0, match.start() - 100) : match.end() + 100],
                        }
                    )
                except ValueError:
                    continue

        return amounts

    def extract_dates(self, text: str) -> List[Dict[str, Any]]:
        """提取日期信息"""
        patterns = [
            r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?",
            r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})")",
            r"(\d{1,2})\s*月\s*(\d{1,2})\s*日",
            r"(\d{4}-\d{2}-\d{2})")",
        ]

        dates = []
        for pattern in patterns:
            for match in re.finditer(pattern, text):
                dates.append(
                    {
                        "original": match.group(0),
                        "position": match.start(),
                        "context": text[max(0, match.start() - 50) : match.end() + 50],
                    }
                )

        return dates


class EnhancedAuditAnalyzer:
    """增强版审计分析器"""

    def __init__(self, max_workers: int = 4):
        self.max_workers = max_workers
        self.rules = self._init_rules()
        self.rule_matcher = EnhancedRuleMatcher(self.rules)
        self.evidence_extractor = EnhancedEvidenceExtractor()
        self._progress_callback = None
        self.vector_db = VectorDB()  # 用于存储和检索审计知识

    def _init_rules(self) -> List[EnhancedAuditRule]:
        """初始化增强版审计规则库"""
        return [
            EnhancedAuditRule(
                id="R001",
                category="财务违规",
                keywords=["虚列支出", "套取资金", "虚报冒领", "骗取财政", "虚假发票", "虚构业务"],
                patterns=[
                    r"虚[列报].*?(\d+(?:\.\d+)?)\s*(万元|元)",
                    r"套取.*?资金.*?(\d+(?:\.\d+)?)\s*(万元|元)",
                    r"虚假.*?发票.*?(\d+(?:,\d{3})*(?:\.\d+)?)"),
                ],
                severity="重大",
                regulations=["《财政违法行为处罚处分条例》第六条", "《会计法》第九条"],
                suggestion="追回违规资金，依法依规处理相关责任人",
                confidence=0.9,
                examples=[
                    "虚列工程支出 100万元",
                    "套取财政资金 50万元",
                    "使用虚假发票报销"
                ]
            ),
            EnhancedAuditRule(
                id="R002",
                category="预算管理",
                keywords=["超预算", "无预算", "预算调整未经批准", "预算执行率低", "预算结余过大"],
                patterns=[
                    r"超预算.*?(\d+(?:\.\d+)?)\s*(万元|元|%)",
                    r"无预算.*?支出",
                    r"预算执行率.*?(\d+(?:\.\d+)?)%"),
                ],
                severity="重要",
                regulations=["《预算法》第五十七条", "《部门预算管理暂行办法》"],
                suggestion="规范预算编制和调整程序，加强预算执行管理",
                confidence=0.85,
                examples=[
                    "超预算支出 80万元",
                    "无预算列支办公费用",
                    "预算执行率仅为 30%"
                ]
            ),
            EnhancedAuditRule(
                id="R003",
                category="资产管理",
                keywords=[
                    "资产闲置",
                    "资产流失",
                    "未入账",
                    "账实不符",
                    "资产处置不规范",
                    "国有资产流失",
                ],
                patterns=[
                    r"资产.*?闲置.*?(\d+(?:\.\d+)?)\s*(万元|元)",
                    r"账实不符",
                    r"未入账.*?资产"),
                ],
                severity="重要",
                regulations=[
                    "《行政事业单位国有资产管理条例》",
                    "《事业单位国有资产管理暂行办法》",
                ],
                suggestion="加强资产管理，确保账实相符，规范资产处置程序",
                confidence=0.8,
                examples=[
                    "固定资产闲置 200万元",
                    "资产处置未按规定程序进行",
                    "账实不符金额 50万元"
                ]
            ),
            EnhancedAuditRule(
                id="R004",
                category="采购违规",
                keywords=[
                    "未招标",
                    "围标",
                    "串标",
                    "拆分项目规避招标",
                    "违规指定供应商",
                    "采购程序不规范",
                ],
                patterns=[
                    r"未[经行]?招标.*?采购",
                    r"拆分.*?项目.*?规避.*?招标",
                    r"(围标|串标)"),
                ],
                severity="重大",
                regulations=[
                    "《政府采购法》第七条",
                    "《招标投标法》第三条",
                    "《政府采购法实施条例》",
                ],
                suggestion="严格执行招标投标程序，规范采购行为",
                confidence=0.9,
                examples=[
                    "未招标采购工程服务",
                    "拆分项目规避招标",
                    "违规指定供应商"
                ]
            ),
            EnhancedAuditRule(
                id="R005",
                category="违反八项规定",
                keywords=[
                    "违规发放津补贴",
                    "违规吃喝",
                    "公款旅游",
                    "超标接待",
                    "违规用车",
                    "违规收送礼品",
                ],
                patterns=[
                    r"违规.*?发放.*?津补贴",
                    r"公款.*?旅游",
                    r"超标.*?接待",
                    r"违规.*?吃喝"),
                ],
                severity="重大",
                regulations=["《中央八项规定精神及实施细则》", "《党政机关厉行节约反对浪费条例》"],
                suggestion="清退违规费用，追究相关责任，严格执行八项规定",
                confidence=0.95,
                examples=[
                    "违规发放节日津补贴",
                    "公款旅游费用报销",
                    "超标接待费用" 
                ]
            ),
            # 新增更多规则...
        ]

    def set_progress_callback(self, callback):
        """设置进度回调函数"""
        self._progress_callback = callback

    def _report_progress(self, current: int, total: int, message: str = ""):
        """报告处理进度"""
        if self._progress_callback:
            self._progress_callback(
                {
                    "current": current,
                    "total": total,
                    "percent": round(current / total * 100, 1) if total > 0 else 0,
                    "message": message,
                }
            )

    def analyze(
        self, parsed_data: Dict[str, Any], project_name: str, audit_target: str, audit_period: str
    ) -> Dict[str, Any]:
        """增强版审计分析"""
        start_time = time.time()

        all_text = self._extract_all_text(parsed_data)
        issues = []

        # 并行处理规则匹配
        with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # 并行执行关键词匹配和模式匹配
            future_keyword = executor.submit(self.rule_matcher.match_keywords, all_text)
            future_pattern = executor.submit(self.rule_matcher.match_patterns, all_text)

            keyword_matches = future_keyword.result()
            pattern_matches = future_pattern.result()

        processed_rules = set()

        for rule, found_keywords in keyword_matches:
            if rule.id in processed_rules:
                continue
            processed_rules.add(rule.id)

            issue = self._create_issue_from_keywords(rule, found_keywords, all_text, project_name)
            issues.append(issue)

        for rule, matches in pattern_matches:
            if rule.id in processed_rules:
                for issue in issues:
                    if issue.issue_id.startswith(rule.id):
                        for match in matches:
                            if match.group(0) not in issue.evidence:
                                issue.evidence.append(match.group(0))
                continue

            processed_rules.add(rule.id)
            issue = self._create_issue_from_patterns(rule, matches, all_text, project_name)
            issues.append(issue)

        # 并行提取金额和日期
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            future_amounts = executor.submit(self.evidence_extractor.extract_amounts, all_text)
            future_dates = executor.submit(self.evidence_extractor.extract_dates, all_text)

            amounts = future_amounts.result()
            dates = future_dates.result()

        # 使用大模型进行深度分析
        llm_analysis = None
        try:
            # 限制文本长度，提高大模型分析速度
            truncated_text = all_text[:10000] if len(all_text) > 10000 else all_text
            llm_analysis = self._get_enhanced_llm_analysis(
                issues, project_name, audit_target, audit_period, truncated_text
            )
        except Exception as e:
            logger.error(f"LLM analysis error: {e}")

        # 对问题进行排序
        issues.sort(
            key=lambda x: (
                0 if x.severity == "重大" else 1 if x.severity == "重要" else 2,
                -x.confidence,
                -x.match_score,
            )
        )

        processing_time = time.time() - start_time

        result = {
            "project_name": project_name,
            "audit_target": audit_target,
            "audit_period": audit_period,
            "issues": [self._issue_to_dict(i) for i in issues],
            "total_issues": len(issues),
            "severity_stats": {
                "重大": len([i for i in issues if i.severity == "重大"]),
                "重要": len([i for i in issues if i.severity == "重要"]),
                "一般": len([i for i in issues if i.severity == "一般"]),
            },
            "extracted_amounts": amounts[:20],
            "extracted_dates": dates[:20],
            "analysis_stats": {
                "text_length": len(all_text),
                "rules_matched": len(processed_rules),
                "processing_time": round(processing_time, 2),
                "parallel_processing": True,
                "llm_analysis": bool(llm_analysis),
            },
        }

        if llm_analysis:
            result["llm_analysis"] = llm_analysis

        return result

    def _get_enhanced_llm_analysis(
        self, 
        issues: List[EnhancedAuditIssue],
        project_name: str, 
        audit_target: str, 
        audit_period: str, 
        all_text: str
    ) -> str:
        """增强版大模型分析"""
        # 限制问题数量，提高分析效率
        max_issues = 30
        limited_issues = issues[:max_issues]

        # 按严重程度分组问题
        severity_groups = {"重大": [], "重要": [], "一般": []}
        for issue in limited_issues:
            if issue.severity in severity_groups:
                severity_groups[issue.severity].append(issue)

        # 构建提示词
        prompt = f"""你是一名专业的审计专家，负责对审计分析结果进行深度分析和总结。

审计项目：{project_name}
审计对象：{audit_target}
审计期间：{audit_period}

请根据以下发现的审计问题和原始文本，进行综合分析：

## 发现的审计问题：
"""

        # 按严重程度排序输出问题
        for severity in ["重大", "重要", "一般"]:
            if severity_groups[severity]:
                prompt += f"\n【{severity}问题】\n"
                for i, issue in enumerate(severity_groups[severity], 1):
                    prompt += f"{i}. 类别：{issue.category}"
                    prompt += f"\n   描述：{issue.description}"
                    prompt += f"\n   依据：{', '.join(issue.regulations[:2])}"
                    prompt += f"\n   置信度：{issue.confidence:.2f}"
                    prompt += "\n"

        if len(issues) > max_issues:
            prompt += f"... 等共{len(issues)}个问题\n\n"

        prompt += f"""

## 原始文本片段：
{all_text[:2000]}...

请提供以下分析：
1. 综合评价：对审计发现的问题进行整体评价，分析问题的严重程度和影响范围
2. 问题关联：分析不同问题之间的关联关系，是否存在系统性问题
3. 风险评估：评估这些问题可能带来的风险和后果
4. 改进建议：基于发现的问题，提出具体的改进措施和建议
5. 优先级建议：对需要优先处理的问题进行排序
6. 合规建议：针对发现的问题，提供具体的合规建议和整改方案
7. 潜在问题：基于原始文本，识别可能存在但尚未被规则引擎发现的潜在问题

请提供专业、客观、全面的分析，使用中文回答，控制在1500字以内。
"""

        # 尝试使用不同的模型，优先使用本地模型
        models = ["ollama-qwen3-8b", "ollama-llama3", "ollama-phi3", "openai-gpt4o", "moonshot-v1-8k"]

        for model in models:
            try:
                # 优化提示词，减少Token使用
                messages = [
                    {
                        "role": "system",
                        "content": "你是一名专业的审计专家，精通审计法规和实务，能够提供专业的审计分析和建议。请基于审计准则和法规要求，提供详细、准确的分析报告。",
                    },
                    {"role": "user", "content": prompt},
                ]

                # 控制生成参数，提高速度和质量
                result = llm_manager.chat(model, messages, temperature=0.1, max_tokens=2000)
                return result
            except Exception as e:
                logger.error(f"Model {model} error: {e}")
                continue

        # 如果所有模型都失败，返回默认分析
        return "AI分析暂时不可用，已使用规则引擎进行分析。请检查大模型配置或网络连接。"

    def _extract_all_text(self, parsed_data: Dict) -> str:
        """提取所有文本内容"""
        texts = []
        total_length = 0
        max_total_length = 1000000  # 限制总文本长度为1MB

        def add_text(text):
            nonlocal total_length
            if total_length + len(text) <= max_total_length:
                texts.append(text)
                total_length += len(text)
                return True
            else:
                # 截取部分文本
                remaining = max_total_length - total_length
                if remaining > 0:
                    texts.append(text[:remaining])
                    total_length = max_total_length
                return False

        # 处理文档
        for doc in parsed_data.get("documents", []):
            text = doc.get("text", "")
            if not add_text(text):
                break

        # 处理文本
        for txt in parsed_data.get("texts", []):
            if isinstance(txt, dict):
                text = txt.get("text", "")
            else:
                text = str(txt)
            if not add_text(text):
                break

        # 处理OCR结果
        for ocr_result in parsed_data.get("ocr_results", []):
            text = ocr_result.get("text", "")
            if not add_text(text):
                break

        return "\n".join(texts)

    def _create_issue_from_keywords(
        self, rule: EnhancedAuditRule, keywords: List[str], text: str, project_name: str
    ) -> EnhancedAuditIssue:
        """从关键词匹配创建问题"""
        evidence = []
        contexts = []

        for keyword in keywords:
            ev = self.evidence_extractor.extract_evidence(text, keyword)
            evidence.extend([c["text"] for c in ev["contexts"][:3]])
            contexts.extend(ev["contexts"][:2])

        # 计算置信度
        confidence = rule.confidence * (len(keywords) / len(rule.keywords))

        return EnhancedAuditIssue(
            issue_id=f"{rule.id}-{hashlib.md5(str(keywords).encode()).hexdigest()[:6]}",
            category=rule.category,
            description=f"发现关键词：{', '.join(keywords[:3])}",
            severity=rule.severity,
            evidence=evidence[:5],
            regulations=rule.regulations,
            suggestion=rule.suggestion,
            match_score=len(keywords) / len(rule.keywords),
            confidence=confidence,
            context=contexts[0]["text"] if contexts else "",
            rule_id=rule.id,
        )

    def _create_issue_from_patterns(
        self, rule: EnhancedAuditRule, matches: List[re.Match], text: str, project_name: str
    ) -> EnhancedAuditIssue:
        """从模式匹配创建问题"""
        evidence = [m.group(0) for m in matches[:5]]

        # 计算置信度
        confidence = rule.confidence * min(1.0, len(matches) * 0.3)

        return EnhancedAuditIssue(
            issue_id=f"{rule.id}-{hashlib.md5(str(evidence).encode()).hexdigest()[:6]}",
            category=rule.category,
            description=f"发现匹配模式：{matches[0].group(0)[:50]}...",
            severity=rule.severity,
            evidence=evidence,
            regulations=rule.regulations,
            suggestion=rule.suggestion,
            match_score=len(matches) * 0.5,
            confidence=confidence,
            context=text[max(0, matches[0].start() - 150) : matches[0].end() + 150],
            rule_id=rule.id,
        )

    def _issue_to_dict(self, issue: EnhancedAuditIssue) -> Dict:
        """将问题对象转换为字典"""
        return {
            "issue_id": issue.issue_id,
            "category": issue.category,
            "description": issue.description,
            "severity": issue.severity,
            "evidence": issue.evidence,
            "regulations": issue.regulations,
            "suggestion": issue.suggestion,
            "match_score": issue.match_score,
            "confidence": issue.confidence,
            "location": issue.location,
            "amount": issue.amount,
            "context": issue.context[:500] if issue.context else "",
            "rule_id": issue.rule_id,
            "model_analysis": issue.model_analysis,
        }

    def analyze_financial_data(self, financial_data: Dict) -> List[Dict]:
        """分析财务数据，查找异常"""
        issues = []

        for key, value in financial_data.items():
            if isinstance(value, dict):
                amount = value.get("sum", 0) or value.get("amount", 0)
                if amount < 0:
                    issues.append(
                        {
                            "category": "财务数据异常",
                            "description": f"{key} 出现负值: {amount}",
                            "severity": "重要",
                            "evidence": [f"金额: {amount}"],
                            "confidence": 0.95,
                        }
                    )
            elif isinstance(value, (int, float)) and value < 0:
                issues.append(
                    {
                        "category": "财务数据异常",
                        "description": f"{key} 出现负值: {value}",
                        "severity": "重要",
                        "evidence": [f"金额: {value}"],
                        "confidence": 0.95,
                    }
                )

        return issues

    def train_model_with_feedback(self, feedback_data: Dict):
        """使用用户反馈训练模型"""
        """
        实现模型训练逻辑：
        1. 收集用户反馈数据
        2. 更新规则置信度
        3. 优化关键词和模式
        4. 存储训练结果
        """
        pass


# 全局增强版审计分析器实例
enhanced_analyzer = EnhancedAuditAnalyzer()
