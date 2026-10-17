"""审计技能元数据增强配置

为现有34个技能补充Agent所需的能力标签、场景、专家视角等元数据。
"""
from __future__ import annotations

from typing import Any

SKILLS_METADATA: dict[str, dict[str, Any]] = {
    "audit_chat": {
        "capabilities": ["chat", "qa", "general_audit"],
        "applicable_scenes": ["chat", "project_created"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "document_analysis": {
        "capabilities": ["document_analysis", "ocr", "content_extraction", "anomaly_detection"],
        "applicable_scenes": ["document_upload", "workflow"],
        "expert_perspective": None,
        "prefers_documents": True,
    },
    "regulation_query": {
        "capabilities": ["regulation", "law_query", "legal_basis"],
        "applicable_scenes": ["chat", "document_upload", "issue_identified"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "risk_assessment": {
        "capabilities": ["risk", "risk_assessment", "severity"],
        "applicable_scenes": ["chat", "document_upload", "issue_identified"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "cross_validation": {
        "capabilities": ["cross_validation", "data_validation", "consistency_check"],
        "applicable_scenes": ["chat", "document_upload", "big_data"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "report_draft": {
        "capabilities": ["report", "drafting", "writing"],
        "applicable_scenes": ["report_generation", "chat"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "gov_audit_classification": {
        "capabilities": ["classification", "business_type", "audit_type"],
        "applicable_scenes": ["project_created", "chat"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "governance_audit": {
        "capabilities": ["governance", "risk_based", "discretion", "three_distinctions"],
        "applicable_scenes": ["chat", "issue_identified", "report_generation"],
        "expert_perspective": "zhengshiqiao",
        "prefers_documents": False,
    },
    "construction_audit_method": {
        "capabilities": ["construction", "engineering", "bidding", "settlement"],
        "applicable_scenes": ["chat", "document_upload", "project_created"],
        "expert_perspective": "shixian",
        "prefers_documents": False,
    },
    "audit_methodology_enhanced": {
        "capabilities": ["methodology", "patterns", "red_flags", "investigation"],
        "applicable_scenes": ["chat", "project_created", "issue_identified"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "audit_report_writing": {
        "capabilities": ["report_writing", "six_standards", "quality"],
        "applicable_scenes": ["report_generation", "chat"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "audit_law_reference_enhanced": {
        "capabilities": ["law_reference", "characterization", "enforcement", "nine_categories"],
        "applicable_scenes": ["chat", "issue_identified", "report_generation", "document_upload"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "audit_document_full": {
        "capabilities": ["document_generation", "notice", "decision", "referral"],
        "applicable_scenes": ["workflow", "report_generation", "chat"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "audit_notice_referral_enhanced": {
        "capabilities": ["notice", "referral", "four_elements", "evidence_chain"],
        "applicable_scenes": ["workflow", "chat"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "audit_document_standard": {
        "capabilities": ["format", "standardization", "writing_norms"],
        "applicable_scenes": ["report_generation", "document_upload"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "government_investment_report": {
        "capabilities": ["government_investment", "report", "fixed_asset"],
        "applicable_scenes": ["report_generation"],
        "expert_perspective": "shixian",
        "prefers_documents": False,
    },
    "economy_responsibility_report": {
        "capabilities": ["economy_responsibility", "cadre", "three_tier_responsibility", "dual_signature"],
        "applicable_scenes": ["chat", "report_generation"],
        "expert_perspective": "zhengshiqiao",
        "prefers_documents": False,
    },
    "audit_notice_and_referral": {
        "capabilities": ["notice", "referral", "collaboration"],
        "applicable_scenes": ["workflow"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "audit_law_reference": {
        "capabilities": ["law", "regulation", "basis"],
        "applicable_scenes": ["chat", "issue_identified"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "audit_methodology": {
        "capabilities": ["methodology", "approach"],
        "applicable_scenes": ["chat", "project_created"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "chen_yiwei_perspective": {
        "capabilities": ["accounting", "cpa", "chen_yiwei", "standards"],
        "applicable_scenes": ["chat", "document_upload"],
        "expert_perspective": "chen_yiwei",
        "prefers_documents": False,
    },
    "ppp_special_audit": {
        "capabilities": ["ppp", "spv", "five_phases", "twenty_seven_dimensions", "hidden_debt"],
        "applicable_scenes": ["chat", "document_upload", "project_created"],
        "expert_perspective": "shixian",
        "prefers_documents": False,
    },
    "big_data_audit": {
        "capabilities": ["big_data", "python", "ocr", "anomaly_detection", "automation"],
        "applicable_scenes": ["chat", "document_upload"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "performance_audit": {
        "capabilities": ["performance", "5e", "vfm", "economy", "efficiency"],
        "applicable_scenes": ["chat", "document_upload", "report_generation"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "compliance_audit": {
        "capabilities": ["compliance", "decision", "procedure", "behavior"],
        "applicable_scenes": ["chat", "document_upload", "issue_identified"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "financial_audit": {
        "capabilities": ["financial", "accounting", "fraud", "spv"],
        "applicable_scenes": ["chat", "document_upload", "issue_identified"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "internal_control_audit": {
        "capabilities": ["internal_control", "coso", "five_elements"],
        "applicable_scenes": ["chat", "issue_identified"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "institution_audit": {
        "capabilities": ["institution", "system", "gap", "prevention", "systemic_improvement"],
        "applicable_scenes": ["chat", "rectification", "issue_identified"],
        "expert_perspective": "yinping",
        "prefers_documents": False,
    },
    "risk_management_audit": {
        "capabilities": ["risk_management", "debt_risk", "warning", "four_dimensional"],
        "applicable_scenes": ["chat", "issue_identified", "rectification"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "special_investigation": {
        "capabilities": ["special_investigation", "policy", "macro", "special_report"],
        "applicable_scenes": ["chat", "document_upload"],
        "expert_perspective": None,
        "prefers_documents": False,
    },
    "shixian_perspective": {
        "capabilities": ["shixian", "construction", "ppp", "lifecycle", "prevention_first"],
        "applicable_scenes": ["chat", "document_upload", "project_created", "report_generation"],
        "expert_perspective": "shixian",
        "prefers_documents": False,
    },
    "yinping_perspective": {
        "capabilities": ["yinping", "immune_system", "national_governance", "reform", "ten_dimensions"],
        "applicable_scenes": ["chat", "institution_audit"],
        "expert_perspective": "yinping",
        "prefers_documents": False,
    },
    "zhengshiqiao_perspective": {
        "capabilities": ["zhengshiqiao", "rectification", "accountability", "closed_loop", "responsibility"],
        "applicable_scenes": ["chat", "issue_identified", "rectification", "report_generation"],
        "expert_perspective": "zhengshiqiao",
        "prefers_documents": False,
    },
    "advisory_board": {
        "capabilities": ["advisory_board", "expert_review", "multi_perspective", "comprehensive"],
        "applicable_scenes": ["chat", "issue_identified"],
        "expert_perspective": "advisory_board",
        "prefers_documents": False,
    },
}


def apply_metadata_enhancement(skill_manager: Any) -> None:
    for skill_id, meta in SKILLS_METADATA.items():
        skill = skill_manager.get_skill(skill_id)
        if skill:
            if "capabilities" in meta and not skill.capabilities:
                skill.capabilities = meta["capabilities"]
            if "applicable_scenes" in meta and not skill.applicable_scenes:
                skill.applicable_scenes = meta["applicable_scenes"]
            if "expert_perspective" in meta and not skill.expert_perspective:
                skill.expert_perspective = meta["expert_perspective"]
            if "prefers_documents" in meta:
                skill.prefers_documents = meta["prefers_documents"]
