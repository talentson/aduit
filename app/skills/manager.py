"""审计AI大模型Skills技能库 - 技能管理器

统一管理所有技能的注册、查询、匹配和执行。
支持自动技能匹配、批量执行、指标统计、文档生成自动触发辅助技能。
"""
from __future__ import annotations

import asyncio
import re
import time
from typing import Any

from app.core.logging import get_logger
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
    SkillContext,
    SkillNotFoundError,
    SkillResult,
)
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

logger = get_logger("audit.skills.manager")

AUTOTRIGGER_PATTERNS = {
    "document_generation": [
        (re.compile(r"报告|撰写|起草|生成|草拟|出具", re.I), [
            "audit_document_standard",
            "audit_law_reference",
        ]),
        (re.compile(r"政府投资|工程.*报告|项目.*审计", re.I), [
            "government_investment_report",
        ]),
        (re.compile(r"经济责任|离任|任期|责任认定", re.I), [
            "economy_responsibility_report",
        ]),
        (re.compile(r"通知书|决定书|移送", re.I), [
            "audit_notice_and_referral",
        ]),
    ],
    "issue_analysis": [
        (re.compile(r"怎么查|如何发现|方法|技巧|红旗", re.I), [
            "audit_methodology",
        ]),
        (re.compile(r"怎么定性|处罚|法规依据|违反.*条款", re.I), [
            "audit_law_reference",
        ]),
        (re.compile(r"会计|准则|合并|收入|陈版|陈奕蔚", re.I), [
            "chen_yiwei_perspective",
        ]),
    ],
}


class SkillManager:
    def __init__(self, max_concurrent: int = 5):
        self.skills: dict[str, BaseSkill] = {}
        self.max_concurrent = max_concurrent
        self.execution_history: list[dict[str, Any]] = []
        self._register_default_skills()
        logger.info(f"技能管理器初始化完成，已注册 {len(self.skills)} 个默认技能")

    def _register_default_skills(self) -> None:
        default_skills = [
            DocumentAnalysisSkill(),
            RegulationQuerySkill(),
            RiskAssessmentSkill(),
            CrossValidationSkill(),
            ReportDraftSkill(),
            AuditChatSkill(),
            AuditDocumentStandardSkill(),
            GovernmentInvestmentReportSkill(),
            EconomyResponsibilityReportSkill(),
            AuditNoticeAndReferralSkill(),
            LawReferenceSkill(),
            AuditMethodologySkill(),
            ChenYiweiPerspectiveSkill(),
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
        for skill in default_skills:
            self.register_skill(skill)
        from app.skills.skills_metadata import apply_metadata_enhancement
        apply_metadata_enhancement(self)
        logger.info("技能元数据增强完成")

    def register_skill(self, skill: BaseSkill) -> bool:
        try:
            if skill.skill_id in self.skills:
                logger.warning(f"技能 {skill.skill_id} 已存在，将覆盖")
            self.skills[skill.skill_id] = skill
            logger.info(f"成功注册技能: {skill.skill_id} - {skill.name}")
            return True
        except Exception as e:
            logger.error(f"注册技能失败: {e}", exc_info=True)
            return False

    def unregister_skill(self, skill_id: str) -> bool:
        if skill_id not in self.skills:
            logger.warning(f"技能 {skill_id} 不存在")
            return False
        del self.skills[skill_id]
        logger.info(f"成功注销技能: {skill_id}")
        return True

    def get_skill(self, skill_id: str) -> BaseSkill | None:
        return self.skills.get(skill_id)

    def list_skills(
        self,
        category: str | None = None,
        priority: str | None = None,
    ) -> list[dict[str, Any]]:
        result = []
        for _skill_id, skill in self.skills.items():
            meta = skill.metadata
            if category and meta.get("category") != category:
                continue
            if priority and meta.get("priority") != priority:
                continue
            result.append(meta)
        return result

    def find_best_skill(self, query: str, context: SkillContext | None = None) -> BaseSkill | None:
        if not query:
            return None
        best_skill = None
        best_score = 0.0
        for skill in self.skills.values():
            score = skill.match_score(query, context)
            if score > best_score:
                best_score = score
                best_skill = skill
        if best_score < 0.1:
            return self.skills.get("audit_chat")
        return best_skill

    def find_skills(
        self,
        query: str,
        context: SkillContext | None = None,
        threshold: float = 0.2,
        top_k: int = 3,
    ) -> list[tuple[BaseSkill, float]]:
        scored = []
        for skill in self.skills.values():
            score = skill.match_score(query, context)
            if score >= threshold:
                scored.append((skill, score))
        scored.sort(key=lambda x: -x[1])
        return scored[:top_k]

    async def execute_skill(
        self,
        skill_id: str,
        context: SkillContext,
        timeout: int | None = None,
    ) -> SkillResult:
        skill = self.get_skill(skill_id)
        if not skill:
            raise SkillNotFoundError(f"技能 {skill_id} 不存在")
        execution_id = f"{skill_id}_{int(time.time()*1000)}"
        time.time()
        try:
            if timeout:
                result = await asyncio.wait_for(skill.execute(context), timeout=timeout)
            else:
                result = await skill.execute(context)
            record = {
                "execution_id": execution_id,
                "skill_id": skill_id,
                "success": result.success,
                "duration_ms": result.duration_ms,
                "timestamp": result.timestamp,
                "error": result.error,
            }
            self.execution_history.append(record)
            if len(self.execution_history) > 1000:
                self.execution_history = self.execution_history[-500:]
            return result
        except TimeoutError:
            error_msg = f"技能 {skill_id} 执行超时({timeout}秒)"
            logger.error(error_msg)
            return SkillResult.fail(error_msg)
        except Exception as e:
            logger.error(f"技能 {skill_id} 执行异常: {e}", exc_info=True)
            return SkillResult.fail(str(e))

    def _get_auto_trigger_skills(self, query: str, primary_skill_id: str) -> list[str]:
        auto_skills = set()
        for _category, patterns in AUTOTRIGGER_PATTERNS.items():
            for pattern, skill_ids in patterns:
                if pattern.search(query):
                    for sid in skill_ids:
                        if sid != primary_skill_id and sid in self.skills:
                            auto_skills.add(sid)
        if primary_skill_id in [
            "government_investment_report",
            "economy_responsibility_report",
            "report_draft",
        ]:
            if "audit_document_standard" in self.skills:
                auto_skills.add("audit_document_standard")
            if "audit_law_reference" in self.skills:
                auto_skills.add("audit_law_reference")
        if primary_skill_id in ["document_analysis", "risk_assessment"]:
            if "audit_law_reference" in self.skills:
                auto_skills.add("audit_law_reference")
            if "audit_methodology" in self.skills and any(
                kw in query for kw in ["怎么", "如何", "方法", "红旗"]
            ):
                auto_skills.add("audit_methodology")
        if any(kw in query for kw in ["会计", "准则", "合并", "收入", "陈版"]) and "chen_yiwei_perspective" in self.skills:
            auto_skills.add("chen_yiwei_perspective")
        return list(auto_skills)

    async def execute_best_skill(
        self,
        query: str,
        context: SkillContext | None = None,
        auto_enhance: bool = True,
    ) -> SkillResult:
        if context is None:
            context = SkillContext(query=query)
        else:
            context.query = query
        skill = self.find_best_skill(query, context)
        if not skill:
            return SkillResult.fail("未找到合适的技能处理该请求")
        primary_score = skill.match_score(query, context)
        logger.info(f"自动选择主技能: {skill.skill_id} (匹配度: {primary_score:.2f})")
        primary_result = await self.execute_skill(skill.skill_id, context)

        if not auto_enhance or not primary_result.success:
            return primary_result

        auto_skill_ids = self._get_auto_trigger_skills(query, skill.skill_id)
        if not auto_skill_ids:
            return primary_result

        logger.info(f"自动触发辅助技能: {auto_skill_ids}")
        enhanced_data = dict(primary_result.data)
        enhanced_skills = list(primary_result.skills_used)
        enhancements = []

        for auto_sid in auto_skill_ids[:2]:
            auto_context = SkillContext(
                query=query,
                documents=list(context.documents),
                metadata={
                    **context.metadata,
                    "auto_triggered": True,
                    "primary_skill": skill.skill_id,
                    "primary_result": primary_result.data,
                    "issues": context.metadata.get("issues", primary_result.data.get("issues", [])),
                },
                user_id=context.user_id,
                project_id=context.project_id,
                container=context.container,
            )
            auto_result = await self.execute_skill(auto_sid, auto_context)
            if auto_result.success:
                enhanced_skills.extend(auto_result.skills_used)
                enhancements.append({
                    "skill_id": auto_sid,
                    "skill_name": self.skills[auto_sid].name if auto_sid in self.skills else auto_sid,
                    "summary": auto_result.response[:300] if auto_result.response else "执行成功",
                })
                for k, v in auto_result.data.items():
                    if k not in enhanced_data:
                        enhanced_data[f"_enhance_{auto_sid}_{k}"] = v

        enhanced_result = SkillResult(
            success=primary_result.success,
            data={
                **enhanced_data,
                "auto_enhancements": enhancements,
                "primary_skill": skill.skill_id,
            },
            response=primary_result.response,
            error=primary_result.error,
            duration_ms=primary_result.duration_ms,
            skills_used=list(set(enhanced_skills)),
            confidence=primary_result.confidence,
            actions=primary_result.actions,
            suggestions=primary_result.suggestions,
            timestamp=primary_result.timestamp,
        )

        if enhancements:
            enhance_names = ", ".join(e["skill_name"] for e in enhancements)
            enhanced_result.response = primary_result.response + f"\n\n🔧 已自动触发增强技能: {enhance_names}（查看data.auto_enhancements获取详情）"
            if "audit_law_reference" in [e["skill_id"] for e in enhancements]:
                enhanced_result.suggestions = list(enhanced_result.suggestions) + ["已自动提供法规引用参考"]
            if "audit_document_standard" in [e["skill_id"] for e in enhancements]:
                enhanced_result.suggestions = list(enhanced_result.suggestions) + ["已自动套用文书格式规范"]

        return enhanced_result

    async def execute_chain(
        self,
        skill_chain: list[str],
        context: SkillContext,
        stop_on_error: bool = True,
    ) -> SkillResult:
        if not skill_chain:
            return SkillResult.fail("技能链为空")
        all_results = []
        final_result = None
        all_skills_used = []
        for skill_id in skill_chain:
            result = await self.execute_skill(skill_id, context)
            all_results.append({
                "skill_id": skill_id,
                "success": result.success,
                "duration_ms": result.duration_ms,
            })
            all_skills_used.extend(result.skills_used)
            if result.success:
                for key, value in result.data.items():
                    context.set(key, value)
                    if key == "issues":
                        context.metadata["issues"] = value
                final_result = result
            elif stop_on_error:
                err_result = SkillResult.fail(
                    f"技能链在 {skill_id} 处中断",
                    data={"chain_results": all_results, "last_result": result.to_dict()},
                )
                err_result.skills_used = list(set(all_skills_used))
                return err_result
            final_result = result
        if final_result:
            final_result.data["chain_results"] = all_results
            final_result.skills_used = list(set(all_skills_used))
        return final_result or SkillResult.fail("技能链执行失败")

    async def execute_parallel(
        self,
        skill_ids: list[str],
        context: SkillContext,
        timeout: int | None = None,
    ) -> SkillResult:
        if not skill_ids:
            return SkillResult.fail("技能列表为空")
        tasks = []
        for skill_id in skill_ids:
            task_context = SkillContext(
                query=context.query,
                documents=list(context.documents),
                metadata=dict(context.metadata),
                user_id=context.user_id,
                project_id=context.project_id,
                container=context.container,
            )
            tasks.append(self.execute_skill(skill_id, task_context, timeout=timeout))
        results = await asyncio.gather(*tasks, return_exceptions=True)
        combined_data = {}
        all_skills_used = []
        success_count = 0
        errors = []
        for skill_id, result in zip(skill_ids, results, strict=False):
            if isinstance(result, Exception):
                errors.append({"skill_id": skill_id, "error": str(result)})
                combined_data[skill_id] = {"success": False, "error": str(result)}
            elif isinstance(result, SkillResult):
                combined_data[skill_id] = result.to_dict()
                all_skills_used.extend(result.skills_used)
                if result.success:
                    success_count += 1
                if result.error:
                    errors.append({"skill_id": skill_id, "error": result.error})
        response = f"并行执行完成: 成功 {success_count}/{len(skill_ids)} 个技能"
        if errors:
            response += f"，{len(errors)} 个失败"
        return SkillResult(
            success=success_count > 0,
            data=combined_data,
            response=response,
            skills_used=list(set(all_skills_used)),
            confidence=success_count / len(skill_ids) if skill_ids else 0,
        )

    def get_global_metrics(self) -> dict[str, Any]:
        total_exec = sum(s.execution_count for s in self.skills.values())
        total_success = sum(s.success_count for s in self.skills.values())
        total_fail = sum(s.failure_count for s in self.skills.values())
        categories: dict[str, int] = {}
        for s in self.skills.values():
            cat = s.category.value if hasattr(s.category, 'value') else str(s.category)
            categories[cat] = categories.get(cat, 0) + 1
        return {
            "total_skills": len(self.skills),
            "total_executions": total_exec,
            "total_successes": total_success,
            "total_failures": total_fail,
            "success_rate": round(total_success / max(total_exec, 1), 4),
            "categories": categories,
            "registered_skills": list(self.skills.keys()),
            "history_count": len(self.execution_history),
        }

    def get_execution_history(self, limit: int = 50) -> list[dict[str, Any]]:
        return sorted(self.execution_history, key=lambda x: x.get("timestamp", ""), reverse=True)[:limit]

    def reset_all_metrics(self) -> None:
        for skill in self.skills.values():
            skill.reset_metrics()
        self.execution_history.clear()
        logger.info("已重置所有技能指标")
