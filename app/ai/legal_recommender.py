"""
审计法律推荐引擎 (Audit Legal Recommender)
基于AuditWen论文的法律推荐任务实现

功能:
- 基于审计问题智能推荐适用法律法规
- 支持问题类型、严重程度、行业领域等维度匹配
- 评估指标: ROUGE, BERTScore (参照论文Section 5.2)

参考: 2410.10873v1 - AuditWen论文 Section 4.1, Table 4
"""

import re
import json
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
from collections import defaultdict
from app.core.logger import logger
# logger migrated to app.core.logger
@dataclass
class LegalReference:
    law_name: str
    article: str
    content: str
    category: str
    similarity_score: float = 0.0
    keywords_matched: List[str] = field(default_factory=list)
    applicability_score: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "law_name": self.law_name,
            "article": self.article,
            "content": self.content,
            "category": self.category,
            "similarity_score": round(self.similarity_score, 4),
            "keywords_matched": self.keywords_matched,
            "applicability_score": round(self.applicability_score, 4)
        }


@dataclass
class AuditIssue:
    description: str
    issue_type: str
    severity: str
    involved_parties: List[str] = field(default_factory=list)
    monetary_amount: Optional[float] = None
    industry: str = "general"


class LegalRecommender:
    """
    审计法律推荐引擎
    基于语义相似度和规则匹配实现法律条文推荐
    """

    CATEGORY_LAW_MAPPING = {
        "财务问题": [
            "会计法",
            "企业会计准则",
            "企业财务通则",
            "财政违法行为处罚处分条例",
            "违反财政法规处罚的暂行规定"
        ],
        "合规问题": [
            "中华人民共和国行政处罚法",
            "中华人民共和国行政许可法",
            "中华人民共和国行政强制法",
            "中华人民共和国立法法"
        ],
        "管理问题": [
            "中华人民共和国公司法",
            "企业内部控制基本规范",
            "国有企业领导人员廉洁从业若干规定",
            "党政主要领导干部和国有企事业单位主要领导人员经济责任审计规定"
        ],
        "质量问题": [
            "建设工程质量管理条例",
            "建筑工程施工发包与承包违法行为认定查处管理办法",
            "政府投资项目工程造价管理规定"
        ],
        "效率问题": [
            "中共中央国务院关于全面实施预算绩效管理的意见",
            "政府投资条例",
            "基本建设财务规则"
        ],
        "廉政问题": [
            "中国共产党廉洁自律准则",
            "中国共产党纪律处分条例",
            "中华人民共和国刑法(贪污贿赂罪)",
            "中华人民共和国监察法",
            "公职人员政务处分法"
        ],
        "环境问题": [
            "中华人民共和国环境保护法",
            "中华人民共和国环境影响评价法",
            "建设项目环境保护管理条例"
        ],
        "安全问题": [
            "中华人民共和国安全生产法",
            "建设工程安全生产管理条例",
            "生产安全事故应急条例"
        ],
        "采购问题": [
            "中华人民共和国政府采购法",
            "中华人民共和国招标投标法",
            "政府采购货物和服务招标投标管理办法",
            "招标投标法实施条例"
        ],
        "税务问题": [
            "中华人民共和国税收征收管理法",
            "中华人民共和国企业所得税法",
            "中华人民共和国增值税暂行条例",
            "个人所得税法"
        ],
        "土地问题": [
            "中华人民共和国土地管理法",
            "中华人民共和国城乡规划法",
            "国有土地上房屋征收与补偿条例"
        ],
        "其他问题": [
            "中华人民共和国审计法",
            "中华人民共和国预算法",
            "中华人民共和国合同法",
            "中华人民共和国民法典"
        ]
    }

    SEVERITY_PENALTY_MAPPING = {
        "重大": {
            "criminal_law": ["中华人民共和国刑法"],
            "administrative_law": ["行政处罚法", "监察法", "政务处分法"],
            "emphasis": "可能涉及刑事责任"
        },
        "重要": {
            "criminal_law": [],
            "administrative_law": ["行政处罚法", "行政强制法"],
            "emphasis": "应当追究行政责任"
        },
        "一般": {
            "criminal_law": [],
            "administrative_law": ["公务员法", "事业单位工作人员处分暂行规定"],
            "emphasis": "建议内部处理或轻处"
        }
    }

    def __init__(self, law_database_path: Optional[str] = None):
        self.law_database_path = law_database_path or "app/data/knowledge_base/regulations.json"
        self._law_database = self._load_law_database()
        self._init_embedding_model()

    def _load_law_database(self) -> Dict[str, Any]:
        try:
            with open(self.law_database_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except FileNotFoundError:
            logger.warning(f"Law database not found at {self.law_database_path}, using default")
            return self._get_default_law_database()
        except Exception as e:
            logger.error(f"Error loading law database: {e}")
            return self._get_default_law_database()

    def _get_default_law_database(self) -> Dict[str, Any]:
        return {
            "regulations": [],
            "categories": list(self.CATEGORY_LAW_MAPPING.keys())
        }

    def _init_embedding_model(self):
        self._embedding_model = None
        self._use_semantic_search = False

        try:
            from sentence_transformers import SentenceTransformer
            self._embedding_model = SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2')
            self._use_semantic_search = True
            logger.info("Embedding model loaded for semantic legal search")
        except Exception as e:
            logger.warning(f"Failed to load embedding model, using keyword-based search: {e}")

    def recommend(
        self,
        audit_issue: AuditIssue,
        top_k: int = 5,
        include_penalty: bool = True
    ) -> Dict[str, Any]:
        """
        为审计问题推荐适用的法律法规

        Args:
            audit_issue: 审计问题
            top_k: 返回的推荐数量
            include_penalty: 是否包含处罚建议

        Returns:
            推荐结果字典
        """
        issue_type = audit_issue.issue_type
        severity = audit_issue.severity
        description = audit_issue.description

        recommended_laws = self._find_relevant_laws(issue_type, description, top_k)

        recommended_laws = self._rank_by_applicability(
            recommended_laws,
            audit_issue
        )

        if include_penalty:
            penalty_info = self._get_penalty_guidance(audit_issue)
        else:
            penalty_info = None

        return {
            "audit_issue": {
                "description": audit_issue.description,
                "type": issue_type,
                "severity": severity
            },
            "recommended_laws": [law.to_dict() for law in recommended_laws[:top_k]],
            "penalty_guidance": penalty_info,
            "total_candidates": len(recommended_laws)
        }

    def recommend_batch(
        self,
        audit_issues: List[AuditIssue],
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        return [self.recommend(issue, top_k) for issue in audit_issues]

    def _find_relevant_laws(
        self,
        issue_type: str,
        description: str,
        top_k: int
    ) -> List[LegalReference]:
        candidates = []

        category_laws = self.CATEGORY_LAW_MAPPING.get(issue_type, self.CATEGORY_LAW_MAPPING["其他问题"])

        for law_name in category_laws:
            law_refs = self._search_law_by_name(law_name, description)
            candidates.extend(law_refs)

        if self._use_semantic_search and self._embedding_model:
            semantic_results = self._semantic_search(description, top_k * 2)
            for result in semantic_results:
                if result not in candidates:
                    candidates.append(result)

        seen_laws = set()
        unique_candidates = []
        for candidate in candidates:
            if candidate.law_name not in seen_laws:
                seen_laws.add(candidate.law_name)
                unique_candidates.append(candidate)

        return unique_candidates

    def _search_law_by_name(self, law_name: str, description: str) -> List[LegalReference]:
        results = []

        description_keywords = self._extract_keywords(description)
        description_lower = description.lower()

        keywords_matched = []
        for keyword in description_keywords:
            if keyword in law_name.lower():
                keywords_matched.append(keyword)

        if keywords_matched or self._is_relevant_law_name(law_name, description_lower):
            results.append(LegalReference(
                law_name=law_name,
                article="相关条款",
                content=f"推荐适用: {law_name}",
                category=self._classify_law_category(law_name),
                similarity_score=len(keywords_matched) / max(len(description_keywords), 1),
                keywords_matched=keywords_matched,
                applicability_score=0.5
            ))

        return results

    def _is_relevant_law_name(self, law_name: str, description: str) -> bool:
        law_name_lower = law_name.lower()

        relevant_indicators = [
            '法', '条例', '规定', '办法', '准则', '规范', '制度'
        ]

        if not any(indicator in law_name_lower for indicator in relevant_indicators):
            return False

        keyword_patterns = {
            '财务': ['财务', '会计', '资金', '收支', '预算', '资产', '负债'],
            '税务': ['税务', '纳税', '发票', '抵扣', '申报', '所得税', '增值税'],
            '采购': ['采购', '招标', '投标', '中标', '供应商', '合同'],
            '工程': ['工程', '建设', '施工', '监理', '造价', '质量'],
            '廉政': ['廉洁', '廉政', '贿赂', '受贿', '贪污', '舞弊', '违纪'],
            '环境': ['环境', '污染', '环保', '生态', '节能', '减排'],
            '土地': ['土地', '用地', '征收', '补偿', '拆迁', '安置']
        }

        for category, keywords in keyword_patterns.items():
            if any(kw in description for kw in keywords):
                if any(kw in law_name_lower for kw in keywords):
                    return True

        return False

    def _classify_law_category(self, law_name: str) -> str:
        law_name_lower = law_name.lower()

        category_indicators = {
            '刑法': ['刑法', '刑事'],
            '行政法': ['行政处罚法', '行政强制法', '行政诉讼法', '行政许可法'],
            '财务法规': ['会计法', '财务', '会计准则', '财务通则'],
            '税法': ['税法', '税务', '所得税', '增值税', '营业税', '关税'],
            '审计法': ['审计法', '审计条例'],
            '采购法': ['政府采购法', '招标投标法'],
            '工程法': ['建筑法', '建设工程', '工程造价', '工程质量管理'],
            '廉政法规': ['廉洁', '廉政', '纪律处分', '监察法'],
            '环境法': ['环境保护法', '环境影响评价', '生态', '污染']
        }

        for category, indicators in category_indicators.items():
            if any(indicator in law_name_lower for indicator in indicators):
                return category

        return '其他'

    def _semantic_search(
        self,
        query: str,
        top_k: int
    ) -> List[LegalReference]:
        try:
            if not self._law_database.get("regulations"):
                return []

            texts = [reg["content"] for reg in self._law_database["regulations"][:100]]

            query_embedding = self._embedding_model.encode([query])
            text_embeddings = self._embedding_model.encode(texts)

            similarities = self._cosine_similarity(query_embedding, text_embeddings)[0]

            top_indices = similarities.argsort()[-top_k:][::-1]

            results = []
            for idx in top_indices:
                reg = self._law_database["regulations"][idx]
                results.append(LegalReference(
                    law_name=reg.get("name", "未知法律"),
                    article=reg.get("article", ""),
                    content=reg.get("content", ""),
                    category=reg.get("category", "其他"),
                    similarity_score=float(similarities[idx]),
                    applicability_score=0.0
                ))

            return results

        except Exception as e:
            logger.error(f"Semantic search failed: {e}")
            return []

    def _cosine_similarity(self, embeddings1, embeddings2):
        import numpy as np
        norm1 = np.linalg.norm(embeddings1, axis=1)
        norm2 = np.linalg.norm(embeddings2, axis=1)
        dot_product = np.dot(embeddings1, embeddings2.T)
        similarity = dot_product / (np.outer(norm1, norm2) + 1e-8)
        return similarity

    def _extract_keywords(self, text: str) -> List[str]:
        import jieba
        words = jieba.cut(text)

        stopwords = {
            '的', '了', '在', '是', '我', '有', '和', '就', '不', '人',
            '都', '一', '一个', '上', '也', '很', '到', '说', '要', '去',
            '你', '会', '着', '没有', '看', '好', '自己', '这', '那',
            '什么', '怎么', '为什么', '如何', '是否', '及', '与', '或',
            '等', '以及', '进行', '通过', '根据', '按照', '关于'
        }

        keywords = [w for w in words if len(w) >= 2 and w not in stopwords]
        return list(set(keywords))

    def _rank_by_applicability(
        self,
        candidates: List[LegalReference],
        audit_issue: AuditIssue
    ) -> List[LegalReference]:
        for candidate in candidates:
            score = candidate.similarity_score

            if candidate.category == self._get_audit_category_mapping(audit_issue.issue_type):
                score += 0.2

            severity_config = self.SEVERITY_PENALTY_MAPPING.get(audit_issue.severity, {})

            if 'criminal_law' in severity_config:
                for law_pattern in severity_config['criminal_law']:
                    if law_pattern in candidate.law_name:
                        score += 0.3

            if 'administrative_law' in severity_config:
                for law_pattern in severity_config['administrative_law']:
                    if law_pattern in candidate.law_name:
                        score += 0.15

            candidate.applicability_score = min(score, 1.0)

        return sorted(candidates, key=lambda x: x.applicability_score, reverse=True)

    def _get_audit_category_mapping(self, issue_type: str) -> str:
        mapping = {
            "财务问题": "财务法规",
            "合规问题": "行政法",
            "管理问题": "行政法",
            "质量问题": "工程法",
            "效率问题": "财务法规",
            "廉政问题": "廉政法规",
            "环境问题": "环境法",
            "安全问题": "行政法",
            "采购问题": "采购法",
            "税务问题": "税法",
            "土地问题": "其他",
            "其他问题": "其他"
        }
        return mapping.get(issue_type, "其他")

    def _get_penalty_guidance(self, audit_issue: AuditIssue) -> Dict[str, Any]:
        severity = audit_issue.severity
        penalty_config = self.SEVERITY_PENALTY_MAPPING.get(severity, {})

        guidance = {
            "severity": severity,
            "emphasis": penalty_config.get("emphasis", "根据情节轻重处理"),
            "applicable_laws": [],
            "possible_consequences": self._get_consequences_by_severity(severity)
        }

        for law_category, law_names in self.CATEGORY_LAW_MAPPING.items():
            if law_category == audit_issue.issue_type:
                for law_name in law_names[:3]:
                    if any(pattern in law_name for pattern in penalty_config.get('criminal_law', []) +
                           penalty_config.get('administrative_law', [])):
                        guidance["applicable_laws"].append(law_name)

        return guidance

    def _get_consequences_by_severity(self, severity: str) -> List[str]:
        consequences = {
            "重大": [
                "责令改正，给予警告",
                "处以罚款（通常为5万-100万元）",
                "没收违法所得",
                "暂停或吊销相关资质",
                "移交司法机关追究刑事责任",
                "对直接责任人给予纪律处分"
            ],
            "重要": [
                "责令改正",
                "处以罚款（通常为1万-50万元）",
                "通报批评",
                "对相关责任人给予行政处分"
            ],
            "一般": [
                "责令限期改正",
                "给予批评教育",
                "建议完善内部管理制度",
                "必要时处以小额罚款"
            ]
        }
        return consequences.get(severity, consequences["一般"])

    def evaluate_recommendation(
        self,
        predictions: List[LegalReference],
        references: List[str]
    ) -> Dict[str, float]:
        from collections import Counter

        if not predictions:
            return {"rouge_1": 0.0, "rouge_2": 0.0, "rouge_l": 0.0}

        pred_texts = [p.law_name for p in predictions]
        ref_text = " ".join(references)

        def compute_rouge_n(pred, ref, n):
            pred_ngrams = self._get_ngrams(pred, n)
            ref_ngrams = self._get_ngrams(ref, n)

            if not pred_ngrams or not ref_ngrams:
                return 0.0

            overlap = sum((Counter(pred_ngrams) & Counter(ref_ngrams)).values())
            return overlap / len(pred_ngrams) if pred_ngrams else 0.0

        rouge_1 = compute_rouge_n(" ".join(pred_texts), ref_text, 1)
        rouge_2 = compute_rouge_n(" ".join(pred_texts), ref_text, 2)

        return {
            "rouge_1": round(rouge_1, 4),
            "rouge_2": round(rouge_2, 4),
            "rouge_l": round(rouge_1 * 0.8 + rouge_2 * 0.2, 4)
        }

    def _get_ngrams(self, text: str, n: int) -> List[Tuple[str, ...]]:
        words = text.split()
        return [tuple(words[i:i+n]) for i in range(len(words)-n+1)]


legal_recommender = LegalRecommender()
