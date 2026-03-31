"""
审计文书编号自动生成系统
提供符合《国家审计准则》的文书编号规则
"""

import re
import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional
from dataclasses import dataclass, field

from app.core.logger import logger


class DocumentType(Enum):
    """审计文书类型"""
    # 通知书类
    AUDIT_NOTICE = "audit_notice"                 # 审计通知书
    ECONOMIC_RESPONSIBILITY_NOTICE = "economic_responsibility_notice"  # 经济责任审计通知书
    NATURAL_RESOURCES_NOTICE = "natural_resources_notice"  # 自然资源审计通知书
    SPECIAL_SURVEY_NOTICE = "special_survey_notice"  # 专项审计调查通知书
    
    # 报告类
    AUDIT_REPORT = "audit_report"                 # 审计报告
    AUDIT_REPORT_DRAFT = "audit_report_draft"     # 审计报告（征求意见稿）
    ECONOMIC_RESPONSIBILITY_REPORT = "economic_responsibility_report"  # 经济责任审计报告
    NATURAL_RESOURCES_OPINION = "natural_resources_opinion"  # 自然资源审计意见
    SPECIAL_SURVEY_REPORT = "special_survey_report"  # 专项审计调查报告
    
    # 决定类
    AUDIT_DECISION = "audit_decision"             # 审计决定书
    AUDIT_TRANSFER = "audit_transfer"             # 审计移送处理书
    
    # 工作底稿类
    WORKING_PAPER = "working_paper"              # 审计工作底稿
    EVIDENCE_FORM = "evidence_form"              # 审计取证单
    
    # 其他
    IMPLEMENTATION_PLAN = "implementation_plan"   # 审计实施方案
    WORK_PLAN = "work_plan"                     # 审计工作方案


@dataclass
class DocumentNumberRule:
    """文书编号规则"""
    document_type: DocumentType
    code: str              # 简写代码，如"审报"
    pattern: str           # 编号模式
    example: str           # 示例
    
    # 编号组件
    year: bool = True     # 是否包含年份
    sequence: bool = True  # 是否包含序号
    subtype: str = ""     # 子类型标识


# 定义各类型文书的编号规则
DOCUMENT_NUMBER_RULES = {
    DocumentType.AUDIT_NOTICE: DocumentNumberRule(
        document_type=DocumentType.AUDIT_NOTICE,
        code="审通",
        pattern="{code}{year}{sequence}号",
        example="×审通〔2024〕1号",
        year=True,
        sequence=True
    ),
    DocumentType.ECONOMIC_RESPONSIBILITY_NOTICE: DocumentNumberRule(
        document_type=DocumentType.ECONOMIC_RESPONSIBILITY_NOTICE,
        code="审（委）办经责通",
        pattern="{code}〔{year}〕{sequence}号",
        example="×审（委）办经责通〔2024〕1号",
        year=True,
        sequence=True,
        subtype="经责"
    ),
    DocumentType.NATURAL_RESOURCES_NOTICE: DocumentNumberRule(
        document_type=DocumentType.NATURAL_RESOURCES_NOTICE,
        code="审（委）办资环通",
        pattern="{code}〔{year}〕{sequence}号",
        example="×审（委）办资环通〔2024〕1号",
        year=True,
        sequence=True,
        subtype="资环"
    ),
    DocumentType.SPECIAL_SURVEY_NOTICE: DocumentNumberRule(
        document_type=DocumentType.SPECIAL_SURVEY_NOTICE,
        code="审调通",
        pattern="{code}〔{year}〕{sequence}号",
        example="×审调通〔2024〕1号",
        year=True,
        sequence=True
    ),
    DocumentType.AUDIT_REPORT: DocumentNumberRule(
        document_type=DocumentType.AUDIT_REPORT,
        code="审报",
        pattern="{code}〔{year}〕{sequence}号",
        example="×审报〔2024〕1号",
        year=True,
        sequence=True
    ),
    DocumentType.AUDIT_REPORT_DRAFT: DocumentNumberRule(
        document_type=DocumentType.AUDIT_REPORT_DRAFT,
        code="审报（征求）",
        pattern="{code}〔{year}〕{sequence}号",
        example="×审报（征求）〔2024〕1号",
        year=True,
        sequence=True
    ),
    DocumentType.ECONOMIC_RESPONSIBILITY_REPORT: DocumentNumberRule(
        document_type=DocumentType.ECONOMIC_RESPONSIBILITY_REPORT,
        code="审（委）办经责报",
        pattern="{code}〔{year}〕{sequence}号",
        example="×审（委）办经责报〔2024〕1号",
        year=True,
        sequence=True,
        subtype="经责"
    ),
    DocumentType.AUDIT_DECISION: DocumentNumberRule(
        document_type=DocumentType.AUDIT_DECISION,
        code="审决",
        pattern="{code}〔{year}〕{sequence}号",
        example="×审决〔2024〕1号",
        year=True,
        sequence=True
    ),
    DocumentType.AUDIT_TRANSFER: DocumentNumberRule(
        document_type=DocumentType.AUDIT_TRANSFER,
        code="审移",
        pattern="{code}〔{year}〕{sequence}号",
        example="×审移〔2024〕1号",
        year=True,
        sequence=True
    ),
    DocumentType.WORKING_PAPER: DocumentNumberRule(
        document_type=DocumentType.WORKING_PAPER,
        code="审基",
        pattern="{code}{year}{sequence}",
        example="×审基2024001",
        year=True,
        sequence=True
    ),
    DocumentType.EVIDENCE_FORM: DocumentNumberRule(
        document_type=DocumentType.EVIDENCE_FORM,
        code="审取",
        pattern="{code}{year}{sequence}",
        example="×审取2024001",
        year=True,
        sequence=True
    ),
}


class DocumentNumberGenerator:
    """审计文书编号生成器"""
    
    def __init__(self):
        self._counters: Dict[str, int] = {}
        self._last_date: str = ""
    
    def generate(
        self,
        document_type: DocumentType,
        year: int = None,
        audit_unit_code: str = "×"
    ) -> str:
        """
        生成文书编号
        
        Args:
            document_type: 文书类型
            year: 年份（默认当前年）
            audit_unit_code: 审计机关代码
        
        Returns:
            文书编号
        """
        if year is None:
            year = datetime.now().year
        
        rule = DOCUMENT_NUMBER_RULES.get(document_type)
        if rule is None:
            logger.warning(f"未找到文书类型 {document_type} 的编号规则")
            return f"{audit_unit_code}审〔{year}〕001号"
        
        # 获取序号
        sequence = self._get_next_sequence(document_type, year)
        
        # 构建编号
        number = self._build_number(rule, year, sequence, audit_unit_code)
        
        return number
    
    def _get_next_sequence(self, document_type: DocumentType, year: int) -> int:
        """获取下一个序号"""
        key = f"{document_type.value}_{year}"
        
        # 跨年重置计数器
        current_date = datetime.now().strftime("%Y")
        if self._last_date != current_date:
            self._counters = {}
            self._last_date = current_date
        
        if key not in self._counters:
            self._counters[key] = 0
        
        self._counters[key] += 1
        return self._counters[key]
    
    def _build_number(
        self,
        rule: DocumentNumberRule,
        year: int,
        sequence: int,
        audit_unit_code: str
    ) -> str:
        """构建文书编号"""
        # 格式化序号
        if rule.sequence:
            if "经责" in rule.code or "资环" in rule.code:
                # 经济责任/自然资源：2位数序号
                seq_str = f"{sequence:02d}"
            else:
                seq_str = f"{sequence}"
        
        # 替换组件
        number = rule.pattern
        number = number.replace("{code}", rule.code)
        number = number.replace("{year}", str(year))
        number = number.replace("{sequence}", seq_str)
        
        # 替换审计机关代码
        number = number.replace("×", audit_unit_code)
        
        return number
    
    def parse(self, document_number: str) -> Optional[Dict[str, Any]]:
        """
        解析文书编号
        
        Args:
            document_number: 文书编号
        
        Returns:
            解析结果，包含类型、年份、序号等
        """
        # 尝试匹配各种模式
        patterns = [
            # 模式1: ×审xxx〔2024〕1号
            r"([×✕X]?)([\u4e00-\u9fa5]+)〔?(\d{4})〕?(\d+)(号|)",
            # 模式2: ×审xxx2024001
            r"([×✕X]?)([\u4e00-\u9fa5]+)(\d{4})(\d+)",
        ]
        
        for pattern in patterns:
            match = re.search(pattern, document_number)
            if match:
                groups = match.groups()
                if len(groups) >= 4:
                    return {
                        "unit_code": groups[0] or "×",
                        "code": groups[1],
                        "year": int(groups[2]) if groups[2].isdigit() else None,
                        "sequence": int(groups[3]) if groups[3].isdigit() else None,
                        "original": document_number
                    }
        
        return None
    
    def validate(self, document_number: str, document_type: DocumentType) -> bool:
        """
        验证文书编号格式
        
        Args:
            document_number: 文书编号
            document_type: 文书类型
        
        Returns:
            是否有效
        """
        # 解析编号
        parsed = self.parse(document_number)
        if parsed is None:
            return False
        
        # 检查必填字段
        if not parsed.get("year") or not parsed.get("sequence"):
            return False
        
        # 检查年份合理性
        year = parsed["year"]
        current_year = datetime.now().year
        if year < 1900 or year > current_year + 1:
            return False
        
        return True
    
    def get_next_sequence(self, document_type: DocumentType, year: int = None) -> int:
        """获取下一个序号（不生成编号）"""
        if year is None:
            year = datetime.now().year
        
        key = f"{document_type.value}_{year}"
        return self._counters.get(key, 0) + 1


# 全局编号生成器
document_number_generator = DocumentNumberGenerator()


# 便捷函数
def generate_document_number(
    document_type: DocumentType,
    year: int = None,
    audit_unit_code: str = "×"
) -> str:
    """生成文书编号"""
    return document_number_generator.generate(document_type, year, audit_unit_code)


def validate_document_number(
    document_number: str,
    document_type: DocumentType
) -> bool:
    """验证文书编号"""
    return document_number_generator.validate(document_number, document_type)
