"""
响应生成与后处理逻辑
AI分析、问题验�?丰富、建议生成、降级响�?
"""

import json
import os
import re
import uuid
from typing import Any, Dict, List, Optional
from app.core.settings import settings

from app.core.logger import logger
from app.services.ai_assistant.constants import (
    CATEGORY_KEYWORDS,
    CONTENT_TYPE_INSTRUCTIONS,
)
from app.services.error_handler import (
    CircuitBreakerOpenError,
    degradation_manager,
    with_retry,
    RETRY_CONFIGS,
)
from app.services.llm import llm_manager


class ResponseGeneratorMixin:
    """响应生成 Mixin - AI分析、问题验�?丰富、建议生成、降级响�?""

    def _ai_analyze_issues_with_fallback(
        self, extracted_info: Dict, matched_rules: List[Dict],
        project_name: str, audit_target: str, audit_period: str, audit_type: str,
    ) -> List[Dict[str, Any]]:
        try:
            result = degradation_manager.execute_with_fallback(
                "llm_service", self._ai_analyze_issues,
                extracted_info, matched_rules, project_name, audit_target, audit_period, audit_type,
            )
            return result
        except CircuitBreakerOpenError:
            logger.warning("LLM service circuit breaker is open, using fallback")
            return self._fallback_ai_analysis(
                extracted_info, matched_rules, project_name, audit_target, audit_period, audit_type,
            )
        except Exception as e:
            logger.error(f"AI分析异常: {str(e)}")
            return self._fallback_ai_analysis(
                extracted_info, matched_rules, project_name, audit_target, audit_period, audit_type,
            )

    def _ai_analyze_issues(
        self, extracted_info: Dict, matched_rules: List[Dict],
        project_name: str, audit_target: str, audit_period: str, audit_type: str,
    ) -> List[Dict[str, Any]]:
        return self._original_ai_analyze_issues(
            extracted_info, matched_rules, project_name, audit_target, audit_period, audit_type,
        )

    def _original_ai_analyze_issues(
        self, extracted_info: Dict, matched_rules: List[Dict],
        project_name: str, audit_target: str, audit_period: str, audit_type: str,
    ) -> List[Dict[str, Any]]:
        context = self._build_analysis_context(extracted_info, matched_rules)

        type_specific_prompt = ""
        if audit_type == "financial":
            type_specific_prompt = "特别关注财务收支、预算执行、会计核算等方面的问题�?
        elif audit_type == "engineering":
            type_specific_prompt = "特别关注工程项目招标、施工、结算、验收等方面的问题�?
        elif audit_type == "asset":
            type_specific_prompt = "特别关注资产管理、处置、收益等方面的问题�?

        prompt = f"""你是一名经验丰富的审计专家。请根据以下审计资料分析存在的审计问题�?

## 项目信息
- 审计项目：{project_name}
- 审计对象：{audit_target}
- 审计期间：{audit_period}
- 审计类型：{audit_type}

## 审计资料摘要
{context}

## 分析要求
1. 根据提供的资料，识别可能存在的审计问�?
2. 对每个问题，说明�?
   - 问题名称
   - 问题描述（具体表现）
   - 严重程度（重�?重要/一般）
   - 涉及的金额（如有�?
   - 问题类别（从以下类别中选择：财务收支、资产管理、工程项目、政府采购、内部控制、合规管理、政策执行、履职尽责、风险防控、生态环保）
3. 问题数量控制�?-15个之间，突出重点问题
4. {type_specific_prompt}

请以JSON数组格式输出，每个问题包含以下字段：
{{"name": "问题名称", "description": "问题描述", "severity": "严重程度", "amount": "涉及金额", "category": "问题类别"}}

只输出JSON数组，不要其他内容�?
"""

        @with_retry(retry_config=RETRY_CONFIGS["ai"])
        def call_llm():
            result = None
            for model in self.model_priority:
                try:
                    result = llm_manager.generate(model=model, prompt=prompt, temperature=0.2, max_tokens=4000)
                    if result and result.strip():
                        break
                except Exception as e:
                    logger.warning(f"模型 {model} 调用失败: {str(e)}")
                    continue
            return result

        result = call_llm()

        if not result:
            logger.warning("所有模型调用失败，使用备用方案")
            return self._generate_fallback_issues(extracted_info)

        issues = self._parse_json_response(result)
        if issues:
            issues = self._validate_issues(issues)
        else:
            issues = self._generate_fallback_issues(extracted_info)

        return issues

    def _parse_json_response(self, response: str) -> List[Dict]:
        try:
            json_match = re.search(r"\[[\s\S]*\]", response)
            if json_match:
                return json.loads(json_match.group())
            json_match = re.search(r"\{[\s\S]*\}", response)
            if json_match:
                return [json.loads(json_match.group())]
        except json.JSONDecodeError as e:
            logger.error(f"JSON解析失败: {str(e)}")
        return []

    def _validate_issues(self, issues: List[Dict]) -> List[Dict]:
        validated = []
        for issue in issues:
            if not issue.get("name"):
                continue
            severity = issue.get("severity", "一�?)
            if severity not in ["重大", "重要", "一�?]:
                issue["severity"] = "一�?
            if not issue.get("category"):
                issue["category"] = self._auto_classify_issue(issue.get("name", ""))
            validated.append(issue)
        return validated

    def _auto_classify_issue(self, issue_name: str) -> str:
        for category, keywords in CATEGORY_KEYWORDS.items():
            for keyword in keywords:
                if keyword in issue_name:
                    return category
        return "合规管理"

    def _generate_fallback_issues(self, extracted_info: Dict) -> List[Dict]:
        fallback_issues = []
        if extracted_info.get("money_amounts"):
            fallback_issues.append({
                "name": "资金使用情况异常",
                "description": "发现多笔金额交易，需要进一步核实资金使用的合规性�?,
                "severity": "重要",
                "amount": f"涉及{len(extracted_info['money_amounts'])}笔交�?,
                "category": "财务收支",
            })
        if extracted_info.get("tables"):
            fallback_issues.append({
                "name": "表格数据异常",
                "description": "发现表格数据存在异常，需要进一步核实数据的真实性和准确性�?,
                "severity": "一�?,
                "amount": "",
                "category": "财务收支",
            })
        if not fallback_issues:
            fallback_issues.append({
                "name": "审计资料分析",
                "description": "需要对提供的审计资料进行进一步分析，以确定是否存在违规问题�?,
                "severity": "一�?,
                "amount": "",
                "category": "合规管理",
            })
        return fallback_issues

    def _enrich_issues_with_legal_basis(self, issues: List[Dict]) -> List[Dict]:
        enriched = []
        for issue in issues:
            issue_name = issue.get("name", "")
            issue_category = issue.get("category", "")

            search_terms = [issue_name, issue_category]
            rules = []
            for term in search_terms:
                if term:
                    rules.extend(self.rules_db.search_rules(term)[:5])

            seen_rule_ids = set()
            unique_rules = []
            for rule in rules:
                rule_id = rule.get("id", rule.get("name", ""))
                if rule_id not in seen_rule_ids:
                    seen_rule_ids.add(rule_id)
                    unique_rules.append(rule)
            rules = unique_rules[:5]

            regulation_basis = []
            handling_basis = []
            for rule in rules:
                if rule.get("regulation_basis"):
                    regulation_basis.extend(rule["regulation_basis"][:3])
                if rule.get("handling"):
                    handling_basis.append(rule["handling"])

            enriched.append({
                "name": issue.get("name", ""),
                "description": issue.get("description", ""),
                "severity": issue.get("severity", "一�?),
                "amount": issue.get("amount", ""),
                "category": issue.get("category", "合规管理"),
                "regulation_basis": regulation_basis[:5],
                "handling_basis": handling_basis[:3],
                "legal_analysis": self._generate_legal_analysis(issue, rules),
                "evidence_links": [],
            })

        return enriched

    def _generate_legal_analysis(self, issue: Dict, rules: List[Dict]) -> str:
        if not rules:
            return "根据审计判断，该问题需要依据相关法律法规进行处理�?

        prompt = f"""作为审计专家，请为以下审计问题提供法依据分析�?

问题: {issue.get('name', '')}
描述: {issue.get('description', '')}
类别: {issue.get('category', '')}

相关法规条目:
{chr(10).join([f'- {r.get("name", "")}: {r.get("regulation_basis", ["�?])[:2]}' for r in rules[:5]])}

请用150字以内说明适用的法依据和处理处罚建议，要具体、专业、符合审计实务要求�?
"""
        try:
            result = None
            for model in self.model_priority:
                try:
                    result = llm_manager.generate(model=model, prompt=prompt, temperature=0.2, max_tokens=600)
                    if result:
                        break
                except Exception as exc:
                    logger.warning(f"[services.ai_assistant.response_generator] Silent Exception: {exc}", exc_info=True)
                    continue
            return result if result else "建议依据相关法律法规进行处理�?
        except Exception:
            return "建议依据相关法律法规进行处理�?

    def _generate_suggestions(self, issues: List[Dict]) -> List[str]:
        if not issues:
            return ["未发现重大问题，建议继续加强内部控制�?]

        critical = [i for i in issues if i.get("severity") == "重大"]
        important = [i for i in issues if i.get("severity") == "重要"]
        general = [i for i in issues if i.get("severity") == "一�?]

        prompt = f"""作为审计专家，请为以下审计问题生成审计建议�?

### 重大问题 ({len(critical)}�?:
{chr(10).join([f'- {issue.get("name", "")} ({issue.get("category", "")})' for issue in critical])}

### 重要问题 ({len(important)}�?:
{chr(10).join([f'- {issue.get("name", "")} ({issue.get("category", "")})' for issue in important])}

### 一般问�?({len(general)}�?:
{chr(10).join([f'- {issue.get("name", "")} ({issue.get("category", "")})' for issue in general[:5]])}

## 要求:
1. 针对重大问题，提出具体整改建议，包括责任落实和整改时�?
2. 针对重要问题，提出改进建议，包括制度完善和流程优�?
3. 针对一般问题，提出预防建议
4. 建议要具体可操作，符合审计实务要�?
5. 语气正式、专�?

请以JSON数组格式输出建议列表，每个建议为一个字符串�?
"""
        try:
            result = None
            for model in self.model_priority:
                try:
                    result = llm_manager.generate(model=model, prompt=prompt, temperature=0.4, max_tokens=3000)
                    if result:
                        break
                except Exception as exc:
                    logger.warning(f"[services.ai_assistant.response_generator] Silent Exception: {exc}", exc_info=True)
                    continue
            if not result:
                return self._default_suggestions(issues)
            suggestions = self._parse_json_response(result)
            if suggestions:
                return suggestions
        except Exception as e:
            logger.error(f"生成建议失败: {str(e)}")

        return self._default_suggestions(issues)

    def _default_suggestions(self, issues: List[Dict]) -> List[str]:
        suggestions = []
        critical = [i for i in issues if i.get("severity") == "重大"]
        important = [i for i in issues if i.get("severity") == "重要"]

        if critical:
            suggestions.append(
                f"针对发现的{len(critical)}个重大问题，建议立即组织整改，明确整改责任人和整改时限，确保问题得到及时解决�?
            )
        if important:
            suggestions.append(
                f"针对{len(important)}个重要问题，建议相关单位完善内部控制制度，加强日常监督，防止类似问题再次发生�?
            )
        suggestions.append("建议加强财务管理和会计核算工作，确保各项经济业务合法合规�?)
        suggestions.append("建议建立健全问题整改长效机制，定期开展自查自纠�?)
        suggestions.append("建议加强对审计发现问题的跟踪检查，确保整改措施落实到位�?)
        return suggestions

    def _get_issue_categories(self, issues: List[Dict]) -> Dict[str, int]:
        categories = {}
        for issue in issues:
            cat = issue.get("category", "其他")
            categories[cat] = categories.get(cat, 0) + 1
        return categories

    def generate_content(self, prompt: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        logger.info(f"生成审计内容: prompt={prompt[:50]}...")

        try:
            context = context or {}
            project_name = context.get("project_name", "未知项目")
            audit_target = context.get("audit_target", "未知对象")
            audit_period = context.get("audit_period", "未知期间")
            content_type = context.get("content_type", "general")

            content_prompt = self._build_content_generation_prompt(
                prompt, project_name, audit_target, audit_period, content_type, context,
            )
            generated_content = self._call_llm_with_fallback(content_prompt, max_tokens=3000)

            return {
                "success": True,
                "prompt": prompt,
                "generated_content": generated_content,
                "content_type": content_type,
                "project_name": project_name,
                "degradation_mode": degradation_manager.degradation_level.value,
            }

        except CircuitBreakerOpenError as e:
            logger.warning(f"LLM服务熔断器开�? {str(e)}")
            return self._generate_degraded_content_response(prompt, "内容生成服务暂时不可用，请稍后重�?)
        except Exception as e:
            logger.error(f"生成审计内容失败: {str(e)}")
            return self._generate_degraded_content_response(prompt, f"内容生成失败: {str(e)}")

    def _build_content_generation_prompt(
        self, prompt: str, project_name: str, audit_target: str,
        audit_period: str, content_type: str, context: Dict[str, Any],
    ) -> str:
        instruction = CONTENT_TYPE_INSTRUCTIONS.get(content_type, CONTENT_TYPE_INSTRUCTIONS["general"])

        full_prompt = f"""你是一名专业的审计文书撰写专家。请根据以下要求生成审计内容�?

## 项目信息
- 审计项目：{project_name}
- 审计对象：{audit_target}
- 审计期间：{audit_period}

## 内容类型
{content_type}

## 用户要求
{prompt}

## 撰写要求
{instruction}
1. 语言要正式、专业、规�?
2. 内容要客观、准确、完�?
3. 格式要清晰、层次分�?
4. 符合审计文书规范要求
"""

        if context.get("issues"):
            full_prompt += "\n\n## 相关审计发现\n"
            for issue in context["issues"][:5]:
                full_prompt += f"- {issue.get('name', '')}: {issue.get('description', '')}\n"

        if context.get("extracted_info"):
            full_prompt += f"\n## 参考资料\n{str(context['extracted_info'])[:1500]}\n"

        return full_prompt

    def _generate_degraded_content_response(self, prompt: str, error_message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "prompt": prompt,
            "generated_content": f"【提示】{error_message}\n\n建议稍后重试，或联系系统管理员检查AI服务状态�?,
            "content_type": "degraded",
            "degradation_mode": degradation_manager.degradation_level.value,
        }

    def chat(self, query: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        logger.info(f"AI对话: query={query[:50]}...")

        try:
            from app.services.audit_document_chat import audit_document_chat

            context = context or {}
            session_id = context.get("session_id", str(uuid.uuid4()))
            document_type = context.get("document_type")
            project_info = {
                "project_name": context.get("project_name", "未知项目"),
                "audit_target": context.get("audit_target", "未知对象"),
                "audit_period": context.get("audit_period", "未知期间"),
                "issues": context.get("issues", []),
            }

            result = audit_document_chat.chat(
                session_id=session_id, message=query,
                document_type=document_type, context=project_info,
            )

            return {
                "success": True,
                "session_id": session_id,
                "response": result.get("response", ""),
                "document_type": result.get("document_type"),
                "timestamp": result.get("timestamp"),
                "degradation_mode": degradation_manager.degradation_level.value,
            }

        except CircuitBreakerOpenError as e:
            logger.warning(f"对话服务熔断器开�? {str(e)}")
            return {"success": False, "error": "AI对话服务暂时不可用，请稍后重�?, "degradation_mode": degradation_manager.degradation_level.value}
        except Exception as e:
            logger.error(f"AI对话失败: {str(e)}")
            return {"success": False, "error": f"对话处理失败: {str(e)}", "degradation_mode": degradation_manager.degradation_level.value}

    def get_suggestions(self, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        logger.info("获取AI审计建议")

        try:
            context = context or {}
            issues = context.get("issues", [])
            project_name = context.get("project_name", "未知项目")
            audit_target = context.get("audit_target", "未知对象")
            audit_period = context.get("audit_period", "未知期间")

            if not issues:
                return {"success": True, "suggestions": ["当前暂无审计问题，建议继续加强内部控制�?], "project_name": project_name, "count": 0}

            suggestions = self._generate_suggestions(issues)
            return {
                "success": True, "suggestions": suggestions, "count": len(suggestions),
                "project_name": project_name, "audit_target": audit_target,
                "audit_period": audit_period, "degradation_mode": degradation_manager.degradation_level.value,
            }

        except CircuitBreakerOpenError as e:
            logger.warning(f"建议服务熔断器开�? {str(e)}")
            return {
                "success": False, "error": "AI建议服务暂时不可用，请稍后重�?,
                "suggestions": self._default_suggestions([]),
                "degradation_mode": degradation_manager.degradation_level.value,
            }
        except Exception as e:
            logger.error(f"获取AI建议失败: {str(e)}")
            return {
                "success": False, "error": f"建议生成失败: {str(e)}",
                "suggestions": self._default_suggestions([]),
                "degradation_mode": degradation_manager.degradation_level.value,
            }

    def list_models(self) -> Dict[str, Any]:
        logger.info("获取AI模型列表")
        try:
            models = llm_manager.list_models()
            default_model = settings.OLLAMA_MODEL
            return {"success": True, "models": models, "count": len(models), "default_model": default_model, "degradation_mode": degradation_manager.degradation_level.value}
        except Exception as e:
            logger.error(f"获取模型列表失败: {str(e)}")
            return {"success": False, "error": f"获取模型列表失败: {str(e)}", "models": [], "count": 0, "default_model": ""}
