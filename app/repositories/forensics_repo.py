from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session

from app.database.models import AuditForensics, EvidenceItem, LegalProvision, ForensicsStatus
from app.repositories.base import BaseRepository


class ForensicsRepository(BaseRepository[AuditForensics]):
    def __init__(self, db: Session):
        super().__init__(AuditForensics, db)

    def get_by_number(self, forensics_number: str) -> Optional[AuditForensics]:
        return self.db.query(AuditForensics).filter(
            AuditForensics.forensics_number == forensics_number
        ).first()

    def list_by_filters(
        self,
        project_name: Optional[str] = None,
        audit_target: Optional[str] = None,
        status: Optional[str] = None,
        page: int = 1,
        page_size: int = 10,
    ) -> List[AuditForensics]:
        query = self.db.query(AuditForensics)
        if project_name:
            query = query.filter(AuditForensics.project_name == project_name)
        if audit_target:
            query = query.filter(AuditForensics.audit_target == audit_target)
        if status:
            query = query.filter(AuditForensics.status == status)
        offset = (page - 1) * page_size
        return query.order_by(AuditForensics.created_at.desc()).offset(offset).limit(page_size).all()

    def count_by_status(self, status: ForensicsStatus) -> int:
        return self.db.query(AuditForensics).filter(
            AuditForensics.status == status
        ).count()

    def get_with_items(self, forensics_id: str) -> Optional[AuditForensics]:
        return self.db.query(AuditForensics).filter(
            AuditForensics.forensics_id == forensics_id
        ).first()

    def delete_evidence_items(self, forensics_id: str) -> None:
        self.db.query(EvidenceItem).filter(
            EvidenceItem.forensics_id == forensics_id
        ).delete()

    def delete_legal_provisions(self, forensics_id: str) -> None:
        self.db.query(LegalProvision).filter(
            LegalProvision.forensics_id == forensics_id
        ).delete()

    def add_evidence_item(self, forensics_id: str, **kwargs) -> EvidenceItem:
        item = EvidenceItem(forensics_id=forensics_id, **kwargs)
        self.db.add(item)
        return item

    def add_legal_provision(self, forensics_id: str, **kwargs) -> LegalProvision:
        provision = LegalProvision(forensics_id=forensics_id, **kwargs)
        self.db.add(provision)
        return provision

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()

    def refresh(self, obj) -> None:
        self.db.refresh(obj)
