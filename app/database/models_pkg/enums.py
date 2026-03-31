"""All enumeration types for the audit system."""

import enum


class UserRole(enum.Enum):
    """User role enumeration"""

    ADMIN = "admin"
    AUDITOR = "auditor"
    VIEWER = "viewer"
    GUEST = "guest"


class IssueSeverity(enum.Enum):
    """Audit issue severity"""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class AuditStatus(enum.Enum):
    """Audit status"""

    DRAFT = "draft"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class ForensicsStatus(enum.Enum):
    """Forensics status"""

    DRAFT = "draft"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    REJECTED = "rejected"


class RectificationStatus(enum.Enum):
    """整改状态"""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    OVERDUE = "overdue"
    EXTENDED = "已延期"
    CANCELLED = "cancelled"


class MilestoneStatus(enum.Enum):
    """里程碑状态"""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    OVERDUE = "overdue"
    SKIPPED = "skipped"


class AlertType(enum.Enum):
    """预警类型"""

    DEADLINE_WARNING = "deadline_warning"  # 到期预警
    DEADLINE_CRITICAL = "deadline_critical"  # 紧急预警
    OVERDUE = "overdue"  # 已逾期
    MILESTONE_OVERDUE = "milestone_overdue"  # 里程碑逾期
    STATUS_STUCK = "status_stuck"  # 状态停滞


class RegulationStatus(enum.Enum):
    """法规状态枚举"""

    ACTIVE = "有效"
    ABOLISHED = "废止"
    REVISED = "修订"
    DRAFT = "草案"


class KnowledgeCategory(enum.Enum):
    """知识类别"""

    REGULATION = "法规"
    CASE = "案例"
    BEST_PRACTICE = "最佳实践"
    TECHNICAL = "技术文档"
    ISSUE = "审计问题"
