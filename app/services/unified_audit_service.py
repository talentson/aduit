"""统一审计服务，整合审计分析、文档处理、报告生成"""

import json
import re
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime

from app.core.logger import logger


class AuditType(str, Enum):
    """审计类型"""
    FINANCIAL = "financial"
    COMPLIANCE = "compliance"
    PERFORMANCE = "performance"
    COMPREHENSIVE = "comprehensive"


class Severity(str, Enum):
    """严重程度"""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass
class AuditFinding:
    """审计发现"""
    id: str
    title: str
    description: str
    category: str
    severity: str
    evidence: List[str] = field(default_factory=list)
    regulations: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    confidence: float = 0.0
    source: str = ""


@dataclass
class AuditResult:
    """审计结果"""
    document_id: str
    audit_type: str
    findings: List[AuditFinding] = field(default_factory=list)
    summary: str = ""
    risk_level: str = "medium"
    confidence: float = 0.0
    processing_time: float = 0.0
    created_at: str = ""


class UnifiedAuditService:
    """统一审计服务"""

    def __init__(self, llm_service=None, knowledge_service=None):
        self.llm = llm_service
        self.knowledge = knowledge_service

    async def analyze_document(
        self,
        document: Dict[str, Any],
        audit_type: str = "comprehensive",
        options: Optional[Dict[str, Any]] = None
    ) -> AuditResult:
        """分析审计文档"""
        start_time = datetime.now()

        preprocessed = self._preprocess_document(document)

        relevant_knowledge = []
        if self.knowledge:
            relevant_knowledge = self.knowledge.search(
                preprocessed.get("summary", ""),
                search_type="hybrid",
                top_k=10
            )

        findings = self._analyze_content(preprocessed, relevant_knowledge, audit_type)

        risk_level = self._assess_risk_level(findings)
        confidence = self._calculate_confidence(findings, relevant_knowledge)

        processing_time = (datetime.now() - start_time).total_seconds()

        return AuditResult(
            document_id=document.get("id", ""),
            audit_type=audit_type,
            findings=findings,
            summary=self._generate_summary(findings),
            risk_level=risk_level,
            confidence=confidence,
            processing_time=processing_time,
            created_at=datetime.now().isoformat()
        )

    def _preprocess_document(self, document: Dict[str, Any]) -> Dict[str, Any]:
        """预处理文档"""
        content = document.get("content", "")
        
        return {
            "id": document.get("id", ""),
            "content": content,
            "summary": content[:500] if len(content) > 500 else content,
            "keywords": self._extract_keywords(content),
            "amounts": self._extract_amounts(content),
            "dates": self._extract_dates(content),
        }

    def _analyze_content(
        self,
        preprocessed: Dict[str, Any],
        knowledge: List[Any],
        audit_type: str
    ) -> List[AuditFinding]:
        """分析内容"""
        findings = []

        amount_patterns = self._check_amount_issues(preprocessed.get("amounts", []))
        findings.extend(amount_patterns)

        keyword_issues = self._check_keyword_issues(preprocessed.get("keywords", []))
        findings.extend(keyword_issues)

        return findings

    def _check_amount_issues(self, amounts: List[Dict]) -> List[AuditFinding]:
        """检查金额问题"""
        findings = []

        for amount in amounts:
            value = amount.get("value", 0)
            if value > 1000000:
                findings.append(AuditFinding(
                    id=f"amount_{len(findings)}",
                    title="大额资金",
                    description=f"发现大额资金: {value:,.2f}元",
                    category="资金管理",
                    severity=Severity.MEDIUM,
                    evidence=[amount.get("text", "")],
                    confidence=0.7
                ))

        return findings

    def _check_keyword_issues(self, keywords: List[str]) -> List[AuditFinding]:
        """检查关键词问题"""
        findings = []

        risk_keywords = ["违规", "挪用", "侵占", "虚列", "套取", "截留"]

        for keyword in keywords:
            if keyword in risk_keywords:
                findings.append(AuditFinding(
                    id=f"keyword_{len(findings)}",
                    title=f"风险关键词: {keyword}",
                    description=f"发现风险关键词: {keyword}",
                    category="合规风险",
                    severity=Severity.HIGH,
                    evidence=[f"关键词: {keyword}"],
                    confidence=0.8
                ))

        return findings

    def _assess_risk_level(self, findings: List[AuditFinding]) -> str:
        """评估风险等级"""
        if not findings:
            return "low"

        severities = [f.severity for f in findings]

        if Severity.CRITICAL in severities:
            return "critical"
        elif Severity.HIGH in severities:
            return "high"
        elif Severity.MEDIUM in severities:
            return "medium"
        else:
            return "low"

    def _calculate_confidence(
        self,
        findings: List[AuditFinding],
        knowledge: List[Any]
    ) -> float:
        """计算置信度"""
        if not findings:
            return 0.0

        finding_confidence = sum(f.confidence for f in findings) / len(findings)
        knowledge_bonus = min(len(knowledge) * 0.05, 0.2)

        return min(finding_confidence + knowledge_bonus, 1.0)

    def _generate_summary(self, findings: List[AuditFinding]) -> str:
        """生成摘要"""
        if not findings:
            return "未发现审计问题"

        categories = {}
        for f in findings:
            categories[f.category] = categories.get(f.category, 0) + 1

        parts = [f"共发现{len(findings)}个审计问题:"]
        for cat, count in categories.items():
            parts.append(f"- {cat}: {count}个")

        return "\n".join(parts)

    def _extract_keywords(self, content: str) -> List[str]:
        """提取关键词"""
        keywords = ["资金", "预算", "支出", "收入", "合同", "采购", "招标", "违规", "挪用", "侵占"]
        return [kw for kw in keywords if kw in content]

    def _extract_amounts(self, content: str) -> List[Dict]:
        """提取金额"""
        pattern = r'(\d[\d,]*\.?\d*)\s*(?:元|万元|亿元)'
        matches = re.finditer(pattern, content)

        amounts = []
        for match in matches:
            value_str = match.group(1).replace(',', '')
            try:
                value = float(value_str)
                amounts.append({
                    "value": value,
                    "text": match.group(0),
                    "position": match.start()
                })
            except ValueError:
                pass

        return amounts

    def _extract_dates(self, content: str) -> List[str]:
        """提取日期"""
        pattern = r'\d{4}[-/年]\d{1,2}[-/月]\d{1,2}[日]?'
        return re.findall(pattern, content)

    async def generate_report(
        self,
        project_id: str,
        audit_result: AuditResult,
        report_type: str = "standard"
    ) -> Dict[str, Any]:
        """生成审计报告"""
        report = {
            "project_id": project_id,
            "report_type": report_type,
            "generated_at": datetime.now().isoformat(),
            "summary": audit_result.summary,
            "risk_level": audit_result.risk_level,
            "findings_count": len(audit_result.findings),
            "findings": [
                {
                    "title": f.title,
                    "description": f.description,
                    "severity": f.severity,
                    "category": f.category,
                    "recommendations": f.recommendations,
                }
                for f in audit_result.findings
            ]
        }

        return report

    def health_check(self) -> Dict[str, bool]:
        """健康检查"""
        return {
            "llm_service": self.llm is not None,
            "knowledge_service": self.knowledge is not None,
            "overall": True,
        }


def create_unified_audit_service(
    llm_service=None,
    knowledge_service=None
) -> UnifiedAuditService:
    """创建统一审计服务实例"""
    return UnifiedAuditService(llm_service, knowledge_service)
