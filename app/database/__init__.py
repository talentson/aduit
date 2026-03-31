"""
Database Module
Exports database configuration, models, and utilities
"""

from app.database.config import (
    SessionLocal,
    AsyncSessionLocal,
    Base,
    drop_db,
    engine,
    get_database_url,
    get_db,
    init_db,
)
from app.database.models import (
    AuditEvidence,
    AuditProject,
    AuditRecord,
    AuditRule,
    AuditStatus,
    BankTransaction,
    Document,
    IssueSeverity,
    PermissionModel,
    Regulation,
    RolePermission,
    SystemLog,
    User,
    UserPermission,
    UserRole,
)

Permission = PermissionModel

__all__ = [
    # Config
    "Base",
    "get_database_url",
    "get_db",
    "init_db",
    "drop_db",
    "engine",
    "SessionLocal",
    "AsyncSessionLocal",
    # Models
    "User",
    "UserRole",
    "UserPermission",
    "Permission",
    "PermissionModel",
    "RolePermission",
    "AuditProject",
    "AuditRecord",
    "AuditEvidence",
    "Document",
    "Regulation",
    "AuditRule",
    "AuditStatus",
    "IssueSeverity",
    "BankTransaction",
    "SystemLog",
]
