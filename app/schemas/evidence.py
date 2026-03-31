from datetime import datetime
from typing import List, Optional, Dict, Any

from pydantic import BaseModel


class EvidenceItem(BaseModel):
    """取证项"""
    item_id: str
    description: str
    evidence_type: str
    source_file: str
    content: str
    page_number: Optional[int] = None
    extracted_at: datetime


class LegalProvision(BaseModel):
    """法规定性"""
    regulation_name: str
    article_number: str
    specific_content: str
    application_reason: str


class AuditForensics(BaseModel):
    """审计取证单"""
    id: str
    project_name: str
    audit_target: str
    audit_period: str
    forensics_number: str
    forensics_date: datetime
    matters: str
    evidence_items: List[EvidenceItem]
    legal_provisions: List[LegalProvision]
    auditor_signature: Optional[str] = None
    audit_date: Optional[datetime] = None
    auditee_signature: Optional[str] = None
    auditee_date: Optional[datetime] = None
    status: str  # draft, submitted, approved, rejected
    created_at: datetime
    updated_at: datetime
    

class ForensicsCreate(BaseModel):
    """创建审计取证单"""
    project_name: str
    audit_target: str
    audit_period: str
    matters: str


class ForensicsUpdate(BaseModel):
    """更新审计取证单"""
    matters: Optional[str] = None
    evidence_items: Optional[List[EvidenceItem]] = None
    legal_provisions: Optional[List[LegalProvision]] = None
    auditor_signature: Optional[str] = None
    audit_date: Optional[datetime] = None
    auditee_signature: Optional[str] = None
    auditee_date: Optional[datetime] = None
    status: Optional[str] = None


class ForensicsResponse(BaseModel):
    """审计取证单响应"""
    id: str
    forensics_number: str
    project_name: str
    audit_target: str
    audit_period: str
    matters: str
    evidence_count: int
    legal_provision_count: int
    status: str
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class ForensicsDetailResponse(AuditForensics):
    """审计取证单详细响应"""
    pass


class ForensicsQuery(BaseModel):
    """审计取证单查询"""
    project_name: Optional[str] = None
    audit_target: Optional[str] = None
    status: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    page: int = 1
    page_size: int = 10
