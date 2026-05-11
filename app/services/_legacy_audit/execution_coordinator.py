import concurrent.futures
import hashlib
import re
import time
from typing import Any, Dict, List

from app.services._legacy_audit.rule_engine import AuditRule, RuleMatcher, get_default_rules
from app.services._legacy_audit.result_aggregator import AuditIssue
from app.services._legacy_audit.evidence_extractor import EvidenceExtractor
from app.core.logger import logger
from app.services.llm import llm_manager


class OptimizedAuditAnalyzer:
    """ä¼åçå®¡è®¡åæå¨ - é«æåç°å®¡è®¡é®é¢"""

    def __init__(self, max_workers: int = 4):
        self.max_workers = max_workers
        self.rules = get_default_rules()
        self.rule_matcher = RuleMatcher(self.rules)
        self.evidence_extractor = EvidenceExtractor()
        self._progress_callback = None

    def set_progress_callback(self, callback):
        """è®¾ç½®è¿åº¦åè°å½æ°"""
        self._progress_callback = callback

    def _report_progress(self, current: int, total: int, message: str = ""):
        """æ¥åå¤çè¿åº¦"""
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
        """åæå®¡è®¡èµæï¼æ¥æ¾é®é¢ï¼ä¼åçï¼"""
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
                0 if x.severity == "éå¤§" else 1 if x.severity == "éè¦" else 2,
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
                "éå¤§": len([i for i in issues if i.severity == "éå¤§"]),
                "éè¦": len([i for i in issues if i.severity == "éè¦"]),
                "ä¸è?: len([i for i in issues if i.severity == "ä¸è?]),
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
        """ä½¿ç¨å¤§æ¨¡åè¿è¡æ·±åº¦åæ?""
        max_issues = 20
        limited_issues = issues[:max_issues]

        severity_groups = {"éå¤§": [], "éè¦": [], "ä¸è?: []}
        for issue in limited_issues:
            if issue.severity in severity_groups:
                severity_groups[issue.severity].append(issue)

        prompt = f"""ä½ æ¯ä¸åä¸ä¸çå®¡è®¡ä¸å®¶ï¼è´è´£å¯¹å®¡è®¡åæç»æè¿è¡æ·±åº¦åæåæ»ç»ã?
å®¡è®¡é¡¹ç®ï¼{project_name}
å®¡è®¡å¯¹è±¡ï¼{audit_target}
å®¡è®¡æé´ï¼{audit_period}

è¯·æ ¹æ®ä»¥ä¸åç°çå®¡è®¡é®é¢ï¼è¿è¡ç»¼ååæï¼

"""

        for severity in ["éå¤§", "éè¦", "ä¸è?]:
            if severity_groups[severity]:
                prompt += f"ã{severity}é®é¢ã\n"
                for i, issue in enumerate(severity_groups[severity], 1):
                    prompt += f"{i}. ç±»å«ï¼{issue.category}"
                    prompt += f"\n   æè¿°ï¼{issue.description}"
                    prompt += f"\n   ä¾æ®ï¼{', '.join(issue.regulations[:2])}"
                    prompt += "\n"

        if len(issues) > max_issues:
            prompt += f"... ç­å±{len(issues)}ä¸ªé®é¢\n\n"

        prompt += """
è¯·æä¾ä»¥ä¸åæï¼
1. ç»¼åè¯ä»·ï¼å¯¹å®¡è®¡åç°çé®é¢è¿è¡æ´ä½è¯ä»·ï¼åæé®é¢çä¸¥éç¨åº¦åå½±åèå´
2. é®é¢å³èï¼åæä¸åé®é¢ä¹é´çå³èå³ç³»ï¼æ¯å¦å­å¨ç³»ç»æ§é®é¢?3. é£é©è¯ä¼°ï¼è¯ä¼°è¿äºé®é¢å¯è½å¸¦æ¥çé£é©ååæ?4. æ¹è¿å»ºè®®ï¼åºäºåç°çé®é¢ï¼æåºå·ä½çæ¹è¿æªæ½åå»ºè®?5. ä¼åçº§å»ºè®®ï¼å¯¹éè¦ä¼åå¤ççé®é¢è¿è¡æåº
6. åè§å»ºè®®ï¼éå¯¹åç°çé®é¢ï¼æä¾å·ä½çåè§å»ºè®®åæ´æ¹æ¹æ¡?
è¯·æä¾ä¸ä¸ãå®¢è§ãå¨é¢çåæï¼ä½¿ç¨ä¸­æåç­ï¼æ§å¶å?00å­ä»¥åã?"""

        models = ["ollama-qwen3-8b", "ollama-llama3", "ollama-phi3", "openai-gpt4o"]

        for model in models:
            try:
                messages = [
                    {
                        "role": "system",
                        "content": "ä½ æ¯ä¸åä¸ä¸çå®¡è®¡ä¸å®¶ï¼ç²¾éå®¡è®¡æ³è§åå®å¡ï¼è½å¤æä¾ä¸ä¸çå®¡è®¡åæåå»ºè®®ãè¯·åºäºå®¡è®¡åååæ³è§è¦æ±ï¼æä¾è¯¦ç»ãåç¡®çåææ¥åã?,
                    },
                    {"role": "user", "content": prompt},
                ]

                result = llm_manager.chat(model, messages, temperature=0.2, max_tokens=1500)
                return result
            except Exception as e:
                logger.error(f"Model {model} error: {e}")
                continue

        return "AIåæææ¶ä¸å¯ç¨ï¼å·²ä½¿ç¨è§åå¼æè¿è¡åæãè¯·æ£æ¥å¤§æ¨¡åéç½®æç½ç»è¿æ¥ã?

    def _extract_all_text(self, parsed_data: Dict) -> str:
        """æåææææ¬åå®?""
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
        """ä»å³é®è¯å¹éåå»ºé®é¢"""
        evidence = []
        contexts = []

        for keyword in keywords:
            ev = self.evidence_extractor.extract_evidence(text, keyword)
            evidence.extend([c["text"] for c in ev["contexts"][:3]])
            contexts.extend(ev["contexts"][:2])

        return AuditIssue(
            issue_id=f"{rule.id}-{hashlib.md5(str(keywords).encode()).hexdigest()[:6]}",
            category=rule.category,
            description=f"åç°å³é®è¯ï¼{', '.join(keywords[:3])}",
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
        """ä»æ¨¡å¼å¹éåå»ºé®é¢?""
        evidence = [m.group(0) for m in matches[:5]]

        return AuditIssue(
            issue_id=f"{rule.id}-{hashlib.md5(str(evidence).encode()).hexdigest()[:6]}",
            category=rule.category,
            description=f"åç°å¹éæ¨¡å¼ï¼{matches[0].group(0)[:50]}...",
            severity=rule.severity,
            evidence=evidence,
            regulations=rule.regulations,
            suggestion=rule.suggestion,
            match_score=len(matches) * 0.5,
            context=text[max(0, matches[0].start() - 100) : matches[0].end() + 100],
        )

    def _issue_to_dict(self, issue: AuditIssue) -> Dict:
        """å°é®é¢å¯¹è±¡è½¬æ¢ä¸ºå­å¸"""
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
        """åæè´¢å¡æ°æ®ï¼æ¥æ¾å¼å¸?""
        issues = []

        for key, value in financial_data.items():
            if isinstance(value, dict):
                amount = value.get("sum", 0) or value.get("amount", 0)
                if amount < 0:
                    issues.append(
                        {
                            "category": "è´¢å¡æ°æ®å¼å¸¸",
                            "description": f"{key} åºç°è´å? {amount}",
                            "severity": "éè¦",
                            "evidence": [f"éé¢: {amount}"],
                        }
                    )
            elif isinstance(value, (int, float)) and value < 0:
                issues.append(
                    {
                        "category": "è´¢å¡æ°æ®å¼å¸¸",
                        "description": f"{key} åºç°è´å? {value}",
                        "severity": "éè¦",
                        "evidence": [f"éé¢: {value}"],
                    }
                )

        return issues


def create_analyzer(max_workers: int = 4) -> OptimizedAuditAnalyzer:
    """åå»ºå®¡è®¡åæå¨å®ä¾?""
    return OptimizedAuditAnalyzer(max_workers=max_workers)
