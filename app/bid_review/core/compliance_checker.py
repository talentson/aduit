import re
import math
from datetime import datetime
from typing import List, Optional, Callable, Tuple, Dict, Any, Set
from collections import Counter
from functools import lru_cache
from ..models import (
    Document, Requirement, BidResponse, ComplianceCheckResult,
    ComplianceLevel, ComplianceReviewReport
)


class SemanticMatcher:
    STOPWORDS: Set[str] = {
        '的', '了', '和', '与', '或', '及', '为', '等',
        '本', '该', '其', '所', '于', '在', '是', '有', '无',
        '不', '也', '就', '都', '而', '且', '但', '并', '或'
    }

    def __init__(self):
        self._vector_cache = {}

    @lru_cache(maxsize=1000)
    def _tokenize(self, text: str) -> Tuple[str, ...]:
        cleaned = re.sub(r'[^\w\s]', ' ', text)
        return tuple(cleaned.split())

    @lru_cache(maxsize=1000)
    def _text_to_vector(self, text: str) -> Tuple[str, Dict[str, float]]:
        words = self._tokenize(text)
        filtered_words = [w for w in words if w not in self.STOPWORDS and len(w) > 1]

        word_counts = Counter(filtered_words)
        total = sum(word_counts.values())

        if total == 0:
            return (text, {})

        return (text, {word: count / total for word, count in word_counts.items()})

    def calculate_similarity(self, text1: str, text2: str) -> float:
        vec1 = self._text_to_vector(text1)
        vec2 = self._text_to_vector(text2)

        dict1 = vec1[1]
        dict2 = vec2[1]

        if not dict1 or not dict2:
            return 0.0

        all_keys = set(dict1.keys()) | set(dict2.keys())
        dot_product = sum(dict1.get(w, 0) * dict2.get(w, 0) for w in all_keys)
        norm1 = math.sqrt(sum(v ** 2 for v in dict1.values()))
        norm2 = math.sqrt(sum(v ** 2 for v in dict2.values()))

        if norm1 == 0 or norm2 == 0:
            return 0.0

        return dot_product / (norm1 * norm2)


class ComplianceChecker:
    FULL_KEYWORDS = [
        r"完全满足", r"完全符合", r"全部满足", r"全部符合",
        r"已满足", r"已符合", r"满足.*要求", r"符合.*规定"
    ]
    PARTIAL_KEYWORDS = [
        r"部分满足", r"部分符合", r"基本满足", r"基本符合",
        r"大部分满足", r"大部分符合", r"部分.*不满足"
    ]
    NON_COMPLIANT_KEYWORDS = [
        r"不满足", r"不符合", r"未满足", r"未符合",
        r"无法满足", r"无法符合", r"违反", r"偏离"
    ]

    def __init__(self):
        self.matcher = SemanticMatcher()
        self.full_patterns = [re.compile(p, re.IGNORECASE) for p in self.FULL_KEYWORDS]
        self.partial_patterns = [re.compile(p, re.IGNORECASE) for p in self.PARTIAL_KEYWORDS]
        self.non_compliant_patterns = [re.compile(p, re.IGNORECASE) for p in self.NON_COMPLIANT_KEYWORDS]

    def find_best_match(
        self,
        requirement: Requirement,
        bid_document: Document,
        top_k: int = 5
    ) -> List[BidResponse]:
        best_matches: List[BidResponse] = []

        requirement_text = requirement.text

        for page in bid_document.content:
            similarity = self.matcher.calculate_similarity(requirement_text, page.text)

            if similarity > 0.1:
                response = BidResponse(
                    requirement_id=requirement.id,
                    matched_content=page.text[:500],
                    similarity_score=similarity,
                    page_ref=page.page_num
                )
                best_matches.append(response)

        best_matches.sort(key=lambda x: x.similarity_score, reverse=True)
        return best_matches[:top_k]

    def determine_compliance(
        self,
        requirement: Requirement,
        matched_response: BidResponse
    ) -> Tuple[ComplianceLevel, str]:
        response_text = matched_response.matched_content
        combined_text = requirement.text + " " + response_text

        for pattern in self.non_compliant_patterns:
            if pattern.search(combined_text):
                return ComplianceLevel.NON_COMPLIANT, self._generate_opinion(requirement, matched_response, ComplianceLevel.NON_COMPLIANT)

        for pattern in self.partial_patterns:
            if pattern.search(combined_text):
                return ComplianceLevel.PARTIAL, self._generate_opinion(requirement, matched_response, ComplianceLevel.PARTIAL)

        for pattern in self.full_patterns:
            if pattern.search(combined_text):
                return ComplianceLevel.FULL, self._generate_opinion(requirement, matched_response, ComplianceLevel.FULL)

        similarity = matched_response.similarity_score

        if similarity >= 0.7:
            return ComplianceLevel.FULL, self._generate_opinion(requirement, matched_response, ComplianceLevel.FULL)
        elif similarity >= 0.4:
            return ComplianceLevel.PARTIAL, self._generate_opinion(requirement, matched_response, ComplianceLevel.PARTIAL)
        else:
            return ComplianceLevel.NON_COMPLIANT, self._generate_opinion(requirement, matched_response, ComplianceLevel.NON_COMPLIANT)

    def _generate_opinion(
        self,
        requirement: Requirement,
        response: Optional[BidResponse],
        level: ComplianceLevel
    ) -> str:
        req_preview = requirement.text[:50]
        score = response.similarity_score if response else 0.0

        opinions = {
            ComplianceLevel.FULL: f"经语义分析，投标文件对招标要求『{req_preview}...』的响应内容与要求高度匹配（相似度：{score:.2%}），判定为完全符合。",
            ComplianceLevel.PARTIAL: f"经语义分析，投标文件对招标要求『{req_preview}...』的响应内容与要求存在一定关联（相似度：{score:.2%}），但部分内容不完整或表述模糊，判定为部分符合，建议人工复核。",
            ComplianceLevel.NON_COMPLIANT: f"经语义分析，投标文件对招标要求『{req_preview}...』的响应内容与要求匹配度较低（相似度：{score:.2%}），未满足招标要求，判定为不符合。",
            ComplianceLevel.NOT_FOUND: f"未能在投标文件中找到对招标要求『{req_preview}...』的有效响应内容，判定为未找到响应。",
            ComplianceLevel.NOT_APPLICABLE: f"招标要求『{req_preview}...』经判定为不适用项。（注：本系统自动判定，仅供参考）"
        }

        return opinions.get(level, opinions[ComplianceLevel.PARTIAL])

    def check_compliance(
        self,
        tender_document: Document,
        bid_document: Document,
        requirements: List[Requirement],
        progress_callback: Optional[Callable[[str, int, int], None]] = None
    ) -> ComplianceReviewReport:
        results: List[ComplianceCheckResult] = []
        critical_violations: List[ComplianceCheckResult] = []

        total = len(requirements)
        for idx, requirement in enumerate(requirements):
            best_matches = self.find_best_match(requirement, bid_document)

            if not best_matches:
                result = ComplianceCheckResult(
                    requirement=requirement,
                    response=None,
                    compliance_level=ComplianceLevel.NOT_FOUND,
                    ai_opinion=self._generate_opinion(requirement, None, ComplianceLevel.NOT_FOUND),
                    evidence_refs=[]
                )
            else:
                best_match = best_matches[0]
                compliance_level, opinion = self.determine_compliance(requirement, best_match)

                result = ComplianceCheckResult(
                    requirement=requirement,
                    response=best_match,
                    compliance_level=compliance_level,
                    ai_opinion=opinion,
                    evidence_refs=[f"第{best_match.page_ref}页" if best_match.page_ref else ""]
                )

            results.append(result)

            if requirement.is_critical and compliance_level != ComplianceLevel.FULL:
                critical_violations.append(result)

            if progress_callback:
                progress_callback("AI审查中", idx + 1, total)

        compliance_stats = {
            level: sum(1 for r in results if r.compliance_level == level)
            for level in ComplianceLevel
        }

        return ComplianceReviewReport(
            tender_file=tender_document.file_name,
            bid_file=bid_document.file_name,
            review_timestamp=tender_document.metadata.get("timestamp") or datetime.now(),
            total_requirements=len(requirements),
            compliance_stats=compliance_stats,
            critical_violations=critical_violations,
            results=results
        )