from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class AuditIssue(BaseModel):
    """审计问题"""

    issue_id: str
    category: str
    description: str
    severity: str
    evidence: List[str]
    regulations: List[str]
    suggestion: str


class AuditEvidence(BaseModel):
    """审计取证"""

    evidence_id: str
    issue_id: str
    evidence_type: str
    content: str
    source_file: str
    page_number: Optional[int] = None


class AuditReportResponse(BaseModel):
    """审计报告数据"""

    project_name: str
    audit_authority: str
    audit_target: str
    audit_period: str
    issues: List[AuditIssue]
    evidences: List[AuditEvidence]
    conclusions: Optional[List[str]] = None
    recommendations: Optional[List[str]] = None
    transfer_cases: Optional[List[dict]] = None
    decision: Optional[dict] = None
