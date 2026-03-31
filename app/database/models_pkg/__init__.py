"""Re-export all models from domain modules for backward compatibility."""

from app.database.models_pkg.auth import (
    PermissionModel,
    RolePermission,
    User,
    UserPermission,
)
from app.database.models_pkg.core import (
    AuditEvidence,
    AuditProject,
    AuditRecord,
    AuditResult,
    AuditRule,
    BankTransaction,
    DetectionHistory,
    Document,
    Regulation,
    SystemLog,
    generate_uuid,
)
from app.database.models_pkg.enums import (
    AlertType,
    AuditStatus,
    ForensicsStatus,
    IssueSeverity,
    KnowledgeCategory,
    MilestoneStatus,
    RectificationStatus,
    RegulationStatus,
    UserRole,
)
from app.database.models_pkg.forensics import (
    AuditForensics,
    EvidenceItem,
    LegalProvision,
)
from app.database.models_pkg.knowledge import (
    AuditKnowledgeLog,
    KnowledgeItem,
    KnowledgeRelation,
    KnowledgeVersion,
)
from app.database.models_pkg.rectification import (
    RectificationAlert,
    RectificationItem,
    RectificationMilestone,
)
from app.database.models_pkg.working_paper import (
    AuditEvidenceForm,
    AuditReport,
    AuditWorkingPaper,
)

__all__ = [
    # Enums
    "UserRole", "IssueSeverity", "AuditStatus", "ForensicsStatus",
    "RectificationStatus", "MilestoneStatus", "AlertType",
    "RegulationStatus", "KnowledgeCategory",
    # Auth
    "PermissionModel", "RolePermission", "UserPermission", "User",
    # Core
    "AuditProject", "AuditRecord", "AuditEvidence", "Document",
    "Regulation", "AuditRule", "BankTransaction", "SystemLog",
    "AuditResult", "DetectionHistory", "generate_uuid",
    # Forensics
    "AuditForensics", "EvidenceItem", "LegalProvision",
    # Working papers
    "AuditWorkingPaper", "AuditEvidenceForm", "AuditReport",
    # Rectification
    "RectificationItem", "RectificationMilestone", "RectificationAlert",
    # Knowledge
    "KnowledgeItem", "KnowledgeVersion", "KnowledgeRelation", "AuditKnowledgeLog",
]
