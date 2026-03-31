import re
import math
from typing import List, Dict, Tuple, Optional, Callable, Set
from collections import Counter
from datetime import datetime
from functools import lru_cache
from ..models import (
    Document, DetectionEvidence, DetectionDimension, EvidenceLevel,
    RiskLevel, BidPairAnalysis, CollusionDetectionReport,
    CancellationToken, OperationCancelledException, DetectionPlugin
)


class CollusionDetector:
    EVIDENCE_WEIGHTS = {
        EvidenceLevel.DIRECT: 1.0,
        EvidenceLevel.INDIRECT: 0.6,
        EvidenceLevel.AUXILIARY: 0.3
    }

    RISK_THRESHOLDS = {
        RiskLevel.HIGH: 0.7,
        RiskLevel.MEDIUM: 0.3,
        RiskLevel.LOW: 0.0
    }

    PERSONNEL_PATTERNS = [
        r"项目经理[:：]\s*(\S+)",
        r"技术负责人[:：]\s*(\S+)",
        r"联系人[:：]\s*(\S+)",
        r"电话[:：]\s*(\S+)",
        r"手机[:：]\s*(\S+)",
        r"负责人[:：]\s*(\S+)",
    ]

    ENTERPRISE_PATTERNS = [
        r"企业名称[:：]\s*(\S+)",
        r"公司名称[:：]\s*(\S+)",
        r"单位名称[:：]\s*(\S+)",
        r"法定代表人[:：]\s*(\S+)",
        r"银行账号[:：]\s*(\d+)",
        r"开户行[:：]\s*(\S+)",
    ]

    PRICE_PATTERN = re.compile(r"(?:¥|RMB|元|rmb)?\s*(\d+(?:,\d{3})*(?:\.\d{2})?)\s*(?:元|万)?")
    QUAL_PATTERN = re.compile(r"[\u4e00-\u9fa5]{2,10}(?:资质|认证|证书|业绩)")
    HEADER_PATTERN = re.compile(r"^第[一二三四五六七八九十\d]+[章节条部]")

    TYPO_KEYWORDS = ["象证", "幸不幸", "等等", "混混", "沉沉", "密密"]

    def __init__(self, custom_thresholds: Optional[Dict[RiskLevel, float]] = None):
        self.personnel_patterns = [re.compile(p, re.IGNORECASE) for p in self.PERSONNEL_PATTERNS]
        self.enterprise_patterns = [re.compile(p, re.IGNORECASE) for p in self.ENTERPRISE_PATTERNS]
        self._plugins: List[DetectionPlugin] = []
        self.thresholds = {**self.RISK_THRESHOLDS, **(custom_thresholds or {})}

    def register_plugin(self, plugin: DetectionPlugin):
        self._plugins.append(plugin)

    def detect(
        self,
        documents: List[Document],
        progress_callback: Optional[Callable[[str, int, int], None]] = None,
        cancellation_token: Optional[CancellationToken] = None
    ) -> CollusionDetectionReport:
        bid_files = [doc.file_name for doc in documents]
        pair_analyses: List[BidPairAnalysis] = []

        total_pairs = len(documents) * (len(documents) - 1) // 2
        pair_count = 0

        for i in range(len(documents)):
            for j in range(i + 1, len(documents)):
                if cancellation_token and cancellation_token.is_cancelled:
                    raise OperationCancelledException("Operation was cancelled")

                analysis = self._analyze_pair(documents[i], documents[j])
                pair_analyses.append(analysis)
                pair_count += 1

                if progress_callback:
                    progress_callback("串标分析中", pair_count, total_pairs)

        risk_distribution = self._calculate_risk_distribution(pair_analyses)

        return CollusionDetectionReport(
            bid_files=bid_files,
            analysis_timestamp=datetime.now(),
            total_pairs=total_pairs,
            risk_distribution=risk_distribution,
            pair_analyses=pair_analyses
        )

    def _analyze_pair(self, doc1: Document, doc2: Document) -> BidPairAnalysis:
        evidences: List[DetectionEvidence] = []

        personnel_ev = self._detect_personnel_overlap(doc1, doc2)
        if personnel_ev:
            evidences.extend(personnel_ev)

        enterprise_ev = self._detect_enterprise_relation(doc1, doc2)
        if enterprise_ev:
            evidences.extend(enterprise_ev)

        technical_ev = self._detect_technical_similarity(doc1, doc2)
        if technical_ev:
            evidences.extend(technical_ev)

        price_ev = self._detect_price_correlation(doc1, doc2)
        if price_ev:
            evidences.extend(price_ev)

        qualification_ev = self._detect_qualification_overlap(doc1, doc2)
        if qualification_ev:
            evidences.extend(qualification_ev)

        format_ev = self._detect_format_consistency(doc1, doc2)
        if format_ev:
            evidences.extend(format_ev)

        phrasing_ev = self._detect_abnormal_phrasing(doc1, doc2)
        if phrasing_ev:
            evidences.extend(phrasing_ev)

        metadata_ev = self._detect_metadata_relation(doc1, doc2)
        if metadata_ev:
            evidences.extend(metadata_ev)

        for plugin in self._plugins:
            try:
                plugin_evidences = plugin.detect(doc1, doc2)
                evidences.extend(plugin_evidences)
            except Exception:
                pass

        risk_score = self._calculate_risk_score(evidences)
        risk_level = self._determine_risk_level(risk_score)

        evidence_count = self._count_by_dimension(evidences)

        summary = self._generate_summary(doc1.file_name, doc2.file_name, risk_level, evidences)

        return BidPairAnalysis(
            bid_pair=(doc1.file_name, doc2.file_name),
            risk_level=risk_level,
            risk_score=risk_score,
            evidence_count=evidence_count,
            evidences=evidences,
            summary=summary
        )

    def _detect_personnel_overlap(
        self,
        doc1: Document,
        doc2: Document
    ) -> List[DetectionEvidence]:
        evidences: List[DetectionEvidence] = []
        text1 = doc1.full_text
        text2 = doc2.full_text

        personnel1 = self._extract_personnel_info(text1)
        personnel2 = self._extract_personnel_info(text2)

        for key, values1 in personnel1.items():
            if key in personnel2:
                values2 = personnel2[key]
                for v1 in values1:
                    for v2 in values2:
                        if self._is_same_entity(v1, v2):
                            pages1 = self._find_pages_with_text(doc1, v1)
                            pages2 = self._find_pages_with_text(doc2, v2)

                            evidences.append(DetectionEvidence(
                                dimension=DetectionDimension.PERSONNEL_OVERLAP,
                                level=EvidenceLevel.DIRECT,
                                description=f"发现相同{key}：{v1}",
                                evidence_text=f"文档1: {v1} | 文档2: {v2}",
                                source_pages=pages1 + pages2,
                                similarity_score=1.0
                            ))

        return evidences

    def _detect_enterprise_relation(
        self,
        doc1: Document,
        doc2: Document
    ) -> List[DetectionEvidence]:
        evidences: List[DetectionEvidence] = []
        text1 = doc1.full_text
        text2 = doc2.full_text

        enterprise1 = self._extract_enterprise_info(text1)
        enterprise2 = self._extract_enterprise_info(text2)

        for key, values1 in enterprise1.items():
            if key in enterprise2:
                values2 = enterprise2[key]
                for v1 in values1:
                    for v2 in values2:
                        if self._is_same_entity(v1, v2):
                            pages1 = self._find_pages_with_text(doc1, v1)
                            pages2 = self._find_pages_with_text(doc2, v2)

                            evidences.append(DetectionEvidence(
                                dimension=DetectionDimension.ENTERPRISE_RELATION,
                                level=EvidenceLevel.DIRECT,
                                description=f"发现相同{key}：{v1}",
                                evidence_text=f"文档1: {v1} | 文档2: {v2}",
                                source_pages=pages1 + pages2,
                                similarity_score=1.0
                            ))

        bank1_list = enterprise1.get("银行账号", [])
        bank2_list = enterprise2.get("银行账号", [])
        for bank1 in bank1_list:
            for bank2 in bank2_list:
                if bank1 and bank2 and bank1 == bank2:
                    evidences.append(DetectionEvidence(
                        dimension=DetectionDimension.ENTERPRISE_RELATION,
                        level=EvidenceLevel.DIRECT,
                        description=f"发现相同银行账号：{bank1}",
                        evidence_text=f"文档1: {bank1} | 文档2: {bank2}",
                        source_pages=[],
                        similarity_score=1.0
                    ))

        return evidences

    def _detect_technical_similarity(
        self,
        doc1: Document,
        doc2: Document
    ) -> List[DetectionEvidence]:
        evidences: List[DetectionEvidence] = []
        text1 = doc1.full_text
        text2 = doc2.full_text

        similarity = self._calculate_text_similarity(text1, text2)

        if similarity > 0.8:
            evidences.append(DetectionEvidence(
                dimension=DetectionDimension.TECHNICAL_SIMILARITY,
                level=EvidenceLevel.INDIRECT,
                description=f"技术方案高度相似（相似度：{similarity:.2%}）",
                evidence_text=f"整体相似度：{similarity:.2%}",
                source_pages=[],
                similarity_score=similarity
            ))

        common_substrings = self._find_common_substrings_optimized(text1, text2, min_length=100)
        for substring in common_substrings[:5]:
            evidences.append(DetectionEvidence(
                dimension=DetectionDimension.TECHNICAL_SIMILARITY,
                level=EvidenceLevel.INDIRECT,
                description="发现大段技术方案雷同",
                evidence_text=substring[:200] + "...",
                source_pages=[],
                similarity_score=0.9
            ))

        return evidences

    def _detect_price_correlation(
        self,
        doc1: Document,
        doc2: Document
    ) -> List[DetectionEvidence]:
        evidences: List[DetectionEvidence] = []
        text1 = doc1.full_text
        text2 = doc2.full_text

        prices1 = self._extract_prices(text1)
        prices2 = self._extract_prices(text2)

        if len(prices1) >= 2 and len(prices2) >= 2:
            ratio = self._check_price_ratio(prices1, prices2)
            if ratio is not None:
                evidences.append(DetectionEvidence(
                    dimension=DetectionDimension.PRICE_CORRELATION,
                    level=EvidenceLevel.INDIRECT,
                    description=f"报价呈固定比例关系（比例：{ratio:.2f}）",
                    evidence_text=f"文档1报价: {prices1[:5]} | 文档2报价: {prices2[:5]}",
                    source_pages=[],
                    similarity_score=0.85
                ))

        if self._check_price_regularity(prices1) and self._check_price_regularity(prices2):
            evidences.append(DetectionEvidence(
                dimension=DetectionDimension.PRICE_CORRELATION,
                level=EvidenceLevel.INDIRECT,
                description="两家报价均呈现规律性数字特征",
                evidence_text=f"文档1报价规律 | 文档2报价规律",
                source_pages=[],
                similarity_score=0.75
            ))

        return evidences

    def _detect_qualification_overlap(
        self,
        doc1: Document,
        doc2: Document
    ) -> List[DetectionEvidence]:
        evidences: List[DetectionEvidence] = []
        text1 = doc1.full_text
        text2 = doc2.full_text

        qualifications1 = self._extract_qualifications(text1)
        qualifications2 = self._extract_qualifications(text2)

        common = set(qualifications1) & set(qualifications2)
        if common:
            common_list = list(common)[:10]
            similarity = len(common) / max(len(set(qualifications1) | set(qualifications2)), 1)

            evidences.append(DetectionEvidence(
                dimension=DetectionDimension.QUALIFICATION_OVERLAP,
                level=EvidenceLevel.INDIRECT,
                description=f"发现{len(common)}项相同资质业绩",
                evidence_text="; ".join(common_list),
                source_pages=[],
                similarity_score=similarity
            ))

        return evidences

    def _detect_format_consistency(
        self,
        doc1: Document,
        doc2: Document
    ) -> List[DetectionEvidence]:
        evidences: List[DetectionEvidence] = []

        headers1 = self._extract_headers(doc1)
        headers2 = self._extract_headers(doc2)

        if headers1 == headers2 and len(headers1) > 5:
            evidences.append(DetectionEvidence(
                dimension=DetectionDimension.FORMAT_CONSISTENCY,
                level=EvidenceLevel.AUXILIARY,
                description="目录结构完全一致",
                evidence_text=" | ".join(headers1[:10]),
                source_pages=[],
                similarity_score=1.0
            ))

        return evidences

    def _detect_abnormal_phrasing(
        self,
        doc1: Document,
        doc2: Document
    ) -> List[DetectionEvidence]:
        evidences: List[DetectionEvidence] = []
        text1 = doc1.full_text
        text2 = doc2.full_text

        typos1 = self._find_typos(text1)
        typos2 = self._find_typos(text2)

        common_typos = set(typos1) & set(typos2)
        if common_typos:
            evidences.append(DetectionEvidence(
                dimension=DetectionDimension.ABNORMAL_PHRASING,
                level=EvidenceLevel.AUXILIARY,
                description=f"发现{len(common_typos)}处相同异常表述/错别字",
                evidence_text="; ".join(list(common_typos)[:5]),
                source_pages=[],
                similarity_score=len(common_typos) / max(len(set(typos1) | set(typos2)), 1)
            ))

        unique_phrases1 = self._extract_unique_phrases(text1)
        unique_phrases2 = self._extract_unique_phrases(text2)
        common_phrases = unique_phrases1 & unique_phrases2

        if common_phrases:
            long_common = [p for p in common_phrases if len(p) > 50]
            if long_common:
                evidences.append(DetectionEvidence(
                    dimension=DetectionDimension.ABNORMAL_PHRASING,
                    level=EvidenceLevel.AUXILIARY,
                    description=f"发现{len(long_common)}处相同非通用表述",
                    evidence_text="; ".join([p[:50] for p in long_common[:3]]) + "...",
                    source_pages=[],
                    similarity_score=0.7
                ))

        return evidences

    def _detect_metadata_relation(
        self,
        doc1: Document,
        doc2: Document
    ) -> List[DetectionEvidence]:
        evidences: List[DetectionEvidence] = []

        meta1 = doc1.metadata
        meta2 = doc2.metadata

        if meta1.get("producer") and meta2.get("producer"):
            if meta1["producer"] == meta2["producer"]:
                evidences.append(DetectionEvidence(
                    dimension=DetectionDimension.METADATA_RELATION,
                    level=EvidenceLevel.AUXILIARY,
                    description=f"使用相同PDF创建工具：{meta1['producer']}",
                    evidence_text=f"文档1: {meta1['producer']} | 文档2: {meta2['producer']}",
                    source_pages=[],
                    similarity_score=1.0
                ))

        if meta1.get("creator") and meta2.get("creator"):
            if meta1["creator"] == meta2["creator"]:
                evidences.append(DetectionEvidence(
                    dimension=DetectionDimension.METADATA_RELATION,
                    level=EvidenceLevel.AUXILIARY,
                    description=f"使用相同文档创建工具：{meta1['creator']}",
                    evidence_text=f"文档1: {meta1['creator']} | 文档2: {meta2['creator']}",
                    source_pages=[],
                    similarity_score=1.0
                ))

        return evidences

    def _extract_personnel_info(self, text: str) -> Dict[str, List[str]]:
        info = {}
        for pattern in self.personnel_patterns:
            key = pattern.pattern.split(":")[0].replace("(", "").replace(")", "")
            matches = pattern.findall(text)
            if matches:
                info[key] = matches if isinstance(matches, list) else [matches]
        return info

    def _extract_enterprise_info(self, text: str) -> Dict[str, List[str]]:
        info = {}
        for pattern in self.enterprise_patterns:
            key = pattern.pattern.split(":")[0].replace("(", "").replace(")", "")
            matches = pattern.findall(text)
            if matches:
                info[key] = matches if isinstance(matches, list) else [matches]
        return info

    def _extract_prices(self, text: str) -> List[float]:
        matches = self.PRICE_PATTERN.findall(text)
        prices = []
        for m in matches:
            try:
                price = float(m.replace(",", ""))
                if self._is_valid_price(price):
                    prices.append(price)
            except ValueError:
                continue
        return prices

    def _is_valid_price(self, price: float) -> bool:
        return 100 < price < 100000000

    def _extract_qualifications(self, text: str) -> List[str]:
        return self.QUAL_PATTERN.findall(text)

    def _extract_headers(self, doc: Document) -> List[str]:
        headers = []
        for page in doc.content:
            for line in page.text.split("\n"):
                line = line.strip()
                if self.HEADER_PATTERN.match(line):
                    headers.append(line)
        return headers

    def _find_typos(self, text: str) -> List[str]:
        return [typo for typo in self.TYPO_KEYWORDS if typo in text]

    def _extract_unique_phrases(self, text: str) -> Set[str]:
        sentences = re.split(r"[。；！]", text)
        unique = set()
        for s in sentences:
            s = s.strip()
            if 20 < len(s) < 200:
                unique.add(s)
        return unique

    def _is_same_entity(self, val1: str, val2: str) -> bool:
        if not val1 or not val2:
            return False
        val1 = val1.strip().lower()
        val2 = val2.strip().lower()
        if val1 == val2:
            return True
        if len(val1) >= 2 and len(val2) >= 2:
            if val1[:2] == val2[:2]:
                return True
        return False

    def _find_pages_with_text(self, doc: Document, text: str) -> List[int]:
        pages = []
        for page in doc.content:
            if text in page.text:
                pages.append(page.page_num)
        return pages

    @lru_cache(maxsize=1024)
    def _calculate_text_similarity(self, text1: str, text2: str) -> float:
        words1 = set(text1.split())
        words2 = set(text2.split())

        intersection = words1 & words2
        union = words1 | words2

        if not union:
            return 0.0

        return len(intersection) / len(union)

    def _find_common_substrings_optimized(
        self,
        text1: str,
        text2: str,
        min_length: int = 100
    ) -> List[str]:
        words1 = text1.split()
        words2_set = set(text2.split())
        common = []
        window = 20

        for i in range(len(words1) - window):
            phrase = " ".join(words1[i:i + window])
            if phrase in words2_set and len(phrase) >= min_length:
                common.append(phrase)

        return list(set(common))

    def _check_price_ratio(
        self,
        prices1: List[float],
        prices2: List[float]
    ) -> Optional[float]:
        if len(prices1) < 2 or len(prices2) < 2:
            return None

        avg1 = sum(prices1) / len(prices1)
        avg2 = sum(prices2) / len(prices2)

        if avg1 == 0 or avg2 == 0:
            return None

        ratio = avg1 / avg2
        if 0.8 <= ratio <= 1.25:
            return ratio

        return None

    def _check_price_regularity(self, prices: List[float]) -> bool:
        if len(prices) < 3:
            return False

        diffs = [prices[i + 1] - prices[i] for i in range(len(prices) - 1)]
        if not diffs:
            return False
        mean_diff = sum(diffs) / len(diffs)
        variance = sum((d - mean_diff) ** 2 for d in diffs) / len(diffs)

        return variance < 1000

    def _calculate_risk_score(self, evidences: List[DetectionEvidence]) -> float:
        if not evidences:
            return 0.0

        total_weight = 0.0
        weighted_sum = 0.0

        for evidence in evidences:
            weight = self.EVIDENCE_WEIGHTS.get(evidence.level, 0.3)
            weighted_sum += weight * evidence.similarity_score
            total_weight += weight

        if total_weight == 0:
            return 0.0

        return min(weighted_sum / total_weight, 1.0)

    def _determine_risk_level(self, score: float) -> RiskLevel:
        if score >= self.thresholds[RiskLevel.HIGH]:
            return RiskLevel.HIGH
        elif score >= self.thresholds[RiskLevel.MEDIUM]:
            return RiskLevel.MEDIUM
        else:
            return RiskLevel.LOW

    def _calculate_risk_distribution(self, pair_analyses: List[BidPairAnalysis]) -> Dict[RiskLevel, int]:
        distribution = {
            RiskLevel.HIGH: 0,
            RiskLevel.MEDIUM: 0,
            RiskLevel.LOW: 0
        }
        for analysis in pair_analyses:
            distribution[analysis.risk_level] = distribution.get(analysis.risk_level, 0) + 1
        return distribution

    def _count_by_dimension(self, evidences: List[DetectionEvidence]) -> Dict[str, int]:
        counts = {}
        for ev in evidences:
            dim = ev.dimension.value
            counts[dim] = counts.get(dim, 0) + 1
        return counts

    def _generate_summary(
        self,
        file1: str,
        file2: str,
        risk_level: RiskLevel,
        evidences: List[DetectionEvidence]
    ) -> str:
        direct = sum(1 for e in evidences if e.level == EvidenceLevel.DIRECT)
        indirect = sum(1 for e in evidences if e.level == EvidenceLevel.INDIRECT)
        auxiliary = sum(1 for e in evidences if e.level == EvidenceLevel.AUXILIARY)

        summary = f"【{file1}】与【{file2}】串标分析摘要：\n"
        summary += f"风险等级：{risk_level.value}\n"
        summary += f"发现证据：一级证据{direct}项，二级证据{indirect}项，三级线索{auxiliary}项\n"

        if evidences:
            dims = list(set(e.dimension.value for e in evidences))
            summary += f"涉及维度：{'、'.join(dims)}\n"

        return summary