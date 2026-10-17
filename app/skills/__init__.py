"""审计AI大模型Skills技能库

为AI审计分析大模型提供可扩展的技能系统。

核心组件:
- BaseSkill: 技能抽象基类
- SkillContext: 技能执行上下文
- SkillResult: 标准化执行结果
- SkillManager: 技能注册、匹配、执行管理器
- SkillOrchestrator: 技能流水线编排器

内置核心审计技能(34个):
基础技能(6):
- document_analysis: 文档审计分析(规则引擎+LLM双模式)
- regulation_query: 法规查询
- risk_assessment: 风险评估
- cross_validation: 交叉验证
- report_draft: 审计报告草拟
- audit_chat: 审计对话问答

文书技能(4):
- audit_document_standard: 审计文书撰写通用规范
- government_investment_report: 政府投资项目审计报告撰写
- economy_responsibility_report: 经济责任审计报告撰写(双署名、责任认定)
- audit_notice_and_referral: 审计通知书/决定书/移送处理书撰写

专业技能(3):
- audit_law_reference: 法规引用与问题定性配对
- audit_methodology: 审计方法论与红旗指标
- chen_yiwei_perspective: 陈奕蔚会计准则专业咨询视角

方法论技能(8):
- gov_audit_classification: 政府审计业务分类(八大类型)
- governance_audit: 治理审计与问题定性(四维风险/三个区分开来)
- construction_audit_method: 建设项目审计方法(EPC/招投标/结算)
- audit_methodology_enhanced: 审计方法论与红旗指标(增强版:PPP/隐债/大数据)
- audit_report_writing: 审计报告撰写指导(六标准/三段式/专报三跳)
- audit_law_reference_enhanced: 审计法规引用(增强版:九类法规库)
- audit_document_full: 全类型审计文书生成(11种文书)
- audit_notice_referral_enhanced: 审计通知书/决定书/移送书(增强版:四要素/五移送/证据链)

专项审计技能(9):
- ppp_special_audit: PPP专项审计(五阶段二十七维度)
- big_data_audit: 大数据审计(Python/OCR/异常检测)
- performance_audit: 绩效审计(5E/VFM框架)
- compliance_audit: 合规审计(行为/决策/程序/管理)
- financial_audit: 财务审计(SPV/舞弊/小金库)
- internal_control_audit: 内部控制审计(COSO五要素)
- institution_audit: 制度审计(五缺陷类型/防未病)
- risk_management_audit: 风险管理审计(政府债务/隐债/风险分配)
- special_investigation: 专项审计调查(政策审计/专报/宏观分析)

专家视角技能(4):
- shixian_perspective: 时现视角(建设项目全流程/PPP/防未病)
- yinping_perspective: 尹平视角(体制改革/免疫系统/国家治理)
- zhengshiqiao_perspective: 郑石桥视角(整改闭环/责任认定/问责)
- advisory_board: 专家顾问团(多视角综合评审/研究型审计)

使用示例:
    from app.skills import SkillManager, SkillOrchestrator, SkillContext

    manager = SkillManager()
    context = SkillContext(query="请分析这份审计报告", documents=[{"content": "..."}])
    result = await manager.execute_best_skill("请分析这份审计报告", context)
"""
from __future__ import annotations

from app.skills.agent import AuditSkillAgent
from app.skills.audit_skills import (
    AuditChatSkill,
    CrossValidationSkill,
    DocumentAnalysisSkill,
    RegulationQuerySkill,
    ReportDraftSkill,
    RiskAssessmentSkill,
)
from app.skills.audit_writing_skills import (
    AuditDocumentStandardSkill,
    AuditMethodologySkill,
    AuditNoticeAndReferralSkill,
    ChenYiweiPerspectiveSkill,
    EconomyResponsibilityReportSkill,
    GovernmentInvestmentReportSkill,
    LawReferenceSkill,
)
from app.skills.base import (
    BaseSkill,
    ExecutionType,
    SkillCategory,
    SkillContext,
    SkillError,
    SkillExecutionError,
    SkillNotFoundError,
    SkillPriority,
    SkillResult,
    SkillStatus,
    SkillValidationError,
)
from app.skills.execution_context import ExecutionContext, ExecutionPlan, ExecutionTraceEntry
from app.skills.gov_audit_method_skills import (
    AuditDocumentFullSkill,
    AuditLawReferenceEnhancedSkill,
    AuditMethodologyEnhancedSkill,
    AuditNoticeReferralEnhancedSkill,
    AuditReportWritingSkill,
    ConstructionAuditMethodSkill,
    GovAuditClassificationSkill,
    GovernanceAuditSkill,
)
from app.skills.gov_audit_perspective_skills import (
    AdvisoryBoardSkill,
    ShiXianPerspectiveSkill,
    YinPingPerspectiveSkill,
    ZhengShiqiaoPerspectiveSkill,
)
from app.skills.gov_audit_special_skills import (
    BigDataAuditSkill,
    ComplianceAuditSkill,
    FinancialAuditSkill,
    InstitutionAuditSkill,
    InternalControlAuditSkill,
    PerformanceAuditSkill,
    PPPSpecialAuditSkill,
    RiskManagementAuditSkill,
    SpecialInvestigationSkill,
)
from app.skills.manager import SkillManager
from app.skills.orchestrator import SkillOrchestrator
from app.skills.result_merger import ResultMerger
from app.skills.router import SkillRouter
from app.skills.trigger_manager import TriggerEvent, TriggerManager

__all__ = [
    "BaseSkill",
    "SkillContext",
    "ExecutionContext",
    "ExecutionPlan",
    "ExecutionTraceEntry",
    "SkillResult",
    "SkillPriority",
    "SkillCategory",
    "SkillStatus",
    "ExecutionType",
    "SkillError",
    "SkillNotFoundError",
    "SkillExecutionError",
    "SkillValidationError",
    "SkillManager",
    "SkillOrchestrator",
    "AuditSkillAgent",
    "SkillRouter",
    "ResultMerger",
    "TriggerManager",
    "TriggerEvent",
    "DocumentAnalysisSkill",
    "RegulationQuerySkill",
    "RiskAssessmentSkill",
    "CrossValidationSkill",
    "ReportDraftSkill",
    "AuditChatSkill",
    "AuditDocumentStandardSkill",
    "GovernmentInvestmentReportSkill",
    "EconomyResponsibilityReportSkill",
    "AuditNoticeAndReferralSkill",
    "LawReferenceSkill",
    "AuditMethodologySkill",
    "ChenYiweiPerspectiveSkill",
    "GovAuditClassificationSkill",
    "GovernanceAuditSkill",
    "ConstructionAuditMethodSkill",
    "AuditMethodologyEnhancedSkill",
    "AuditReportWritingSkill",
    "AuditLawReferenceEnhancedSkill",
    "AuditDocumentFullSkill",
    "AuditNoticeReferralEnhancedSkill",
    "PPPSpecialAuditSkill",
    "BigDataAuditSkill",
    "PerformanceAuditSkill",
    "ComplianceAuditSkill",
    "FinancialAuditSkill",
    "InternalControlAuditSkill",
    "InstitutionAuditSkill",
    "RiskManagementAuditSkill",
    "SpecialInvestigationSkill",
    "ShiXianPerspectiveSkill",
    "YinPingPerspectiveSkill",
    "ZhengShiqiaoPerspectiveSkill",
    "AdvisoryBoardSkill",
]


def register_builtin_skills(manager: SkillManager) -> None:
    """注册所有内置审计技能到管理器（兼容接口，manager初始化时已自动注册）。"""
    existing = set(manager.skills.keys())
    skills = [
        GovAuditClassificationSkill(),
        GovernanceAuditSkill(),
        ConstructionAuditMethodSkill(),
        AuditMethodologyEnhancedSkill(),
        AuditReportWritingSkill(),
        AuditLawReferenceEnhancedSkill(),
        AuditDocumentFullSkill(),
        AuditNoticeReferralEnhancedSkill(),
        PPPSpecialAuditSkill(),
        BigDataAuditSkill(),
        PerformanceAuditSkill(),
        ComplianceAuditSkill(),
        FinancialAuditSkill(),
        InternalControlAuditSkill(),
        InstitutionAuditSkill(),
        RiskManagementAuditSkill(),
        SpecialInvestigationSkill(),
        ShiXianPerspectiveSkill(),
        YinPingPerspectiveSkill(),
        ZhengShiqiaoPerspectiveSkill(),
        AdvisoryBoardSkill(),
    ]
    for skill in skills:
        if skill.skill_id not in existing:
            manager.register_skill(skill)


def create_skill_system(container=None) -> tuple[SkillManager, SkillOrchestrator]:
    manager = SkillManager()
    orchestrator = SkillOrchestrator(manager)
    return manager, orchestrator
