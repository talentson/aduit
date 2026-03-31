"""
增强版审计分析服务
集成知识库检索、RAG和大模型，提供专业的审计问题识别能力
"""

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from collections import Counter
import jieba
import numpy as np

from app.core.logger import logger


class AuditKnowledgeLoader:
    """审计知识库加载器"""

    def __init__(self):
        self.data_path = Path("app/data/knowledge_index.json")
        self.knowledge_data = self._load_knowledge()

    def _load_knowledge(self) -> Dict[str, Any]:
        """加载知识库数据"""
        try:
            if self.data_path.exists():
                with open(self.data_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    logger.info(f"知识库加载成功: {len(data.get('audit_regulations', []))} 条法规, "
                               f"{len(data.get('audit_issues', []))} 条问题, "
                               f"{len(data.get('audit_cases', []))} 个案例")
                    return data
        except Exception as e:
            logger.error(f"加载知识库失败: {e}")
        return {
            "audit_regulations": [],
            "audit_issues": [],
            "audit_cases": [],
            "industry_knowledge": {}
        }

    def get_regulations(self) -> List[Dict[str, Any]]:
        """获取所有法规"""
        return self.knowledge_data.get("audit_regulations", [])

    def get_issues(self) -> List[Dict[str, Any]]:
        """获取所有问题"""
        return self.knowledge_data.get("audit_issues", [])

    def get_cases(self) -> List[Dict[str, Any]]:
        """获取所有案例"""
        return self.knowledge_data.get("audit_cases", [])

    def get_industry_knowledge(self) -> Dict[str, Any]:
        """获取行业知识"""
        return self.knowledge_data.get("industry_knowledge", {})

    def match_issues_by_keywords(self, keywords: List[str], top_k: int = 10) -> List[Dict[str, Any]]:
        """根据关键词匹配问题"""
        issues = self.get_issues()
        scored_issues = []

        for issue in issues:
            issue_keywords = issue.get("keywords", [])
            matched = [kw for kw in keywords if kw in issue_keywords]
            if matched:
                score = len(matched) / len(issue_keywords)
                scored_issues.append({
                    **issue,
                    "matched_keywords": matched,
                    "match_score": score
                })

        scored_issues.sort(key=lambda x: x["match_score"], reverse=True)
        return scored_issues[:top_k]

    def get_regulation_for_issue(self, issue_category: str) -> List[Dict[str, Any]]:
        """获取问题对应的法规"""
        regulations = self.get_regulations()
        matched_regs = []

        for reg in regulations:
            related_issues = reg.get("related_issues", [])
            if any(issue_category.startswith(r.lower()) or r.lower() in issue_category.lower()
                   for r in related_issues):
                matched_regs.append(reg)

        if not matched_regs:
            for reg in regulations:
                content = reg.get("content", "")
                key_points = reg.get("key_points", [])
                if any(kp.lower() in issue_category.lower() for kp in key_points):
                    matched_regs.append(reg)

        return matched_regs[:3]


class AuditTextPreprocessor:
    """审计文档文本预处理器"""

    def __init__(self):
        self.stopwords = self._load_stopwords()
        jieba.initialize()

    def _load_stopwords(self) -> set:
        """加载停用词"""
        return {
            "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一", "一个",
            "上", "也", "很", "到", "说", "要", "去", "你", "会", "着", "没有", "看", "好",
            "自己", "这", "那", "以", "于", "被", "对", "等", "与", "其", "而", "及", "或",
            "及", "把", "给", "让", "向", "往", "从", "自", "当", "由", "为", "而且", "但是"
        }

    def extract_keywords(self, text: str, top_k: int = 20) -> List[Tuple[str, float]]:
        """提取关键词"""
        words = jieba.cut(text)
        word_freq = Counter()

        for word in words:
            if len(word) >= 2 and word not in self.stopwords:
                if re.match(r'^[\u4e00-\u9fa5a-zA-Z0-9]+$', word):
                    word_freq[word] += 1

        total = sum(word_freq.values())
        if total == 0:
            return []

        keywords = [(w, f / total) for w, f in word_freq.most_common(top_k * 2)]
        keywords.sort(key=lambda x: x[1], reverse=True)
        return keywords[:top_k]

    def extract_amounts(self, text: str) -> List[Dict[str, Any]]:
        """提取金额信息"""
        patterns = [
            (r"(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*(?:万元|万)", 1e4),
            (r"(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*(?:亿元|亿)", 1e8),
            (r"(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*(?:元|人民币)", 1),
            (r"¥\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)", 1),
        ]

        amounts = []
        for pattern, multiplier in patterns:
            for match in re.finditer(pattern, text):
                amount_str = match.group(1).replace(",", "")
                try:
                    amount = float(amount_str) * multiplier
                    amounts.append({
                        "original": match.group(0),
                        "amount": amount,
                        "position": match.start(),
                        "context": text[max(0, match.start() - 30):match.end() + 30]
                    })
                except ValueError:
                    continue

        return amounts

    def extract_dates(self, text: str) -> List[Dict[str, Any]]:
        """提取日期信息"""
        patterns = [
            r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?",
            r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})",
        ]

        dates = []
        for pattern in patterns:
            for match in re.finditer(pattern, text):
                dates.append({
                    "original": match.group(0),
                    "year": int(match.group(1)),
                    "month": int(match.group(2)),
                    "day": int(match.group(3)) if len(match.groups()) >= 3 else 1,
                    "position": match.start()
                })

        return dates

    def normalize_text(self, text: str) -> str:
        """文本规范化"""
        text = re.sub(r'\s+', ' ', text)
        text = re.sub(r'\n+', '\n', text)
        return text.strip()

    def split_sentences(self, text: str) -> List[str]:
        """分割句子"""
        sentences = re.split(r'[。！？；\n]', text)
        return [s.strip() for s in sentences if s.strip()]


class AuditRuleMatcher:
    """增强版审计规则匹配器"""

    def __init__(self, knowledge_loader: AuditKnowledgeLoader):
        self.knowledge_loader = knowledge_loader
        self.rules = self._build_rules()

    def _build_rules(self) -> List[Dict[str, Any]]:
        """构建匹配规则"""
        rules = []
        issues = self.knowledge_loader.get_issues()

        for issue in issues:
            keywords = issue.get("keywords", [])
            patterns = []

            for kw in keywords:
                if len(kw) >= 2:
                    escaped_kw = re.escape(kw)
                    patterns.append({
                        "pattern": re.compile(escaped_kw, re.IGNORECASE),
                        "keyword": kw
                    })
                    if len(kw) > 3:
                        for i in range(len(kw) - 1):
                            partial_kw = kw[i:i+3]
                            if partial_kw not in self.knowledge_loader.stopwords if hasattr(self.knowledge_loader, 'stopwords') else True:
                                patterns.append({
                                    "pattern": re.compile(re.escape(partial_kw), re.IGNORECASE),
                                    "keyword": partial_kw
                                })

            if patterns:
                rules.append({
                    "id": issue.get("id"),
                    "category": issue.get("category"),
                    "severity": issue.get("severity"),
                    "keywords": keywords,
                    "patterns": patterns,
                    "description": issue.get("description"),
                    "regulations": issue.get("regulations", []),
                    "suggestion": issue.get("suggestion", "")
                })

        return rules

    def match(self, text: str) -> List[Dict[str, Any]]:
        """匹配文本中的审计问题"""
        text_lower = text.lower()
        matches = []

        for rule in self.rules:
            matched_keywords = []
            matched_positions = []
            full_keyword_matches = 0

            for pattern_info in rule["patterns"]:
                pattern = pattern_info["pattern"]
                keyword = pattern_info["keyword"]

                for match in pattern.finditer(text):
                    if match.group(0) not in matched_keywords:
                        matched_keywords.append(match.group(0))
                        full_keyword_matches += 1

                    matched_positions.append({
                        "position": match.start(),
                        "end": match.end(),
                        "matched": match.group(0)
                    })

            if matched_keywords:
                confidence = min(len(matched_keywords) / len(rule["keywords"]) * 1.5, 1.0)
                if full_keyword_matches >= 2:
                    confidence = min(confidence + 0.2, 1.0)

                matches.append({
                    "rule_id": rule["id"],
                    "category": rule["category"],
                    "severity": rule["severity"],
                    "matched_keywords": list(set(matched_keywords)),
                    "match_count": len(matched_keywords),
                    "positions": matched_positions,
                    "description": rule["description"],
                    "regulations": rule["regulations"],
                    "suggestion": rule["suggestion"],
                    "confidence": confidence
                })

        matches.sort(key=lambda x: (x["confidence"], x["match_count"]), reverse=True)
        return matches


class AuditPromptEngineer:
    """审计提示词工程师"""

    FEWSHOT_EXAMPLES = """
## 典型审计问题分析示例

### 示例1：虚列支出套取资金
输入文本："某县财政局以虚列农村公路建设项目的方式，套取专项资金1200万元，其中800万元用于弥补行政经费，400万元用于发放津补贴。"
分析：
- 发现违规行为：虚列工程项目
- 涉及金额：1200万元
- 资金去向：行政经费和津补贴
- 违规类型：套取专项资金、违规发放津补贴
- 严重程度：重大
- 法规依据：《财政违法行为处罚处分条例》第六条、《会计法》第九条
- 处理建议：追回违规资金，收缴财政，上缴国库

### 示例2：违规采购规避招标
输入文本："某高校为规避公开招标，将原本预算1500万元的设备采购项目拆分为5个采购项目，每个项目金额均在公开招标限额以下。"
分析：
- 发现违规行为：拆分项目规避招标
- 涉及金额：1500万元
- 违规类型：采购程序违规
- 严重程度：重大
- 法规依据：《政府采购法》第七条、《招标投标法》第三条
- 处理建议：责令改正，重新开展采购活动

### 示例3：违规发放津补贴
输入文本："某国有企业以绩效考核、业务奖励等名义，违规向领导班子成员发放津补贴共计380万元。"
分析：
- 发现违规行为：违规发放津补贴
- 涉及金额：380万元
- 违规类型：违反中央八项规定
- 严重程度：重大
- 法规依据：《违规发放津贴补贴行为处分规定》
- 处理建议：收缴违规发放资金，追究责任
"""

    SYSTEM_PROMPT = """你是一名资深审计专家，精通各类审计法规和实务操作。你能够：
1. 准确识别文本中的审计违规问题
2. 根据法规条文定性违规行为
3. 评估问题的严重程度（重大、重要、一般）
4. 提出切实可行的整改建议

请严格按照以下格式分析审计资料："""

    ISSUE_TEMPLATE = """
## 审计问题识别结果

### 问题概要
- **审计项目**：{project_name}
- **被审计单位**：{audit_target}
- **审计期间**：{audit_period}
- **发现违规问题数**：{issue_count} 个
  - 重大问题：{major_count} 个
  - 重要问题：{important_count} 个
  - 一般问题：{general_count} 个

### 详细问题分析

{issues_detail}

### 综合评价
{overall_assessment}

### 风险提示
{risk_alerts}

### 整改建议
{rectification_suggestions}

### 法规定性
{legal_basis}
"""

    @classmethod
    def build_analysis_prompt(
        cls,
        document_text: str,
        matched_issues: List[Dict[str, Any]],
        project_name: str = "",
        audit_target: str = "",
        audit_period: str = ""
    ) -> str:
        """构建分析提示词"""

        issues_detail = []
        has_issues = matched_issues and len(matched_issues) > 0

        if has_issues:
            for i, issue in enumerate(matched_issues[:10], 1):
                positions = issue.get("positions", [])[:3]
                contexts = []
                for pos in positions:
                    context = document_text[max(0, pos["position"]-20):min(len(document_text), pos["end"]+50)]
                    contexts.append(context)

                issues_detail.append(f"""
#### 问题{i}：{issue['category']}
- **严重程度**：{issue['severity']}
- **置信度**：{issue['confidence']:.2f}
- **匹配关键词**：{', '.join(issue['matched_keywords'][:5])}
- **问题描述**：{issue['description']}
- **证据摘要**：{' | '.join(contexts[:2]) if contexts else '无具体位置信息'}
- **法规依据**：{', '.join(issue['regulations'][:2]) if issue['regulations'] else '待核实'}
- **整改建议**：{issue['suggestion']}
""")

        major_count = sum(1 for i in matched_issues if i.get("severity") == "重大") if has_issues else 0
        important_count = sum(1 for i in matched_issues if i.get("severity") == "重要") if has_issues else 0
        general_count = sum(1 for i in matched_issues if i.get("severity") == "一般") if has_issues else 0

        prompt = f"""你是一名资深审计专家，负责分析审计资料并识别违规问题。

{cls.FEWSHOT_EXAMPLES}

---

## 待分析审计资料

**项目信息**：
- 项目名称：{project_name or '未指定'}
- 被审计单位：{audit_target or '未指定'}
- 审计期间：{audit_period or '未指定'}

**文档内容**：
{document_text[:4000]}{'...(文档过长已截断)' if len(document_text) > 4000 else ''}

---

## 已通过规则匹配发现的问题
"""

        if has_issues:
            prompt += f"""
已发现 **{len(matched_issues)}** 个问题：
- 重大问题：{major_count} 个
- 重要问题：{important_count} 个
- 一般问题：{general_count} 个

{''.join(issues_detail)}

---

{cls.SYSTEM_PROMPT}

请基于以上规则匹配结果，结合文档内容，提供：
1. **综合评价**：对审计发现的问题进行整体评价
2. **风险提示**：指出最严重、最紧迫的问题
3. **整改建议**：针对每个重大问题提出具体整改措施
4. **法规定性**：补充相关的法规依据

请用中文回答，格式规范，专业客观。
"""
        else:
            prompt += f"""
**规则匹配未发现明确问题**，但请根据以下内容进行深度分析：

请仔细阅读文档内容，识别潜在的审计违规问题，包括：
1. 财务收支方面的违规行为
2. 违反中央八项规定精神的问题
3. 采购和招投标方面的违规
4. 专项资金使用问题
5. 资产管理问题

请用中文回答，格式规范，专业客观。
"""

        return prompt


class EnhancedAuditAnalyzer:
    """增强版审计分析器"""

    def __init__(self):
        self.knowledge_loader = AuditKnowledgeLoader()
        self.text_preprocessor = AuditTextPreprocessor()
        self.rule_matcher = AuditRuleMatcher(self.knowledge_loader)
        self.prompt_engineer = AuditPromptEngineer()
        logger.info("增强版审计分析器初始化完成")

    def analyze(
        self,
        document_text: str,
        project_name: str = "",
        audit_target: str = "",
        audit_period: str = ""
    ) -> Dict[str, Any]:
        """
        分析审计文档

        Args:
            document_text: 文档文本内容
            project_name: 项目名称
            audit_target: 被审计单位
            audit_period: 审计期间

        Returns:
            分析结果字典
        """
        start_time = time.time()

        normalized_text = self.text_preprocessor.normalize_text(document_text)

        keywords = self.text_preprocessor.extract_keywords(normalized_text, top_k=30)
        amounts = self.text_preprocessor.extract_amounts(normalized_text)
        dates = self.text_preprocessor.extract_dates(normalized_text)

        matched_issues = self.rule_matcher.match(normalized_text)

        sentences = self.text_preprocessor.split_sentences(normalized_text)

        matched_by_keyword = []
        if keywords:
            kw_list = [k[0] for k in keywords[:15]]
            matched_by_keyword = self.knowledge_loader.match_issues_by_keywords(kw_list, top_k=5)

        issue_categories = Counter([i["category"].split("-")[0] for i in matched_issues])
        top_categories = issue_categories.most_common(5)

        processing_time = time.time() - start_time

        result = {
            "project_name": project_name,
            "audit_target": audit_target,
            "audit_period": audit_period,
            "statistics": {
                "total_issues_found": len(matched_issues),
                "major_issues": sum(1 for i in matched_issues if i.get("severity") == "重大"),
                "important_issues": sum(1 for i in matched_issues if i.get("severity") == "重要"),
                "general_issues": sum(1 for i in matched_issues if i.get("severity") == "一般"),
                "keywords_count": len(keywords),
                "amounts_count": len(amounts),
                "dates_count": len(dates),
                "sentences_count": len(sentences),
                "processing_time": round(processing_time, 2)
            },
            "top_issue_categories": top_categories,
            "extracted_keywords": [{"keyword": k, "score": s} for k, s in keywords[:20]],
            "extracted_amounts": amounts[:20],
            "extracted_dates": dates[:10],
            "matched_issues": matched_issues[:15],
            "keyword_matched_issues": matched_by_keyword,
            "analysis_prompt": self.prompt_engineer.build_analysis_prompt(
                normalized_text,
                matched_issues,
                project_name,
                audit_target,
                audit_period
            )
        }

        return result

    def get_llm_analysis(
        self,
        analysis_result: Dict[str, Any],
        llm_manager
    ) -> str:
        """使用大模型进行深度分析"""
        try:
            prompt = analysis_result.get("analysis_prompt", "")
            if not prompt:
                return "无法生成分析：缺少提示词"

            models = ["ollama-qwen3-8b", "ollama-llama3", "deepseek-chat", "openai-gpt4o"]

            for model_name in models:
                try:
                    result = llm_manager.generate(
                        model_name,
                        prompt,
                        temperature=0.3,
                        max_tokens=2000
                    )
                    if result and len(result) > 50:
                        return result
                except Exception as e:
                    logger.warning(f"模型 {model_name} 调用失败: {e}")
                    continue

            return "AI深度分析暂时不可用，请检查大模型配置。"

        except Exception as e:
            logger.error(f"LLM分析失败: {e}")
            return f"AI分析失败: {str(e)}"

    def generate_full_report(
        self,
        analysis_result: Dict[str, Any],
        llm_analysis: str = ""
    ) -> str:
        """生成完整审计报告"""
        stats = analysis_result.get("statistics", {})
        issues = analysis_result.get("matched_issues", [])

        report = f"""
# 审计分析报告

## 项目信息
- 项目名称：{analysis_result.get('project_name', '未指定')}
- 被审计单位：{analysis_result.get('audit_target', '未指定')}
- 审计期间：{analysis_result.get('audit_period', '未指定')}
- 分析时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

## 统计摘要
- 发现违规问题：**{stats.get('total_issues_found', 0)}** 个
  - 重大问题：{stats.get('major_issues', 0)} 个
  - 重要问题：{stats.get('important_issues', 0)} 个
  - 一般问题：{stats.get('general_issues', 0)} 个
- 提取关键词：{stats.get('keywords_count', 0)} 个
- 涉及金额条目：{stats.get('amounts_count', 0)} 条
- 分析耗时：{stats.get('processing_time', 0)} 秒

## 主要违规类别
"""

        top_cats = analysis_result.get("top_issue_categories", [])
        for cat, count in top_cats:
            report += f"- **{cat}**：{count} 个问题\n"

        report += """
## 详细问题列表

| 序号 | 违规类别 | 严重程度 | 置信度 | 涉及关键词 | 法规依据 |
|------|----------|----------|--------|------------|----------|
"""

        for i, issue in enumerate(issues, 1):
            report += f"| {i} | {issue.get('category', '')} | {issue.get('severity', '')} | {issue.get('confidence', 0):.2f} | {', '.join(issue.get('matched_keywords', [])[:3])} | {', '.join(issue.get('regulations', [])[:2]) if issue.get('regulations') else '待核实'} |\n"

        if llm_analysis:
            report += f"""
## AI深度分析

{llm_analysis}
"""

        report += """
## 整改建议

"""

        major_issues = [i for i in issues if i.get("severity") == "重大"][:3]
        for i, issue in enumerate(major_issues, 1):
            report += f"### {i}. {issue.get('category', '')}\n"
            report += f"- **问题描述**：{issue.get('description', '')}\n"
            report += f"- **整改建议**：{issue.get('suggestion', '')}\n"
            report += f"- **法规依据**：{', '.join(issue.get('regulations', [])) if issue.get('regulations') else '待核实'}\n\n"

        report += f"""
---
*本报告由审计系统自动生成，分析耗时 {stats.get('processing_time', 0)} 秒*
"""

        return report


import time
from datetime import datetime


_enhanced_analyzer: Optional[EnhancedAuditAnalyzer] = None


def get_enhanced_analyzer() -> EnhancedAuditAnalyzer:
    """获取增强版审计分析器单例"""
    global _enhanced_analyzer
    if _enhanced_analyzer is None:
        _enhanced_analyzer = EnhancedAuditAnalyzer()
    return _enhanced_analyzer
