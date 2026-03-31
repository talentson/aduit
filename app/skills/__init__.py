"""
审计系统Skills模块

提供可扩展的技能系统，支持审计分析、报告生成等功能。
"""

from app.skills.audit_skills import (
    DataCollectionSkill,
    DocumentAnalysisSkill,
    KnowledgeQuerySkill,
    OCRSkill,
    ReportGenerationSkill,
)
from app.skills.base import BaseSkill, SkillContext, SkillPriority, SkillResult

__all__ = [
    "BaseSkill",
    "SkillContext",
    "SkillResult",
    "SkillPriority",
    "DocumentAnalysisSkill",
    "ReportGenerationSkill",
    "KnowledgeQuerySkill",
    "OCRSkill",
    "DataCollectionSkill",
]
