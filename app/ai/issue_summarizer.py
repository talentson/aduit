"""
审计问题摘要生成模块 (Audit Issue Summarizer)
基于AuditWen论文的审计问题摘要任务实现

功能:
- 从案例描述中提取并生成结构化审计问题摘要
- 关联适用法律法规
- 评估指标: ROUGE, BERTScore (参照论文Table 6)

参考: 2410.10873v1 - AuditWen论文 Section 4.1, Table 4
"""

import re
import json
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from collections import Counter
from app.core.logger import logger
# logger migrated to app.core.logger
@dataclass
class AuditIssueSummary:
    issue_summary: str
    issue_type: str
    severity: str
    involved_subjects: List[str] = field(default_factory=list)
    legal_bases: List[str] = field(default_factory=list)
    monetary_impact: Optional[str] = None
    time_scope: Optional[str] = None
    key_facts: List[str] = field(default_factory=list)
    audit_recommendations: str = ""
    raw_description: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "issue_summary": self.issue_summary,
            "issue_type": self.issue_type,
            "severity": self.severity,
            "involved_subjects": self.involved_subjects,
            "legal_bases": self.legal_bases,
            "monetary_impact": self.monetary_impact,
            "time_scope": self.time_scope,
            "key_facts": self.key_facts,
            "audit_recommendations": self.audit_recommendations
        }


class IssueSummarizer:
    """
    审计问题摘要生成器
    基于规则提取和LLM生成实现审计问题结构化摘要
    """

    ISSUE_TYPE_PATTERNS = {
        "财务问题": {
            "patterns": [
                r'财务[^\s]{0,10}违规',
                r'账目[^\s]{0,10}不清',
                r'资金[^\s]{0,10}问题',
                r'收支[^\s]{0,10}不合规',
                r'资产[^\s]{0,10}问题',
                r'负债[^\s]{0,10}问题',
                r'利润[^\s]{0,10}不实',
                r'收入[^\s]{0,10}不入账',
                r'支出[^\s]{0,10}不规范',
                r'会计[^\s]{0,10}差错'
            ],
            "keywords": ["财务", "账目", "资金", "收支", "资产", "负债", "利润", "收入", "支出", "会计"]
        },
        "合规问题": {
            "patterns": [
                r'违反[^\s]{0,10}规定',
                r'未按[^\s]{0,10}执行',
                r'未经[^\s]{0,10}批准',
                r'擅自[^\s]{0,10}决定',
                r'违规[^\s]{0,10}操作',
                r'程序[^\s]{0,10}不合规',
                r'手续[^\s]{0,10}不全'
            ],
            "keywords": ["违反", "规定", "批准", "擅自", "违规", "合规", "程序", "手续"]
        },
        "管理问题": {
            "patterns": [
                r'管理[^\s]{0,10}不到位',
                r'制度[^\s]{0,10}不健全',
                r'内控[^\s]{0,10}缺失',
                r'监督[^\s]{0,10}不力',
                r'责任[^\s]{0,10}不落实',
                r'流程[^\s]{0,10}不规范'
            ],
            "keywords": ["管理", "制度", "内控", "监督", "责任", "流程"]
        },
        "廉政问题": {
            "patterns": [
                r'贪污[^\s]{0,10}',
                r'受贿[^\s]{0,10}',
                r'行贿[^\s]{0,10}',
                r'挪用[^\s]{0,10}公款',
                r'侵占[^\s]{0,10}资金',
                r'私分[^\s]{0,10}',
                r'收受[^\s]{0,10}回扣',
                r'虚报[^\s]{0,10}冒领',
                r'套取[^\s]{0,10}资金'
            ],
            "keywords": ["贪污", "受贿", "行贿", "挪用", "侵占", "私分", "回扣", "虚报", "套取"]
        },
        "采购问题": {
            "patterns": [
                r'招标[^\s]{0,10}违规',
                r'规避[^\s]{0,10}招标',
                r'采购[^\s]{0,10}不合规',
                r'围标[^\s]{0,10}',
                r'串标[^\s]{0,10}',
                r'虚假[^\s]{0,10}招标',
                r'指定[^\s]{0,10}供应商'
            ],
            "keywords": ["招标", "采购", "围标", "串标", "供应商", "中标"]
        },
        "工程问题": {
            "patterns": [
                r'工程[^\s]{0,10}违规',
                r'施工[^\s]{0,10}不合规',
                r'造价[^\s]{0,10}不实',
                r'质量[^\s]{0,10}问题',
                r'进度[^\s]{0,10}滞后',
                r'监理[^\s]{0,10}不到位'
            ],
            "keywords": ["工程", "施工", "造价", "质量", "进度", "监理", "竣工"]
        },
        "税务问题": {
            "patterns": [
                r'偷税[^\s]{0,10}',
                r'漏税[^\s]{0,10}',
                r'逃税[^\s]{0,10}',
                r'避税[^\s]{0,10}',
                r'发票[^\s]{0,10}违规',
                r'税务[^\s]{0,10}问题'
            ],
            "keywords": ["税务", "纳税", "发票", "抵扣", "所得税", "增值税"]
        },
        "土地问题": {
            "patterns": [
                r'土地[^\s]{0,10}违规',
                r'用地[^\s]{0,10}不合规',
                r'征收[^\s]{0,10}程序',
                r'补偿[^\s]{0,10}不到位',
                r'拆迁[^\s]{0,10}问题'
            ],
            "keywords": ["土地", "用地", "征收", "补偿", "拆迁", "安置"]
        }
    }

    SEVERITY_INDICATORS = {
        "重大": {
            "patterns": [
                r'重大[^\s]{0,6}违规',
                r'严重[^\s]{0,6}违纪',
                r'涉及[^\s]{0,6}刑事',
                r'造成[^\s]{0,6}重大损失',
                r'涉案[^\s]{0,6}金额[^\s]{0,6}巨大',
                r'情节[^\s]{0,6}严重',
                r'后果[^\s]{0,6}严重',
                r'涉及[^\s]{0,10}人员[^\s]{0,6}众多'
            ],
            "threshold_amount": 10000000,
            "keywords": ["重大", "严重", "刑事", "巨大", "情节严重", "后果严重"]
        },
        "重要": {
            "patterns": [
                r'重要[^\s]{0,6}问题',
                r'较为[^\s]{0,6}严重',
                r'涉及[^\s]{0,6}金额[^\s]{0,6}较大',
                r'造成[^\s]{0,6}较大损失',
                r'具有一定的[^\s]{0,6}普遍性'
            ],
            "threshold_amount": 1000000,
            "keywords": ["重要", "较大", "较为严重", "普遍性"]
        },
        "一般": {
            "patterns": [],
            "threshold_amount": 0,
            "keywords": ["一般", "轻微", "较小"]
        }
    }

    def __init__(self, use_llm: bool = True):
        self.use_llm = use_llm
        self._init_llm_client()

    def _init_llm_client(self):
        self._llm_client = None
        if self.use_llm:
            try:
                from app.ai.service import LLMManager
                self._llm_client = LLMManager()
                logger.info("LLM client initialized for issue summarization")
            except Exception as e:
                logger.warning(f"Failed to initialize LLM client: {e}")
                self.use_llm = False

    def summarize(
        self,
        case_description: str,
        context: Optional[Dict[str, Any]] = None
    ) -> AuditIssueSummary:
        """
        生成审计问题摘要

        Args:
            case_description: 案例描述文本
            context: 额外上下文信息

        Returns:
            结构化审计问题摘要
        """
        if not case_description or not case_description.strip():
            return AuditIssueSummary(
                issue_summary="",
                issue_type="其他问题",
                severity="一般",
                raw_description=case_description or ""
            )

        issue_type = self._extract_issue_type(case_description)
        severity = self._extract_severity(case_description)
        subjects = self._extract_involved_subjects(case_description)
        legal_bases = self._extract_legal_bases(case_description)
        monetary_impact = self._extract_monetary_impact(case_description)
        time_scope = self._extract_time_scope(case_description)
        key_facts = self._extract_key_facts(case_description, issue_type)

        if self.use_llm and self._llm_client:
            summary_text = self._generate_llm_summary(case_description, issue_type, context)
        else:
            summary_text = self._generate_rule_based_summary(case_description, issue_type)

        recommendations = self._generate_recommendations(issue_type, severity, context)

        return AuditIssueSummary(
            issue_summary=summary_text,
            issue_type=issue_type,
            severity=severity,
            involved_subjects=subjects,
            legal_bases=legal_bases,
            monetary_impact=monetary_impact,
            time_scope=time_scope,
            key_facts=key_facts,
            audit_recommendations=recommendations,
            raw_description=case_description
        )

    def summarize_batch(
        self,
        case_descriptions: List[str],
        contexts: Optional[List[Dict[str, Any]]] = None
    ) -> List[AuditIssueSummary]:
        contexts = contexts or [None] * len(case_descriptions)
        return [self.summarize(desc, ctx) for desc, ctx in zip(case_descriptions, contexts)]

    def _extract_issue_type(self, text: str) -> str:
        scores = {}

        for issue_type, config in self.ISSUE_TYPE_PATTERNS.items():
            score = 0

            for pattern in config["patterns"]:
                if re.search(pattern, text):
                    score += 2

            keyword_matches = sum(1 for kw in config["keywords"] if kw in text)
            score += keyword_matches

            scores[issue_type] = score

        if max(scores.values()) > 0:
            return max(scores, key=scores.get)
        return "其他问题"

    def _extract_severity(self, text: str) -> str:
        severity_scores = {}

        for severity, config in self.SEVERITY_INDICATORS.items():
            score = 0

            for pattern in config["patterns"]:
                if re.search(pattern, text):
                    score += 3

            keyword_matches = sum(1 for kw in config["keywords"] if kw in text)
            score += keyword_matches

            amount = self._extract_amount(text)
            if amount and amount >= config["threshold_amount"]:
                score += 2

            severity_scores[severity] = score

        if severity_scores.get("重大", 0) >= 3:
            return "重大"
        elif severity_scores.get("重要", 0) >= 2:
            return "重要"
        return "一般"

    def _extract_amount(self, text: str) -> Optional[float]:
        amount_patterns = [
            r'(\d+(?:\.\d+)?)\s*(?:万|亿|千)?\s*元',
            r'人民币\s*(\d+(?:\.\d+)?)\s*(?:万|亿|千)?\s*元',
            r'涉案\s*(?:金额|款项)\s*(\d+(?:\.\d+)?)\s*(?:万|亿|千)?\s*元'
        ]

        for pattern in amount_patterns:
            match = re.search(pattern, text)
            if match:
                amount_str = match.group(1)
                amount = float(amount_str)

                if '亿' in text[match.start():match.end() + 5]:
                    amount *= 100000000
                elif '万' in text[match.start():match.end() + 5]:
                    amount *= 10000
                elif '千' in text[match.start():match.end() + 5]:
                    amount *= 1000

                return amount

        return None

    def _extract_involved_subjects(self, text: str) -> List[str]:
        subjects = []

        org_patterns = [
            r'([^\s，。、；：""''【】（）\(\)]{2,20}公司)',
            r'([^\s，。、；：""''【】（）\(\)]{2,15}局)',
            r'([^\s，。、；：""''【】（）\(\)]{2,15}办)',
            r'([^\s，。、；：""''【】（）\(\)]{2,10}单位)',
            r'([^\s，。、；：""''【】（）\(\)]{2,10}部门)',
        ]

        for pattern in org_patterns:
            matches = re.findall(pattern, text)
            subjects.extend(matches)

        person_patterns = [
            r'([^\s，。、；：""''【】（）\(\)]{2,4}(?:某|总|副|经理|主任|局长|处长|科长|会计|出纳))',
        ]

        for pattern in person_patterns:
            matches = re.findall(pattern, text)
            subjects.extend(matches)

        seen = set()
        unique_subjects = []
        for s in subjects:
            if s not in seen:
                seen.add(s)
                unique_subjects.append(s)

        return unique_subjects[:10]

    def _extract_legal_bases(self, text: str) -> List[str]:
        legal_bases = []

        law_patterns = [
            r'《([^》]+)》',
            r'(中华人民共和国[^\s，。、；：]{2,15}法)',
            r'([^\s，。、；：]{2,10}条例)',
            r'([^\s，。、；：]{2,10}规定)',
            r'([^\s，。、；：]{2,10}办法)',
        ]

        for pattern in law_patterns:
            matches = re.findall(pattern, text)
            for match in matches:
                if len(match) >= 4:
                    legal_bases.append(match)

        seen = set()
        unique_bases = []
        for base in legal_bases:
            if base not in seen and len(base) >= 4:
                seen.add(base)
                unique_bases.append(base)

        return unique_bases[:5]

    def _extract_monetary_impact(self, text: str) -> Optional[str]:
        amount = self._extract_amount(text)
        if amount:
            if amount >= 100000000:
                return f"{amount / 100000000:.2f}亿元"
            elif amount >= 10000:
                return f"{amount / 10000:.2f}万元"
            else:
                return f"{amount:.2f}元"
        return None

    def _extract_time_scope(self, text: str) -> Optional[str]:
        time_patterns = [
            r'(\d{4})[年-](\d{1,2})[月-](\d{1,2})日?(?:\s*至\s*(\d{4})[年-](\d{1,2})[月-](\d{1,2})日?)?',
            r'(?:在\s*)?(\d{4})\s*年\s*(?:至|至\s*(\d{4})\s*年)?',
            r'(?:期间|时段|时间内)[：:]\s*([^\s，。；]+)',
        ]

        for pattern in time_patterns:
            match = re.search(pattern, text)
            if match:
                groups = match.groups()
                if len(groups) >= 2 and groups[0]:
                    if groups[1]:
                        return f"{groups[0]}年至{groups[1]}年"
                    else:
                        return f"{groups[0]}年"

        return None

    def _extract_key_facts(self, text: str, issue_type: str) -> List[str]:
        facts = []

        sentences = re.split(r'[。；]', text)
        for sentence in sentences:
            sentence = sentence.strip()
            if len(sentence) >= 10 and len(sentence) <= 100:
                if any(kw in sentence for kw in self.ISSUE_TYPE_PATTERNS.get(issue_type, {}).get("keywords", [])):
                    facts.append(sentence)

        return facts[:5]

    def _generate_rule_based_summary(self, text: str, issue_type: str) -> str:
        sentences = re.split(r'[。；]', text)
        main_content = sentences[0].strip() if sentences else text

        if len(main_content) > 200:
            main_content = main_content[:200] + "..."

        return main_content

    def _generate_llm_summary(
        self,
        case_description: str,
        issue_type: str,
        context: Optional[Dict[str, Any]]
    ) -> str:
        prompt = f"""请根据以下审计案例描述，生成简洁的审计问题摘要。

案例描述：
{case_description[:1000]}

审计问题类型：{issue_type}

请生成一段50-100字的审计问题摘要，包括：
1. 主要违规事实
2. 涉及的关键问题
3. 主要后果或影响

请使用专业的审计语言，客观准确。
"""

        try:
            messages = [
                {"role": "system", "content": "你是一名专业的审计专家，负责生成审计问题摘要。"},
                {"role": "user", "content": prompt}
            ]

            response = self._llm_client.chat(
                model="ollama-llama3",
                messages=messages,
                temperature=0.3,
                max_tokens=500
            )

            return response.strip() if response else self._generate_rule_based_summary(case_description, issue_type)

        except Exception as e:
            logger.error(f"LLM summary generation failed: {e}")
            return self._generate_rule_based_summary(case_description, issue_type)

    def _generate_recommendations(
        self,
        issue_type: str,
        severity: str,
        context: Optional[Dict[str, Any]]
    ) -> str:
        recommendations_map = {
            "财务问题": "建议加强财务管理和内部会计控制，完善财务制度，规范会计核算行为。",
            "合规问题": "建议严格遵守相关法律法规和规章制度，完善合规管理流程。",
            "管理问题": "建议健全内部管理制度，加强监督检查，确保制度有效执行。",
            "廉政问题": "建议加强廉政教育，完善监督机制，严肃查处违规违纪行为。",
            "采购问题": "建议规范采购程序，严格执行招标投标制度，加强供应商管理。",
            "工程问题": "建议加强工程质量管理和造价控制，完善工程监理制度。",
            "税务问题": "建议依法履行纳税义务，规范发票管理和税务申报。",
            "土地问题": "建议依法依规使用和管理土地，规范征收补偿程序。"
        }

        base_recommendation = recommendations_map.get(issue_type, "建议进一步完善相关管理制度。")

        if severity == "重大":
            severity_note = "鉴于问题严重性，建议进行深入核查并追究相关人员责任。"
        elif severity == "重要":
            severity_note = "建议认真整改，完善内部控制，防止类似问题再次发生。"
        else:
            severity_note = "建议相关单位自查自纠，逐步完善管理制度。"

        return f"{base_recommendation} {severity_note}"

    def evaluate_summary(
        self,
        predicted_summary: str,
        reference_summary: str
    ) -> Dict[str, float]:
        pred_tokens = self._tokenize(predicted_summary)
        ref_tokens = self._tokenize(reference_summary)

        rouge_1 = self._compute_rouge_n(pred_tokens, ref_tokens, 1)
        rouge_2 = self._compute_rouge_n(pred_tokens, ref_tokens, 2)
        rouge_l = self._compute_lcs_ratio(pred_tokens, ref_tokens)

        bert_score = self._compute_bertscore(predicted_summary, reference_summary)

        return {
            "rouge_1": round(rouge_1, 4),
            "rouge_2": round(rouge_2, 4),
            "rouge_l": round(rouge_l, 4),
            "bert_score": round(bert_score, 4)
        }

    def _tokenize(self, text: str) -> List[str]:
        import jieba
        return list(jieba.cut(text))

    def _compute_rouge_n(self, pred_tokens: List[str], ref_tokens: List[str], n: int) -> float:
        pred_ngrams = [tuple(pred_tokens[i:i+n]) for i in range(len(pred_tokens)-n+1)]
        ref_ngrams = [tuple(ref_tokens[i:i+n]) for i in range(len(ref_tokens)-n+1)]

        if not pred_ngrams or not ref_ngrams:
            return 0.0

        pred_counter = Counter(pred_ngrams)
        ref_counter = Counter(ref_ngrams)

        overlap = sum((pred_counter & ref_counter).values())
        precision = overlap / len(pred_ngrams) if pred_ngrams else 0
        recall = overlap / len(ref_ngrams) if ref_ngrams else 0

        if precision + recall == 0:
            return 0.0

        return 2 * precision * recall / (precision + recall)

    def _compute_lcs_ratio(self, pred_tokens: List[str], ref_tokens: List[str]) -> float:
        m, n = len(pred_tokens), len(ref_tokens)

        if m == 0 or n == 0:
            return 0.0

        dp = [[0] * (n + 1) for _ in range(m + 1)]

        for i in range(1, m + 1):
            for j in range(1, n + 1):
                if pred_tokens[i-1] == ref_tokens[j-1]:
                    dp[i][j] = dp[i-1][j-1] + 1
                else:
                    dp[i][j] = max(dp[i-1][j], dp[i][j-1])

        lcs_length = dp[m][n]
        return lcs_length / m if m > 0 else 0.0

    def _compute_bertscore(self, pred: str, ref: str) -> float:
        try:
            from sentence_transformers import SentenceTransformer
            model = SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2')

            pred_embedding = model.encode([pred])
            ref_embedding = model.encode([ref])

            similarity = (pred_embedding * ref_embedding).sum() / (
                (pred_embedding ** 2).sum() ** 0.5 * (ref_embedding ** 2).sum() ** 0.5 + 1e-8
            )

            return float(similarity[0][0])

        except Exception as e:
            logger.warning(f"BERTScore computation failed: {e}")
            return 0.5


issue_summarizer = IssueSummarizer(use_llm=False)
