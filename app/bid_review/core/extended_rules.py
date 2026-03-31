import re
import os
import json
import sqlite3
from typing import List, Dict, Optional, Any, Set
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from enum import Enum

from .collusion_detector import CollusionDetector
from ..models import Document, DetectionEvidence, DetectionDimension, EvidenceLevel


class ExtendedRuleType(str, Enum):
    IP_ADDRESS = "ip_address"
    MAC_ADDRESS = "mac_address"
    HARDWARE_SERIAL = "hardware_serial"
    BID_BOND = "bid_bond"
    CONTROL_RELATION = "control_relation"
    BID_PATTERN = "bid_pattern"
    TECHNICAL_ANOMALY = "technical_anomaly"
    PERSONNEL_OVERLAP = "personnel_overlap"
    SEMANTIC_ANOMALY = "semantic_anomaly"
    EDIT_TIME_ANOMALY = "edit_time_anomaly"
    FORMAT_ERROR = "format_error"
    CHAPTER_STRUCTURE = "chapter_structure"
    EMAIL关联 = "email_relation"
    PHONE_SIMILARITY = "phone_similarity"
    ADDRESS_SIMILARITY = "address_similarity"
    BANK_ACCOUNT_SIMILARITY = "bank_account_similarity"
    RESPONSE_TIME = "response_time"
    KEYWORD_DENSITY = "keyword_density"
    DOCUMENT_STRUCTURE = "document_structure"
    SIGNATURE_SIMILARITY = "signature_similarity"


@dataclass
class ExtendedDetectionRule:
    rule_id: str
    rule_name: str
    description: str
    dimension: DetectionDimension
    evidence_level: EvidenceLevel
    patterns: List[str]
    threshold: float
    weight: float
    enabled: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            'rule_id': self.rule_id,
            'rule_name': self.rule_name,
            'description': self.description,
            'dimension': self.dimension.value,
            'evidence_level': self.evidence_level.value,
            'patterns': self.patterns,
            'threshold': self.threshold,
            'weight': self.weight,
            'enabled': self.enabled
        }


class ExtendedCollusionDetector(CollusionDetector):
    EXTENDED_RULES = [
        ExtendedDetectionRule(
            rule_id="R11",
            rule_name="IP地址关联",
            description="检测投标文件中的IP地址是否存在关联",
            dimension=DetectionDimension.TECHNICAL_SIMILARITY,
            evidence_level=EvidenceLevel.DIRECT,
            patterns=[
                r"\b(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\b"
            ],
            threshold=0.0,
            weight=1.0
        ),
        ExtendedDetectionRule(
            rule_id="R12",
            rule_name="MAC地址关联",
            description="检测投标文件中的MAC地址是否存在关联",
            dimension=DetectionDimension.TECHNICAL_SIMILARITY,
            evidence_level=EvidenceLevel.DIRECT,
            patterns=[
                r"\b([0-9A-Fa-f]{2}[:-]){5}([0-9A-Fa-f]{2})\b"
            ],
            threshold=0.0,
            weight=1.0
        ),
        ExtendedDetectionRule(
            rule_id="R13",
            rule_name="硬盘序列号关联",
            description="检测投标文件中的硬盘序列号是否存在关联",
            dimension=DetectionDimension.TECHNICAL_SIMILARITY,
            evidence_level=EvidenceLevel.DIRECT,
            patterns=[
                r"硬盘序列号[:：]\s*([A-Z0-9\-]+)",
                r"Serial\s*(?:Number|No)[:：]\s*([A-Z0-9\-]+)",
                r"HD[S]?N[:：]\s*([A-Z0-9\-]+)"
            ],
            threshold=0.0,
            weight=1.0
        ),
        ExtendedDetectionRule(
            rule_id="R14",
            rule_name="投标保证金关联",
            description="检测不同投标人的保证金账户是否存在关联",
            dimension=DetectionDimension.ENTERPRISE_RELATION,
            evidence_level=EvidenceLevel.DIRECT,
            patterns=[
                r"保证金账户[:：]\s*(\d+)",
                r"保证金账号[:：]\s*(\d+)",
                r"银行账号[:：]\s*(\d+)"
            ],
            threshold=0.0,
            weight=1.0
        ),
        ExtendedDetectionRule(
            rule_id="R15",
            rule_name="控制关系检测",
            description="检测投标人之间是否存在母子公司、同一控制人等关联关系",
            dimension=DetectionDimension.ENTERPRISE_RELATION,
            evidence_level=EvidenceLevel.DIRECT,
            patterns=[
                r"母公司[:：]\s*(\S+)",
                r"子公司[:：]\s*(\S+)",
                r"控股公司[:：]\s*(\S+)",
                r"实际控制人[:：]\s*(\S+)",
                r"同一控制人[:：]\s*(\S+)"
            ],
            threshold=0.0,
            weight=1.0
        ),
        ExtendedDetectionRule(
            rule_id="R16",
            rule_name="投标报价规律性分析",
            description="检测报价是否存在规律性数字、报价离散度异常",
            dimension=DetectionDimension.PRICE_CORRELATION,
            evidence_level=EvidenceLevel.INDIRECT,
            patterns=[],
            threshold=0.8,
            weight=0.8
        ),
        ExtendedDetectionRule(
            rule_id="R17",
            rule_name="技术方案异常相似",
            description="检测技术方案是否存在大段文字雷同",
            dimension=DetectionDimension.TECHNICAL_SIMILARITY,
            evidence_level=EvidenceLevel.INDIRECT,
            patterns=[],
            threshold=0.85,
            weight=0.7
        ),
        ExtendedDetectionRule(
            rule_id="R18",
            rule_name="人员资质异常重叠",
            description="检测项目经理、技术负责人等人员资质是否存在重叠",
            dimension=DetectionDimension.PERSONNEL_OVERLAP,
            evidence_level=EvidenceLevel.INDIRECT,
            patterns=[
                r"建造师[:：]\s*(\S+)",
                r"工程师[:：]\s*(\S+)",
                r"职称[:：]\s*(\S+)"
            ],
            threshold=0.5,
            weight=0.6
        ),
        ExtendedDetectionRule(
            rule_id="R19",
            rule_name="文本相似度异常",
            description="基于语义分析检测文档整体相似度",
            dimension=DetectionDimension.TECHNICAL_SIMILARITY,
            evidence_level=EvidenceLevel.INDIRECT,
            patterns=[],
            threshold=0.9,
            weight=0.75
        ),
        ExtendedDetectionRule(
            rule_id="R20",
            rule_name="标书编辑时间异常",
            description="检测标书编辑时间是否存在集中或规律性",
            dimension=DetectionDimension.METADATA_RELATION,
            evidence_level=EvidenceLevel.AUXILIARY,
            patterns=[
                r"创建时间[:：]\s*([\d\-:\s]+)",
                r"修改时间[:：]\s*([\d\-:\s]+)",
                r"编辑时间[:：]\s*([\d\-:\s]+)"
            ],
            threshold=0.7,
            weight=0.4
        ),
        ExtendedDetectionRule(
            rule_id="R21",
            rule_name="错误格式雷同",
            description="检测文档中错误格式、特殊符号使用是否存在雷同",
            dimension=DetectionDimension.ABNORMAL_PHRASING,
            evidence_level=EvidenceLevel.AUXILIARY,
            patterns=[
                r"[■□▪▫]\s*\S+",
                r"[①②③④⑤]",
                r"[甲乙丙丁戊己庚辛壬癸]"
            ],
            threshold=0.8,
            weight=0.3
        ),
        ExtendedDetectionRule(
            rule_id="R22",
            rule_name="章节结构雷同",
            description="检测文档章节标题结构是否存在高度一致",
            dimension=DetectionDimension.FORMAT_CONSISTENCY,
            evidence_level=EvidenceLevel.AUXILIARY,
            patterns=[],
            threshold=0.9,
            weight=0.35
        ),
        ExtendedDetectionRule(
            rule_id="R23",
            rule_name="电子邮箱关联",
            description="检测电子邮箱是否存在相同域名或相似模式",
            dimension=DetectionDimension.PERSONNEL_OVERLAP,
            evidence_level=EvidenceLevel.INDIRECT,
            patterns=[
                r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"
            ],
            threshold=0.0,
            weight=0.6
        ),
        ExtendedDetectionRule(
            rule_id="R24",
            rule_name="联系电话相似度",
            description="检测联系电话号码段是否存在相似",
            dimension=DetectionDimension.PERSONNEL_OVERLAP,
            evidence_level=EvidenceLevel.INDIRECT,
            patterns=[
                r"电话[:：]\s*(\d{7,11})",
                r"手机[:：]\s*(\d{11})",
                r"联系人[:：]\s*(\S+)\s*(\d{7,11})"
            ],
            threshold=0.8,
            weight=0.55
        ),
        ExtendedDetectionRule(
            rule_id="R25",
            rule_name="地址相似度",
            description="检测注册地址、办公地址是否存在相似",
            dimension=DetectionDimension.ENTERPRISE_RELATION,
            evidence_level=EvidenceLevel.INDIRECT,
            patterns=[
                r"地址[:：]\s*(.+?)(?:\n|$)",
                r"注册地址[:：]\s*(.+?)(?:\n|$)",
                r"办公地址[:：]\s*(.+?)(?:\n|$)"
            ],
            threshold=0.75,
            weight=0.5
        ),
    ]

    def __init__(self, custom_thresholds: Optional[Dict] = None, enabled_rules: Optional[Set[str]] = None):
        super().__init__(custom_thresholds)
        self.extended_rules = {
            rule.rule_id: rule for rule in self.EXTENDED_RULES
        }
        if enabled_rules is not None:
            for rule_id, rule in self.extended_rules.items():
                rule.enabled = rule_id in enabled_rules

    def _analyze_pair(self, doc1: Document, doc2: Document) -> 'BidPairAnalysis':
        evidences: List[DetectionEvidence] = []

        for rule in self.extended_rules.values():
            if not rule.enabled:
                continue

            try:
                rule_evidences = self._apply_rule(rule, doc1, doc2)
                evidences.extend(rule_evidences)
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

    def _apply_rule(self, rule: ExtendedDetectionRule, doc1: Document, doc2: Document) -> List[DetectionEvidence]:
        if rule.rule_id == "R11":
            return self._detect_ip_addresses(doc1, doc2, rule)
        elif rule.rule_id == "R12":
            return self._detect_mac_addresses(doc1, doc2, rule)
        elif rule.rule_id == "R13":
            return self._detect_hardware_serials(doc1, doc2, rule)
        elif rule.rule_id == "R14":
            return self._detect_bid_bonds(doc1, doc2, rule)
        elif rule.rule_id == "R15":
            return self._detect_control_relations(doc1, doc2, rule)
        elif rule.rule_id == "R16":
            return self._detect_bid_patterns(doc1, doc2, rule)
        elif rule.rule_id == "R17":
            return self._detect_technical_anomalies(doc1, doc2, rule)
        elif rule.rule_id == "R18":
            return self._detect_personnel_overlaps(doc1, doc2, rule)
        elif rule.rule_id == "R19":
            return self._detect_semantic_anomalies(doc1, doc2, rule)
        elif rule.rule_id == "R20":
            return self._detect_edit_time_anomalies(doc1, doc2, rule)
        elif rule.rule_id == "R21":
            return self._detect_format_errors(doc1, doc2, rule)
        elif rule.rule_id == "R22":
            return self._detect_chapter_structures(doc1, doc2, rule)
        elif rule.rule_id == "R23":
            return self._detect_emails(doc1, doc2, rule)
        elif rule.rule_id == "R24":
            return self._detect_phone_similarity(doc1, doc2, rule)
        elif rule.rule_id == "R25":
            return self._detect_address_similarity(doc1, doc2, rule)
        return []

    def _detect_ip_addresses(self, doc1: Document, doc2: Document, rule: ExtendedDetectionRule) -> List[DetectionEvidence]:
        evidences = []
        text1 = doc1.full_text
        text2 = doc2.full_text

        ip_pattern = re.compile(rule.patterns[0])
        ips1 = set(ip_pattern.findall(text1))
        ips2 = set(ip_pattern.findall(text2))

        common_ips = ips1 & ips2
        if common_ips:
            evidences.append(DetectionEvidence(
                dimension=rule.dimension,
                level=rule.evidence_level,
                description=f"发现{len(common_ips)}个相同IP地址",
                evidence_text="; ".join(list(common_ips)[:5]),
                source_pages=[],
                similarity_score=1.0
            ))

        return evidences

    def _detect_mac_addresses(self, doc1: Document, doc2: Document, rule: ExtendedDetectionRule) -> List[DetectionEvidence]:
        evidences = []
        text1 = doc1.full_text
        text2 = doc2.full_text

        mac_pattern = re.compile(rule.patterns[0])
        macs1 = set(m.group(0) for m in mac_pattern.finditer(text1))
        macs2 = set(m.group(0) for m in mac_pattern.finditer(text2))

        common_macs = macs1 & macs2
        if common_macs:
            evidences.append(DetectionEvidence(
                dimension=rule.dimension,
                level=rule.evidence_level,
                description=f"发现{len(common_macs)}个相同MAC地址",
                evidence_text="; ".join(list(common_macs)[:5]),
                source_pages=[],
                similarity_score=1.0
            ))

        return evidences

    def _detect_hardware_serials(self, doc1: Document, doc2: Document, rule: ExtendedDetectionRule) -> List[DetectionEvidence]:
        evidences = []
        text1 = doc1.full_text
        text2 = doc2.full_text

        for pattern_str in rule.patterns:
            pattern = re.compile(pattern_str, re.IGNORECASE)
            serials1 = set(pattern.findall(text1))
            serials2 = set(pattern.findall(text2))

            common = serials1 & serials2
            if common:
                evidences.append(DetectionEvidence(
                    dimension=rule.dimension,
                    level=rule.evidence_level,
                    description=f"发现{len(common)}个相同硬件序列号",
                    evidence_text="; ".join(list(common)[:5]),
                    source_pages=[],
                    similarity_score=1.0
                ))

        return evidences

    def _detect_bid_bonds(self, doc1: Document, doc2: Document, rule: ExtendedDetectionRule) -> List[DetectionEvidence]:
        evidences = []
        text1 = doc1.full_text
        text2 = doc2.full_text

        for pattern_str in rule.patterns:
            pattern = re.compile(pattern_str)
            accounts1 = set(pattern.findall(text1))
            accounts2 = set(pattern.findall(text2))

            common = accounts1 & accounts2
            if common:
                evidences.append(DetectionEvidence(
                    dimension=rule.dimension,
                    level=rule.evidence_level,
                    description=f"发现{len(common)}个相同保证金账号",
                    evidence_text="; ".join(list(common)[:5]),
                    source_pages=[],
                    similarity_score=1.0
                ))

        return evidences

    def _detect_control_relations(self, doc1: Document, doc2: Document, rule: ExtendedDetectionRule) -> List[DetectionEvidence]:
        evidences = []
        text1 = doc1.full_text
        text2 = doc2.full_text

        for pattern_str in rule.patterns:
            pattern = re.compile(pattern_str, re.IGNORECASE)
            matches1 = pattern.findall(text1)
            matches2 = pattern.findall(text2)

            common = set(matches1) & set(matches2)
            if common:
                evidences.append(DetectionEvidence(
                    dimension=rule.dimension,
                    level=rule.evidence_level,
                    description=f"发现控制关系：{', '.join(list(common)[:3])}",
                    evidence_text="; ".join(list(common)[:5]),
                    source_pages=[],
                    similarity_score=1.0
                ))

        return evidences

    def _detect_bid_patterns(self, doc1: Document, doc2: Document, rule: ExtendedDetectionRule) -> List[DetectionEvidence]:
        evidences = []
        prices1 = self._extract_prices(doc1.full_text)
        prices2 = self._extract_prices(doc2.full_text)

        if len(prices1) >= 3 and len(prices2) >= 3:
            if self._check_price规律性(prices1) and self._check_price规律性(prices2):
                evidences.append(DetectionEvidence(
                    dimension=rule.dimension,
                    level=rule.evidence_level,
                    description="两家报价均呈现规律性数字特征",
                    evidence_text=f"文档1: {prices1[:5]} | 文档2: {prices2[:5]}",
                    source_pages=[],
                    similarity_score=0.85
                ))

            ratio = self._check_price_ratio(prices1, prices2)
            if ratio and 0.9 <= ratio <= 1.1:
                evidences.append(DetectionEvidence(
                    dimension=rule.dimension,
                    level=rule.evidence_level,
                    description=f"报价接近1:1比例（{ratio:.2f}）",
                    evidence_text=f"文档1报价均值: {sum(prices1)/len(prices1):.2f} | 文档2报价均值: {sum(prices2)/len(prices2):.2f}",
                    source_pages=[],
                    similarity_score=0.8
                ))

        return evidences

    def _detect_technical_anomalies(self, doc1: Document, doc2: Document, rule: ExtendedDetectionRule) -> List[DetectionEvidence]:
        evidences = []
        text1 = doc1.full_text
        text2 = doc2.full_text

        common_substrings = self._find_common_substrings_optimized(text1, text2, min_length=150)
        if len(common_substrings) >= 3:
            evidences.append(DetectionEvidence(
                dimension=rule.dimension,
                level=rule.evidence_level,
                description=f"发现{len(common_substrings)}处大段技术方案雷同",
                evidence_text="; ".join([s[:100] for s in common_substrings[:3]]) + "...",
                source_pages=[],
                similarity_score=0.9
            ))

        return evidences

    def _detect_personnel_overlaps(self, doc1: Document, doc2: Document, rule: ExtendedDetectionRule) -> List[DetectionEvidence]:
        evidences = []
        text1 = doc1.full_text
        text2 = doc2.full_text

        for pattern_str in rule.patterns:
            pattern = re.compile(pattern_str)
            names1 = set(pattern.findall(text1))
            names2 = set(pattern.findall(text2))

            common = names1 & names2
            if common:
                evidences.append(DetectionEvidence(
                    dimension=rule.dimension,
                    level=rule.evidence_level,
                    description=f"发现{len(common)}个相同人员资质",
                    evidence_text="; ".join(list(common)[:5]),
                    source_pages=[],
                    similarity_score=0.7
                ))

        return evidences

    def _detect_semantic_anomalies(self, doc1: Document, doc2: Document, rule: ExtendedDetectionRule) -> List[DetectionEvidence]:
        evidences = []
        similarity = self._calculate_text_similarity(doc1.full_text, doc2.full_text)

        if similarity >= rule.threshold:
            evidences.append(DetectionEvidence(
                dimension=rule.dimension,
                level=rule.evidence_level,
                description=f"文档整体语义相似度极高（{similarity:.2%}）",
                evidence_text=f"相似度: {similarity:.2%}",
                source_pages=[],
                similarity_score=similarity
            ))

        return evidences

    def _detect_edit_time_anomalies(self, doc1: Document, doc2: Document, rule: ExtendedDetectionRule) -> List[DetectionEvidence]:
        evidences = []
        text1 = doc1.full_text
        text2 = doc2.full_text

        for pattern_str in rule.patterns:
            pattern = re.compile(pattern_str)
            times1 = pattern.findall(text1)
            times2 = pattern.findall(text2)

            common_times = set(times1) & set(times2)
            if len(common_times) >= 2:
                evidences.append(DetectionEvidence(
                    dimension=rule.dimension,
                    level=rule.evidence_level,
                    description=f"发现{len(common_times)}个相同编辑时间节点",
                    evidence_text="; ".join(list(common_times)[:5]),
                    source_pages=[],
                    similarity_score=0.6
                ))

        return evidences

    def _detect_format_errors(self, doc1: Document, doc2: Document, rule: ExtendedDetectionRule) -> List[DetectionEvidence]:
        evidences = []
        text1 = doc1.full_text
        text2 = doc2.full_text

        for pattern_str in rule.patterns:
            pattern = re.compile(pattern_str)
            errors1 = pattern.findall(text1)
            errors2 = pattern.findall(text2)

            common = set(errors1) & set(errors2)
            if len(common) >= 3:
                evidences.append(DetectionEvidence(
                    dimension=rule.dimension,
                    level=rule.evidence_level,
                    description=f"发现{len(common)}处相同错误格式",
                    evidence_text="; ".join(list(common)[:5]),
                    source_pages=[],
                    similarity_score=0.5
                ))

        return evidences

    def _detect_chapter_structures(self, doc1: Document, doc2: Document, rule: ExtendedDetectionRule) -> List[DetectionEvidence]:
        evidences = []
        headers1 = self._extract_headers(doc1)
        headers2 = self._extract_headers(doc2)

        if len(headers1) >= 5 and len(headers2) >= 5:
            common_headers = set(headers1) & set(headers2)
            if len(common_headers) / max(len(set(headers1) | set(headers2)), 1) >= rule.threshold:
                evidences.append(DetectionEvidence(
                    dimension=rule.dimension,
                    level=rule.evidence_level,
                    description=f"章节结构高度一致（{len(common_headers)}/{len(set(headers1) | set(headers2))}）",
                    evidence_text="; ".join(list(common_headers)[:10]),
                    source_pages=[],
                    similarity_score=len(common_headers) / max(len(set(headers1) | set(headers2)), 1)
                ))

        return evidences

    def _detect_emails(self, doc1: Document, doc2: Document, rule: ExtendedDetectionRule) -> List[DetectionEvidence]:
        evidences = []
        text1 = doc1.full_text
        text2 = doc2.full_text

        email_pattern = re.compile(rule.patterns[0])
        emails1 = set(email_pattern.findall(text1))
        emails2 = set(email_pattern.findall(text2))

        domain1 = set(e.split('@')[1] if '@' in e else '' for e in emails1)
        domain2 = set(e.split('@')[1] if '@' in e else '' for e in emails2)
        common_domains = domain1 & domain2 - {''}

        if common_domains:
            evidences.append(DetectionEvidence(
                dimension=rule.dimension,
                level=rule.evidence_level,
                description=f"发现{len(common_domains)}个相同邮箱域名",
                evidence_text="; ".join(list(common_domains)[:5]),
                source_pages=[],
                similarity_score=0.8
            ))

        return evidences

    def _detect_phone_similarity(self, doc1: Document, doc2: Document, rule: ExtendedDetectionRule) -> List[DetectionEvidence]:
        evidences = []
        text1 = doc1.full_text
        text2 = doc2.full_text

        phone_pattern = re.compile(r'\d{7,11}')
        phones1 = set(phone_pattern.findall(text1))
        phones2 = set(phone_pattern.findall(text2))

        common_phones = phones1 & phones2
        if common_phones:
            evidences.append(DetectionEvidence(
                dimension=rule.dimension,
                level=rule.evidence_level,
                description=f"发现{len(common_phones)}个相同联系电话",
                evidence_text="; ".join(list(common_phones)[:5]),
                source_pages=[],
                similarity_score=1.0
            ))

        similar_count = 0
        for p1 in phones1:
            for p2 in phones2:
                if p1 != p2 and len(p1) >= 7 and len(p2) >= 7:
                    if p1[:6] == p2[:6] or p1[-6:] == p2[-6:]:
                        similar_count += 1

        if similar_count >= 2:
            evidences.append(DetectionEvidence(
                dimension=rule.dimension,
                level=rule.evidence_level,
                description=f"发现{similar_count}对相似电话号码段",
                evidence_text="电话号码段高度相似",
                source_pages=[],
                similarity_score=0.7
            ))

        return evidences

    def _detect_address_similarity(self, doc1: Document, doc2: Document, rule: ExtendedDetectionRule) -> List[DetectionEvidence]:
        evidences = []
        text1 = doc1.full_text
        text2 = doc2.full_text

        for pattern_str in rule.patterns:
            pattern = re.compile(pattern_str)
            addrs1 = pattern.findall(text1)
            addrs2 = pattern.findall(text2)

            for a1 in addrs1:
                for a2 in addrs2:
                    if len(a1) >= 10 and len(a2) >= 10:
                        similarity = self._calculate_text_similarity(a1, a2)
                        if similarity >= rule.threshold:
                            evidences.append(DetectionEvidence(
                                dimension=rule.dimension,
                                level=rule.evidence_level,
                                description=f"发现相似地址（相似度：{similarity:.2%}）",
                                evidence_text=f"地址1: {a1[:50]}... | 地址2: {a2[:50]}...",
                                source_pages=[],
                                similarity_score=similarity
                            ))

        return evidences

    def enable_rule(self, rule_id: str):
        if rule_id in self.extended_rules:
            self.extended_rules[rule_id].enabled = True

    def disable_rule(self, rule_id: str):
        if rule_id in self.extended_rules:
            self.extended_rules[rule_id].enabled = False

    def get_enabled_rules(self) -> List[str]:
        return [rule_id for rule_id, rule in self.extended_rules.items() if rule.enabled]

    def get_all_rules(self) -> List[Dict[str, Any]]:
        return [rule.to_dict() for rule in self.extended_rules.values()]

    def export_rules(self, file_path: str):
        rules_data = {
            'export_time': datetime.now().isoformat(),
            'rules': [rule.to_dict() for rule in self.extended_rules.values()]
        }
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(rules_data, f, ensure_ascii=False, indent=2)

    def import_rules(self, file_path: str):
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        for rule_data in data.get('rules', []):
            rule_id = rule_data.get('rule_id')
            if rule_id in self.extended_rules:
                self.extended_rules[rule_id].enabled = rule_data.get('enabled', True)