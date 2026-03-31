"""
项目领域值对象和枚举定义
"""

from enum import Enum


class ProjectStatus(str, Enum):
    """项目状态枚举"""
    DRAFT = "draft"              # 创建中
    IN_PROGRESS = "in_progress"  # 进行中
    COMPLETED = "completed"      # 已完成
    ARCHIVED = "archived"        # 已归档
    
    @classmethod
    def get_description(cls, status: 'ProjectStatus') -> str:
        """获取状态描述"""
        descriptions = {
            cls.DRAFT: "创建中",
            cls.IN_PROGRESS: "进行中",
            cls.COMPLETED: "已完成",
            cls.ARCHIVED: "已归档"
        }
        return descriptions.get(status, "未知状态")


class ReportStatus(str, Enum):
    """报告状态枚举"""
    DRAFT = "draft"                    # 草稿
    PENDING_REVIEW = "pending_review"  # 待审查
    APPROVED = "approved"              # 已批准
    PUBLISHED = "published"            # 已发布
    
    @classmethod
    def get_description(cls, status: 'ReportStatus') -> str:
        """获取状态描述"""
        descriptions = {
            cls.DRAFT: "草稿",
            cls.PENDING_REVIEW: "待审查",
            cls.APPROVED: "已批准",
            cls.PUBLISHED: "已发布"
        }
        return descriptions.get(status, "未知状态")


class ReviewResult(str, Enum):
    """审查结果枚举"""
    APPROVED = "approved"   # 通过
    REJECTED = "rejected"   # 不通过
    
    @classmethod
    def get_description(cls, result: 'ReviewResult') -> str:
        """获取结果描述"""
        descriptions = {
            cls.APPROVED: "通过",
            cls.REJECTED: "不通过"
        }
        return descriptions.get(result, "未知结果")


class DocumentType(str, Enum):
    """文档类型枚举"""
    AUDIT_PLAN = "audit_plan"           # 审计计划
    EVIDENCE_FORM = "evidence_form"     # 证据表单
    WORKPAPER = "workpaper"             # 工作底稿
    AUDIT_REPORT = "audit_report"       # 审计报告
    
    @classmethod
    def get_description(cls, doc_type: 'DocumentType') -> str:
        """获取类型描述"""
        descriptions = {
            cls.AUDIT_PLAN: "审计计划",
            cls.EVIDENCE_FORM: "证据表单",
            cls.WORKPAPER: "工作底稿",
            cls.AUDIT_REPORT: "审计报告"
        }
        return descriptions.get(doc_type, "未知类型")


class IssueSeverity(str, Enum):
    """问题严重程度枚举"""
    CRITICAL = "critical"  # 严重
    HIGH = "high"          # 高
    MEDIUM = "medium"      # 中
    LOW = "low"            # 低
    INFO = "info"          # 信息
    
    @classmethod
    def get_description(cls, severity: 'IssueSeverity') -> str:
        """获取严重程度描述"""
        descriptions = {
            cls.CRITICAL: "严重",
            cls.HIGH: "高",
            cls.MEDIUM: "中",
            cls.LOW: "低",
            cls.INFO: "信息"
        }
        return descriptions.get(severity, "未知")


class FiscalYear:
    """财政年度值对象"""
    
    def __init__(self, year: str):
        self._value = year
        self._validate()
    
    def _validate(self):
        """验证财政年度格式"""
        if not self._value:
            raise ValueError("财政年度不能为空")
        
        if len(self._value) != 4:
            raise ValueError("财政年度格式错误,应为YYYY格式")
        
        try:
            year_int = int(self._value)
            if not (2000 <= year_int <= 2100):
                raise ValueError("财政年度必须在2000-2100之间")
        except ValueError:
            raise ValueError("财政年度必须为数字")
    
    @property
    def value(self) -> str:
        return self._value
    
    def __str__(self) -> str:
        return self._value
    
    def __eq__(self, other) -> bool:
        if isinstance(other, FiscalYear):
            return self._value == other._value
        return False
    
    def __hash__(self) -> int:
        return hash(self._value)
