"""审计AI大模型Skills技能库 - 技能编排器

支持技能流水线、条件执行、动态工作流编排。
内置常用审计工作流模板：
- 完整审计分析流程（文档分析→风险评估→报告草拟）
- 问题核验流程（问题识别→法规查询→交叉验证）
- 数据导入分析流程（OCR→数据解析→问题识别）
"""
from __future__ import annotations

from typing import Any

from app.core.logging import get_logger
from app.skills.base import ExecutionType, SkillContext, SkillResult
from app.skills.manager import SkillManager

logger = get_logger("audit.skills.orchestrator")


class SkillOrchestrator:
    def __init__(self, skill_manager: SkillManager):
        self.skill_manager = skill_manager
        self.pipelines: dict[str, dict[str, Any]] = {}
        self.execution_history: list[dict[str, Any]] = []
        self._register_default_pipelines()
        logger.info("技能编排器初始化完成")

    def _register_default_pipelines(self) -> None:
        self.pipelines["full_audit_analysis"] = {
            "name": "完整审计分析流程",
            "description": "文档分析 → 风险评估 → 报告草拟，一站式完成文档审计分析",
            "steps": [
                {"skill_id": "document_analysis", "input_mapping": {}},
                {"skill_id": "risk_assessment", "input_mapping": {}},
                {"skill_id": "report_draft", "input_mapping": {}},
            ],
            "execution_type": ExecutionType.PIPELINE,
        }
        self.pipelines["issue_verification"] = {
            "name": "审计问题核验流程",
            "description": "问题识别 → 法规查询 → 交叉验证，对审计问题进行完整核验",
            "steps": [
                {"skill_id": "document_analysis", "input_mapping": {}},
                {"skill_id": "regulation_query", "input_mapping": {}},
                {"skill_id": "cross_validation", "input_mapping": {}},
            ],
            "execution_type": ExecutionType.SEQUENTIAL,
        }
        self.pipelines["quick_analysis"] = {
            "name": "快速审计分析",
            "description": "并行执行文档分析和法规查询，快速获得初步审计结果",
            "steps": [
                {"skill_id": "document_analysis"},
                {"skill_id": "regulation_query"},
            ],
            "execution_type": ExecutionType.PARALLEL,
        }
        self.pipelines["gov_investment_report"] = {
            "name": "政府投资项目审计报告全流程",
            "description": "方法论指导 → 文档分析 → 法规配对 → 报告生成，专业政府投资审计报告",
            "steps": [
                {"skill_id": "audit_methodology", "input_mapping": {}},
                {"skill_id": "document_analysis", "input_mapping": {}},
                {"skill_id": "audit_law_reference", "input_mapping": {}},
                {"skill_id": "government_investment_report", "input_mapping": {}},
            ],
            "execution_type": ExecutionType.PIPELINE,
        }
        self.pipelines["econ_responsibility_report"] = {
            "name": "经济责任审计报告全流程",
            "description": "文书规范 → 问题分析 → 法规配对 → 责任认定 → 经济责任报告生成",
            "steps": [
                {"skill_id": "audit_document_standard", "input_mapping": {}},
                {"skill_id": "document_analysis", "input_mapping": {}},
                {"skill_id": "audit_law_reference", "input_mapping": {}},
                {"skill_id": "risk_assessment", "input_mapping": {}},
                {"skill_id": "economy_responsibility_report", "input_mapping": {}},
            ],
            "execution_type": ExecutionType.PIPELINE,
        }
        self.pipelines["audit_document_suite"] = {
            "name": "审计文书生成套装",
            "description": "通知书 → 分析 → 决定书/移送书，一站式生成项目全套法定文书",
            "steps": [
                {"skill_id": "audit_document_standard"},
                {"skill_id": "audit_notice_and_referral"},
            ],
            "execution_type": ExecutionType.SEQUENTIAL,
        }
        self.pipelines["issue_qualification"] = {
            "name": "审计问题定性与法规配对",
            "description": "方法论红旗指引 → 法规精准配对，为问题提供定性+处罚条款",
            "steps": [
                {"skill_id": "audit_methodology"},
                {"skill_id": "audit_law_reference"},
            ],
            "execution_type": ExecutionType.PARALLEL,
        }
        self.pipelines["accounting_consultation"] = {
            "name": "会计审计专业咨询",
            "description": "陈奕蔚视角会计准则咨询，提供会计处理+审计判断专业建议",
            "steps": [
                {"skill_id": "chen_yiwei_perspective"},
            ],
            "execution_type": ExecutionType.SEQUENTIAL,
        }

    def create_pipeline(
        self,
        pipeline_id: str,
        steps: list[dict[str, Any]],
        execution_type: ExecutionType = ExecutionType.SEQUENTIAL,
        name: str = "",
        description: str = "",
    ) -> bool:
        try:
            for step in steps:
                skill_id = step.get("skill_id")
                if not self.skill_manager.get_skill(skill_id):
                    logger.error(f"流水线 {pipeline_id} 引用不存在的技能: {skill_id}")
                    return False
            self.pipelines[pipeline_id] = {
                "name": name or pipeline_id,
                "description": description,
                "steps": steps,
                "execution_type": execution_type,
            }
            logger.info(f"成功创建流水线: {pipeline_id}")
            return True
        except Exception as e:
            logger.error(f"创建流水线失败: {pipeline_id}, 错误: {e}", exc_info=True)
            return False

    def list_pipelines(self) -> list[dict[str, Any]]:
        result = []
        for pid, pipeline in self.pipelines.items():
            result.append({
                "pipeline_id": pid,
                "name": pipeline.get("name", pid),
                "description": pipeline.get("description", ""),
                "steps_count": len(pipeline.get("steps", [])),
                "execution_type": pipeline.get("execution_type", ExecutionType.SEQUENTIAL).value
                    if hasattr(pipeline.get("execution_type"), 'value') else str(pipeline.get("execution_type", "")),
            })
        return result

    def get_pipeline(self, pipeline_id: str) -> dict[str, Any] | None:
        return self.pipelines.get(pipeline_id)

    async def execute_pipeline(
        self,
        pipeline_id: str,
        context: SkillContext,
        stop_on_error: bool = True,
    ) -> SkillResult:
        if pipeline_id not in self.pipelines:
            return SkillResult.fail(f"流水线 {pipeline_id} 不存在")
        pipeline = self.pipelines[pipeline_id]
        steps = pipeline["steps"]
        execution_type = pipeline.get("execution_type", ExecutionType.SEQUENTIAL)
        logger.info(f"开始执行流水线: {pipeline_id} ({execution_type.value if hasattr(execution_type, 'value') else execution_type})")
        if execution_type == ExecutionType.PARALLEL:
            result = await self._execute_parallel(steps, context, stop_on_error)
        elif execution_type == ExecutionType.PIPELINE:
            result = await self._execute_pipeline(steps, context, stop_on_error)
        else:
            result = await self._execute_sequential(steps, context, stop_on_error)
        record = {
            "pipeline_id": pipeline_id,
            "execution_type": execution_type.value if hasattr(execution_type, 'value') else str(execution_type),
            "success": result.success,
            "skills_used": result.skills_used,
            "timestamp": result.timestamp,
        }
        self.execution_history.append(record)
        return result

    async def _execute_sequential(
        self,
        steps: list[dict[str, Any]],
        context: SkillContext,
        stop_on_error: bool,
    ) -> SkillResult:
        step_results = []
        final_result = None
        all_skills_used = []
        for idx, step in enumerate(steps):
            skill_id = step.get("skill_id")
            logger.info(f"执行步骤 {idx+1}/{len(steps)}: {skill_id}")
            result = await self.skill_manager.execute_skill(skill_id, context)
            step_results.append({
                "step": idx + 1,
                "skill_id": skill_id,
                "success": result.success,
                "duration_ms": result.duration_ms,
            })
            all_skills_used.extend(result.skills_used)
            if result.success:
                for key, value in result.data.items():
                    context.set(key, value)
                final_result = result
            elif stop_on_error:
                result.data["step_results"] = step_results
                result.skills_used = list(set(all_skills_used))
                return result
            final_result = result
        if final_result:
            final_result.data["step_results"] = step_results
            final_result.skills_used = list(set(all_skills_used))
        return final_result or SkillResult.fail("流水线执行无结果")

    async def _execute_parallel(
        self,
        steps: list[dict[str, Any]],
        context: SkillContext,
        stop_on_error: bool,
    ) -> SkillResult:
        skill_ids = [step.get("skill_id") for step in steps if step.get("skill_id")]
        logger.info(f"并行执行 {len(skill_ids)} 个技能")
        results = await self.skill_manager.execute_parallel(skill_ids, context)
        return results

    async def _execute_pipeline(
        self,
        steps: list[dict[str, Any]],
        context: SkillContext,
        stop_on_error: bool,
    ) -> SkillResult:
        step_results = []
        final_result = None
        all_issues = []
        all_response_parts = []
        all_skills_used = []
        for idx, step in enumerate(steps):
            skill_id = step.get("skill_id")
            input_mapping = step.get("input_mapping", {})
            logger.info(f"流水线步骤 {idx+1}/{len(steps)}: {skill_id}")
            if input_mapping and all_issues:
                context.metadata["issues"] = all_issues
            result = await self.skill_manager.execute_skill(skill_id, context)
            step_results.append({
                "step": idx + 1,
                "skill_id": skill_id,
                "success": result.success,
                "duration_ms": result.duration_ms,
            })
            all_skills_used.extend(result.skills_used)
            if result.success:
                if "issues" in result.data:
                    all_issues = result.data["issues"]
                    context.set("issues", all_issues)
                    context.metadata["issues"] = all_issues
                for key, value in result.data.items():
                    context.set(key, value)
                all_response_parts.append(result.response)
                final_result = result
            elif stop_on_error:
                result.data["step_results"] = step_results
                result.skills_used = list(set(all_skills_used))
                return result
            final_result = result
        if final_result:
            final_result.data["step_results"] = step_results
            final_result.data["pipeline_complete"] = True
            if len(all_response_parts) > 1:
                final_result.response = "\n\n---\n\n".join(all_response_parts)
            final_result.skills_used = list(set(all_skills_used))
        return final_result or SkillResult.fail("流水线执行无结果")

    def get_recommended_pipeline(self, query: str, context: SkillContext | None = None) -> str:
        import re
        if re.search(r"政府投资|工程.*报告|项目.*审计报告", query, re.I):
            return "gov_investment_report"
        if re.search(r"经济责任|离任|任期|责任认定", query, re.I):
            return "econ_responsibility_report"
        if re.search(r"通知书|决定书|移送|全套文书", query, re.I):
            return "audit_document_suite"
        if re.search(r"怎么定性|处罚条款|法规配对|定性.*处罚", query, re.I):
            return "issue_qualification"
        if re.search(r"会计|准则|合并报表|收入确认|陈版|陈奕蔚", query, re.I):
            return "accounting_consultation"
        if context and context.documents and len(context.documents) > 0:
            if any(kw in query for kw in ["报告", "底稿", "取证", "完整"]):
                return "full_audit_analysis"
            if any(kw in query for kw in ["核验", "验证", "法规"]):
                return "issue_verification"
            return "quick_analysis"
        return "audit_chat"
