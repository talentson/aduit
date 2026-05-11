import concurrent.futures
import hashlib
import re
import time
from typing import Any, Dict, List

from app.audit.rule_engine import AuditRule, RuleMatcher, get_default_rules
from app.audit.result_aggregator import AuditIssue
from app.audit.evidence_extractor import EvidenceExtractor
from app.core.logger import logger
from app.services.llm import llm_manager


class OptimizedAuditAnalyzer:
    """优化版审计分析器 - 高效发现审计问题"""

    def __init__(self, max_workers: int = 4):
        self.max_workers = max_workers
        self.rules = get_default_rules()
        self.rule_matcher = RuleMatcher(self.rules)
        self.evidence_extractor = EvidenceExtractor()
        self._progress_callback = None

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
        """分析审计资料，查找问题（优化版）"""
        start_time = time.time()

        all_text = self._extract_all_text(parsed_data)
        issues = []

        with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as executor:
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

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            future_amounts = executor.submit(self.evidence_extractor.extract_amounts, all_text)
            future_dates = executor.submit(self.evidence_extractor.extract_dates, all_text)

            amounts = future_amounts.result()
            dates = future_dates.result()

        issues.sort(
            key=lambda x: (
                0 if x.severity == "重大" else 1 if x.severity == "重要" else 2,
                -x.match_score,
            )
        )

        llm_analysis = None
        try:
            truncated_text = all_text[:5000] if len(all_text) > 5000 else all_text
            llm_analysis = self._get_llm_analysis(
                issues, project_name, audit_target, audit_period, truncated_text
            )
        except Exception as e:
            logger.error(f"LLM analysis error: {e}")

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
                "一�?: len([i for i in issues if i.severity == "一�?]),
            },
            "extracted_amounts": amounts[:20],
            "extracted_dates": dates[:20],
            "analysis_stats": {
                "text_length": len(all_text),
                "rules_matched": len(processed_rules),
                "processing_time": round(processing_time, 2),
                "parallel_processing": True,
            },
        }

        if llm_analysis:
            result["llm_analysis"] = llm_analysis

        return result

    def _get_llm_analysis(
        self,
        issues: List[AuditIssue],
        project_name: str,
        audit_target: str,
        audit_period: str,
        all_text: str,
    ) -> str:
        """使用大模型进行深度分�?""
        max_issues = 20
        limited_issues = issues[:max_issues]

        severity_groups = {"重大": [], "重要": [], "一�?: []}
        for issue in limited_issues:
            if issue.severity in severity_groups:
                severity_groups[issue.severity].append(issue)

        prompt = f"""你是一名专业的审计专家，负责对审计分析结果进行深度分析和总结�?
审计项目：{project_name}
审计对象：{audit_target}
审计期间：{audit_period}

请根据以下发现的审计问题，进行综合分析：

"""

        for severity in ["重大", "重要", "一�?]:
            if severity_groups[severity]:
                prompt += f"【{severity}问题】\n"
                for i, issue in enumerate(severity_groups[severity], 1):
                    prompt += f"{i}. 类别：{issue.category}"
                    prompt += f"\n   描述：{issue.description}"
                    prompt += f"\n   依据：{', '.join(issue.regulations[:2])}"
                    prompt += "\n"

        if len(issues) > max_issues:
            prompt += f"... 等共{len(issues)}个问题\n\n"

        prompt += """
请提供以下分析：
1. 综合评价：对审计发现的问题进行整体评价，分析问题的严重程度和影响范围
2. 问题关联：分析不同问题之间的关联关系，是否存在系统性问�?3. 风险评估：评估这些问题可能带来的风险和后�?4. 改进建议：基于发现的问题，提出具体的改进措施和建�?5. 优先级建议：对需要优先处理的问题进行排序
6. 合规建议：针对发现的问题，提供具体的合规建议和整改方�?
请提供专业、客观、全面的分析，使用中文回答，控制�?00字以内�?"""

        models = ["ollama-qwen3-8b", "ollama-llama3", "ollama-phi3", "openai-gpt4o"]

        for model in models:
            try:
                messages = [
                    {
                        "role": "system",
                        "content": "你是一名专业的审计专家，精通审计法规和实务，能够提供专业的审计分析和建议。请基于审计准则和法规要求，提供详细、准确的分析报告�?,
                    },
                    {"role": "user", "content": prompt},
                ]

                result = llm_manager.chat(model, messages, temperature=0.2, max_tokens=1500)
                return result
            except Exception as e:
                logger.error(f"Model {model} error: {e}")
                continue

        return "AI分析暂时不可用，已使用规则引擎进行分析。请检查大模型配置或网络连接�?

    def _extract_all_text(self, parsed_data: Dict) -> str:
        """提取所有文本内�?""
        texts = []
        total_length = 0
        max_total_length = 500000

        def add_text(text):
            nonlocal total_length
            if total_length + len(text) <= max_total_length:
                texts.append(text)
                total_length += len(text)
                return True
            else:
                remaining = max_total_length - total_length
                if remaining > 0:
                    texts.append(text[:remaining])
                    total_length = max_total_length
                return False

        for doc in parsed_data.get("documents", []):
            text = doc.get("text", "")
            if not add_text(text):
                break

        for txt in parsed_data.get("texts", []):
            if isinstance(txt, dict):
                text = txt.get("text", "")
            else:
                text = str(txt)
            if not add_text(text):
                break

        for ocr_result in parsed_data.get("ocr_results", []):
            text = ocr_result.get("text", "")
            if not add_text(text):
                break

        return "\n".join(texts)

    def _create_issue_from_keywords(
        self, rule: AuditRule, keywords: List[str], text: str, project_name: str
    ) -> AuditIssue:
        """从关键词匹配创建问题"""
        evidence = []
        contexts = []

        for keyword in keywords:
            ev = self.evidence_extractor.extract_evidence(text, keyword)
            evidence.extend([c["text"] for c in ev["contexts"][:3]])
            contexts.extend(ev["contexts"][:2])

        return AuditIssue(
            issue_id=f"{rule.id}-{hashlib.md5(str(keywords).encode()).hexdigest()[:6]}",
            category=rule.category,
            description=f"发现关键词：{', '.join(keywords[:3])}",
            severity=rule.severity,
            evidence=evidence[:5],
            regulations=rule.regulations,
            suggestion=rule.suggestion,
            match_score=len(keywords) / len(rule.keywords),
            context=contexts[0]["text"] if contexts else "",
        )

    def _create_issue_from_patterns(
        self, rule: AuditRule, matches: List[re.Match], text: str, project_name: str
    ) -> AuditIssue:
        """从模式匹配创建问�?""
        evidence = [m.group(0) for m in matches[:5]]

        return AuditIssue(
            issue_id=f"{rule.id}-{hashlib.md5(str(evidence).encode()).hexdigest()[:6]}",
            category=rule.category,
            description=f"发现匹配模式：{matches[0].group(0)[:50]}...",
            severity=rule.severity,
            evidence=evidence,
            regulations=rule.regulations,
            suggestion=rule.suggestion,
            match_score=len(matches) * 0.5,
            context=text[max(0, matches[0].start() - 100) : matches[0].end() + 100],
        )

    def _issue_to_dict(self, issue: AuditIssue) -> Dict:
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
            "location": issue.location,
            "amount": issue.amount,
            "context": issue.context[:500] if issue.context else "",
        }

    def analyze_financial_data(self, financial_data: Dict) -> List[Dict]:
        """分析财务数据，查找异�?""
        issues = []

        for key, value in financial_data.items():
            if isinstance(value, dict):
                amount = value.get("sum", 0) or value.get("amount", 0)
                if amount < 0:
                    issues.append(
                        {
                            "category": "财务数据异常",
                            "description": f"{key} 出现负�? {amount}",
                            "severity": "重要",
                            "evidence": [f"金额: {amount}"],
                        }
                    )
            elif isinstance(value, (int, float)) and value < 0:
                issues.append(
                    {
                        "category": "财务数据异常",
                        "description": f"{key} 出现负�? {value}",
                        "severity": "重要",
                        "evidence": [f"金额: {value}"],
                    }
                )

        return issues


def create_analyzer(max_workers: int = 4) -> OptimizedAuditAnalyzer:
    """创建审计分析器实�?""
    return OptimizedAuditAnalyzer(max_workers=max_workers)
