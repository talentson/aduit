"""审计技能智能融合Agent - 混合路由器

规则快速路径（关键词/正则）处理80%常见场景，LLM规划路径处理复杂场景，自动降级。
"""
from __future__ import annotations

import re
import time
from typing import Any

from app.core.logging import get_logger
from app.skills.execution_context import ExecutionContext

logger = get_logger("audit.skills.router")

RULE_CONFIDENCE_THRESHOLD = 0.7

SCENE_SKILL_MAP: dict[str, list[dict[str, Any]]] = {
    "chat": [
        {
            "patterns": [r"报告|撰写|起草|生成|草拟|出具"],
            "skills": ["audit_chat", "audit_document_standard"],
            "expert": None,
        },
        {
            "patterns": [r"怎么查|如何发现|方法|技巧|红旗|怎么审"],
            "skills": ["audit_chat", "audit_methodology_enhanced"],
            "expert": None,
        },
        {
            "patterns": [r"怎么定性|处罚|法规依据|违反.*条款|定性"],
            "skills": ["audit_chat", "audit_law_reference_enhanced", "governance_audit"],
            "expert": "zhengshiqiao",
        },
        {
            "patterns": [r"会计|准则|合并|收入|陈版|陈奕蔚|账务处理"],
            "skills": ["audit_chat"],
            "expert": "chen_yiwei",
        },
        {
            "patterns": [r"PPP|ppp|政府和社会资本|spv|SPV"],
            "skills": ["audit_chat", "ppp_special_audit", "performance_audit"],
            "expert": "shixian",
        },
        {
            "patterns": [r"经济责任|离任|任期|责任认定|双署名"],
            "skills": ["audit_chat", "economy_responsibility_report", "governance_audit"],
            "expert": "zhengshiqiao",
        },
        {
            "patterns": [r"工程|建设项目|招投标|造价|结算|概算"],
            "skills": ["audit_chat", "construction_audit_method", "audit_law_reference_enhanced"],
            "expert": "shixian",
        },
        {
            "patterns": [r"大数据|python|OCR|异常|批量|数据分析"],
            "skills": ["audit_chat", "big_data_audit", "financial_audit"],
            "expert": None,
        },
        {
            "patterns": [r"绩效|5E|VFM|物有所值|效益"],
            "skills": ["audit_chat", "performance_audit"],
            "expert": None,
        },
        {
            "patterns": [r"内控|内部控制|COSO|控制环境"],
            "skills": ["audit_chat", "internal_control_audit"],
            "expert": None,
        },
        {
            "patterns": [r"制度|体制|机制|防未病|空白|漏洞"],
            "skills": ["audit_chat", "institution_audit"],
            "expert": "yinping",
        },
        {
            "patterns": [r"整改|问责|闭环|责任追究"],
            "skills": ["audit_chat", "risk_management_audit", "institution_audit"],
            "expert": "zhengshiqiao",
        },
        {
            "patterns": [r"小金库|舞弊|财务造假|账外账"],
            "skills": ["audit_chat", "financial_audit", "audit_law_reference_enhanced"],
            "expert": None,
        },
        {
            "patterns": [r"通知书|决定书|移送|取证单|底稿"],
            "skills": ["audit_chat", "audit_notice_referral_enhanced", "audit_document_full"],
            "expert": None,
        },
        {
            "patterns": [r"交叉验证|核对|勾稽|一致性|凭证|余额表"],
            "skills": ["audit_chat", "cross_validation", "financial_audit"],
            "expert": None,
        },
        {
            "patterns": [r"合规|程序|决策|管理.*合规|违规"],
            "skills": ["audit_chat", "compliance_audit", "audit_law_reference_enhanced"],
            "expert": None,
        },
        {
            "patterns": [r"风险|预警|债务|隐性债务|隐债"],
            "skills": ["audit_chat", "risk_management_audit", "risk_assessment"],
            "expert": None,
        },
        {
            "patterns": [r"专项调查|政策.*跟踪|宏观|问卷"],
            "skills": ["audit_chat", "special_investigation"],
            "expert": "yinping",
        },
        {
            "patterns": [r"审计.*分类|业务类型|八大|审计类型"],
            "skills": ["audit_chat", "gov_audit_classification"],
            "expert": None,
        },
    ],
    "document_upload": [
        {
            "patterns": [r".*"],
            "skills": [
                "document_analysis",
                "regulation_query",
                "risk_assessment",
                "audit_law_reference_enhanced",
            ],
            "expert": None,
        },
        {
            "patterns": [r"PPP|ppp|政府和社会资本|spv|SPV"],
            "skills": ["ppp_special_audit", "financial_audit", "performance_audit"],
            "expert": "shixian",
        },
        {
            "patterns": [r"经济责任|离任|任期"],
            "skills": ["economy_responsibility_report", "governance_audit"],
            "expert": "zhengshiqiao",
        },
        {
            "patterns": [r"工程|建设|施工|招投标|结算"],
            "skills": ["construction_audit_method"],
            "expert": "shixian",
        },
    ],
    "project_created": [
        {
            "patterns": [r".*"],
            "skills": ["audit_methodology_enhanced", "gov_audit_classification"],
            "expert": "shixian",
        },
    ],
    "issue_identified": [
        {
            "patterns": [r".*"],
            "skills": ["audit_law_reference_enhanced", "governance_audit", "risk_assessment"],
            "expert": "zhengshiqiao",
        },
    ],
    "report_generation": [
        {
            "patterns": [r".*"],
            "skills": [
                "audit_report_writing",
                "audit_document_standard",
                "audit_law_reference_enhanced",
            ],
            "expert": None,
        },
    ],
}

EXPERT_PERSPECTIVE_KEYWORDS: dict[str, list[str]] = {
    "shixian": ["工程", "建设项目", "PPP", "ppp", "全流程", "防未病", "五阶段", "spv", "SPV", "招投标", "结算", "概算"],
    "yinping": ["体制", "机制", "制度", "免疫系统", "国家治理", "十维度", "改革", "宏观", "政策"],
    "zhengshiqiao": ["整改", "责任认定", "问责", "闭环", "代理问题", "次优问题", "责任追究", "移送"],
    "chen_yiwei": ["会计", "准则", "合并", "收入", "陈版", "陈奕蔚", "账务", "权益性交易", "金融工具"],
    "advisory_board": ["重大", "复杂", "疑难", "专家评审", "会诊", "综合"],
}


class SkillRouter:
    def __init__(self, skill_manager: Any):
        self.skill_manager = skill_manager
        self.rule_confidence_threshold = RULE_CONFIDENCE_THRESHOLD

    async def route(
        self,
        query: str,
        context: ExecutionContext,
    ) -> tuple[list[str], str | None, float]:
        time.time()

        rule_skills, rule_expert, rule_conf = self._rule_route(query, context)

        if rule_conf >= self.rule_confidence_threshold:
            logger.info(f"规则路由匹配成功，置信度{rule_conf:.2f}，技能: {rule_skills}")
            return self._filter_existing_skills(rule_skills), rule_expert, rule_conf

        llm_skills, llm_expert, llm_conf = await self._llm_route(query, context, rule_skills)
        if llm_skills:
            logger.info(f"LLM路由成功，置信度{llm_conf:.2f}，技能: {llm_skills}")
            return self._filter_existing_skills(llm_skills), llm_expert, llm_conf

        logger.info(f"规则路由置信度{rule_conf:.2f}，LLM不可用，使用规则结果")
        fallback_skills = rule_skills if rule_skills else ["audit_chat"]
        return self._filter_existing_skills(fallback_skills), rule_expert, rule_conf

    def _rule_route(
        self,
        query: str,
        context: ExecutionContext,
    ) -> tuple[list[str], str | None, float]:
        scene = context.scene
        skills: list[str] = []
        expert: str | None = None
        total_conf = 0.0
        match_count = 0

        scene_rules = SCENE_SKILL_MAP.get(scene, SCENE_SKILL_MAP["chat"])
        documents_present = bool(context.documents)

        for rule in scene_rules:
            for pattern in rule["patterns"]:
                try:
                    if re.search(pattern, query, re.IGNORECASE):
                        for s in rule["skills"]:
                            if s not in skills:
                                skills.append(s)
                        if rule.get("expert") and not expert:
                            expert = rule["expert"]
                        match_count += 1
                        total_conf += 0.3
                        break
                except re.error:
                    continue

        if documents_present:
            for s in ["document_analysis", "regulation_query"]:
                if s not in skills:
                    skills.insert(0, s)
            total_conf += 0.2

        capability_scores: dict[str, float] = {}
        for skill in self.skill_manager.skills.values():
            score = skill.match_score(query, context)
            if score > 0.1:
                capability_scores[skill.skill_id] = score

        if capability_scores:
            sorted_skills = sorted(capability_scores.items(), key=lambda x: -x[1])
            top_skill_id, top_score = sorted_skills[0]
            if top_skill_id not in skills:
                skills.insert(0, top_skill_id)
            total_conf = max(total_conf, top_score)

        detected_expert = self._detect_expert(query)
        if detected_expert:
            expert = detected_expert

        if not skills:
            skills = ["audit_chat"]
            total_conf = 0.5

        final_conf = min(total_conf, 1.0)
        return skills, expert, final_conf

    def _detect_expert(self, query: str) -> str | None:
        query_lower = query.lower()
        best_expert = None
        best_matches = 0
        for expert, keywords in EXPERT_PERSPECTIVE_KEYWORDS.items():
            matches = sum(1 for kw in keywords if kw.lower() in query_lower)
            if matches > best_matches:
                best_matches = matches
                best_expert = expert
        return best_expert if best_matches >= 1 else None

    async def _llm_route(
        self,
        query: str,
        context: ExecutionContext,
        rule_suggested: list[str],
    ) -> tuple[list[str], str | None, float]:
        ai_svc = None
        if context.container:
            try:
                ai_svc = context.container.ai_service()
            except Exception:
                pass
        if not (ai_svc and hasattr(ai_svc, 'llm') and ai_svc.llm):
            return [], None, 0.0

        available_skills = []
        for skill_id, skill in self.skill_manager.skills.items():
            available_skills.append({
                "id": skill_id,
                "name": skill.name,
                "description": skill.description,
                "keywords": skill.keywords[:10],
            })

        try:
            import json
            system_prompt = f"""你是审计技能路由专家。根据用户问题，选择最合适的技能组合和专家视角。

可用技能列表:
{json.dumps(available_skills, ensure_ascii=False, indent=2)}

专家视角:
- shixian: 时现，建设项目/PPP/全流程审计
- yinping: 尹平，体制改革/免疫系统/国家治理
- zhengshiqiao: 郑石桥，整改/责任认定/问责
- chen_yiwei: 陈奕蔚，会计准则/会计处理
- advisory_board: 专家顾问团，复杂问题综合评审
- null: 不需要特定专家视角

场景: {context.scene}
是否有上传文档: {"是" if context.documents else "否"}

规则引擎建议技能: {rule_suggested}

请以严格JSON格式返回:
{{
  "skills": ["skill_id1", "skill_id2"],
  "expert_perspective": "shixian/yinping/zhengshiqiao/chen_yiwei/advisory_board/null",
  "confidence": 0.0-1.0,
  "reason": "选择理由"
}}

只返回JSON，不要其他内容。"""

            response = await ai_svc.llm.chat([
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": query[:500]},
            ], temperature=0.1)

            response = response.strip()
            if response.startswith("```json"):
                response = response[7:]
            if response.startswith("```"):
                response = response[3:]
            if response.endswith("```"):
                response = response[:-3]
            response = response.strip()

            parsed = json.loads(response)
            skills = parsed.get("skills", [])
            expert = parsed.get("expert_perspective")
            confidence = float(parsed.get("confidence", 0.5))
            if expert == "null":
                expert = None

            return skills, expert, confidence
        except Exception as e:
            logger.warning(f"LLM路由失败，降级到规则引擎: {e}")
            return [], None, 0.0

    def _filter_existing_skills(self, skill_ids: list[str]) -> list[str]:
        existing = []
        for sid in skill_ids:
            if sid in self.skill_manager.skills and sid not in existing:
                existing.append(sid)
        if not existing:
            existing = ["audit_chat"]
        return existing[:6]

    async def reflect_and_suggest(
        self,
        executed_results: list[Any],
        context: ExecutionContext,
    ) -> list[str]:
        if not executed_results:
            return []
        suggested = []
        issues = context.get_issues()
        skills_used = set(context.call_stack)
        query = context.query or ""

        has_results = any(getattr(r, 'success', True) for r in executed_results)
        is_empty = has_results and not issues and not any(
            len(getattr(r, 'data', {}) or {}) > 3 for r in executed_results if hasattr(r, 'data')
        )

        if issues:
            severity_set = {(i.get("severity") or "").lower() for i in issues}
            {i.get("category") or "" for i in issues}

            if issues and "audit_law_reference_enhanced" not in skills_used:
                if any(s in ("high", "critical", "严重") for s in severity_set):
                    suggested.append("audit_law_reference_enhanced")

            if "risk_management_audit" not in skills_used and len(issues) >= 3:
                suggested.append("risk_management_audit")

            if "institution_audit" not in skills_used and len(issues) >= 5:
                suggested.append("institution_audit")

            if "compliance_audit" not in skills_used:
                compliance_keywords = ["程序", "审批", "合规", "违规", "决策"]
                if any(kw in str(issues) for kw in compliance_keywords):
                    suggested.append("compliance_audit")

            if "governance_audit" not in skills_used:
                gov_keywords = ["定性", "处罚", "责任", "处理"]
                if any(kw in query or kw in str(issues) for kw in gov_keywords):
                    suggested.append("governance_audit")

        if context.documents and "document_analysis" not in skills_used:
            suggested.append("document_analysis")
            suggested.append("regulation_query")

        if is_empty and "audit_methodology_enhanced" not in skills_used:
            suggested.append("audit_methodology_enhanced")

        if is_empty and "regulation_query" not in skills_used:
            suggested.append("regulation_query")

        if "整改" in query or "问责" in query:
            if "risk_management_audit" not in skills_used:
                suggested.append("risk_management_audit")

        if "报告" in query or "撰写" in query or "起草" in query:
            if "audit_document_standard" not in skills_used:
                suggested.append("audit_document_standard")
            if "audit_report_writing" not in skills_used:
                suggested.append("audit_report_writing")

        seen = set()
        unique_suggested = []
        for s in suggested:
            if s not in seen and s in self.skill_manager.skills:
                seen.add(s)
                unique_suggested.append(s)

        return unique_suggested[:4]
