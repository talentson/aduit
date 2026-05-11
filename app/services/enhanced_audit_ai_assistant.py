"""
增强版审计AI助手
集成异常处理、状态机、断点续传、多级降级策略
"""

import json
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Callable
from enum import Enum

from app.services.legacy_audit import OptimizedAuditAnalyzer
from app.core.logger import logger
from app.services.audit_rules_database import audit_rules_database as rules_db
from app.services.document_parser import create_parser
from app.services.llm_service import llm_manager

# 新增的模块
from app.services.error_handler import (
    ErrorType,
    classify_error,
    degradation_manager,
    ServiceStatus,
    DegradationLevel,
    RETRY_CONFIGS,
    with_retry,
    CircuitBreakerOpenError,
)
from app.services.analysis_session import (
    AnalysisSession,
    AnalysisStep,
    StepStatus,
    SessionStateMachine,
    session_persistence,
)


def create_analyzer(max_workers=4):
    return OptimizedAuditAnalyzer(max_workers)


class EnhancedAuditAIAssistant:
    """增强版审计AI助手 - 集成稳定性优化"""

    # 审计问题分类标签体系（扩展版）
    ISSUE_CATEGORIES = {
        "财务收支": ["预算执行", "资金使用", "会计核算", "财务报表"],
        "资产管理": ["资产核算", "资产处置", "资产收益", "资产保全"],
        "工程项目": ["工程招标", "工程施工", "工程结算", "工程验收"],
        "政府采购": ["采购程序", "采购合同", "采购验收", "采购付款"],
        "内部控制": ["制度建设", "执行情况", "监督检查", "责任追究"],
        "合规管理": ["法律法规执行", "政策落实", "程序合规", "文件管理"],
        # 新增类别
        "政策执行": ["政策落实", "决策部署", "中央八项规定", "产业政策"],
        "履职尽责": ["经济责任", "重大决策", "国有资产监管", "职责履行"],
        "风险防控": ["风险识别", "风险评估", "隐性债务", "金融风险"],
        "生态环保": ["自然资源", "生态保护", "污染防治", "耕地保护"],
    }

    def __init__(self, enable_resume: bool = True):
        self.parser = create_parser(enable_ocr=True)
        self.analyzer = create_analyzer(max_workers=4)
        self.rules_db = rules_db
        self.enable_resume = enable_resume
        
        # 优化模型调用顺序，增加更多备选模型
        self.model_priority = ["ollama-llama3", "ollama-phi3", "deepseek-chat", "gpt-3.5-turbo", "gpt-4"]
        
        # 初始化降级管理器
        self._init_degradation()
    
    def _init_degradation(self):
        """初始化降级管理器"""
        # 注册服务状态
        degradation_manager.update_service_status("llm_service", ServiceStatus.HEALTHY)
        degradation_manager.update_service_status("document_parser", ServiceStatus.HEALTHY)
        degradation_manager.update_service_status("rules_database", ServiceStatus.HEALTHY)
        
        # 注册熔断器
        degradation_manager.register_circuit_breaker(
            "llm_service",
            failure_threshold=5,
            recovery_timeout=60.0
        )
        degradation_manager.register_circuit_breaker(
            "document_parser",
            failure_threshold=3,
            recovery_timeout=30.0
        )
        
        # 注册降级处理函数
        degradation_manager.register_fallback("llm_service", self._fallback_ai_analysis)
        degradation_manager.register_fallback("document_parser", self._fallback_parse)

    def _fallback_parse(self, file_paths: List[str]) -> Dict[str, Any]:
        """文档解析降级处理"""
        logger.warning("Using fallback document parser")
        return {
            "documents": [{"content": "[文档解析失败，使用简化模式]", "file_path": fp} for fp in file_paths],
            "tables": [],
            "errors": []
        }
    
    def _fallback_ai_analysis(
        self,
        extracted_info: Dict,
        matched_rules: List[Dict],
        project_name: str,
        audit_target: str,
        audit_period: str,
        audit_type: str
    ) -> List[Dict[str, Any]]:
        """AI分析降级处理 - 使用规则匹配"""
        logger.warning("Using fallback AI analysis - rule based")
        
        fallback_issues = []
        
        # 基于规则匹配结果生成问题
        for rule in matched_rules[:10]:
            issue = {
                "name": rule.get("name", "审计问题"),
                "description": rule.get("description", "根据规则匹配发现"),
                "severity": rule.get("severity", "一般"),
                "amount": "",
                "category": rule.get("category", "合规管理"),
                "regulation_basis": rule.get("regulation_basis", []),
                "handling_basis": [rule.get("handling", "")] if rule.get("handling") else [],
                "legal_analysis": "该问题依据相关审计规则进行定性，建议按照内部规定进行处理。",
                "evidence_links": [],
                "is_fallback": True  # 标记为降级生成
            }
            fallback_issues.append(issue)
        
        if not fallback_issues:
            fallback_issues = [{
                "name": "需人工审核",
                "description": "AI分析服务暂不可用，请稍后重试或人工审核审计资料。",
                "severity": "一般",
                "amount": "",
                "category": "合规管理",
                "regulation_basis": [],
                "handling_basis": [],
                "legal_analysis": "建议在AI服务恢复后重新进行分析。",
                "evidence_links": [],
                "is_fallback": True
            }]
        
        return fallback_issues

    def analyze_documents(
        self,
        file_paths: List[str],
        project_name: str,
        audit_target: str,
        audit_period: str,
        audit_type: str = "general",
        session_id: str = None,
    ) -> Dict[str, Any]:
        """分析上传的文档/表格，识别审计问题（支持断点续传）"""

        logger.info(f"开始AI分析: 项目={project_name}, 文件数={len(file_paths)}")

        # 创建或恢复会话
        session = self._get_or_create_session(
            session_id, project_name, audit_target, audit_period, audit_type, file_paths
        )

        try:
            # 根据当前步骤继续执行
            result = self._execute_analysis(session)
            
            # 保存最终结果
            session.final_result = result
            session.overall_status = StepStatus.COMPLETED
            session.completed_at = time.time()
            session_persistence.save(session)
            
            # 更新服务状态
            degradation_manager.update_service_status("llm_service", ServiceStatus.HEALTHY)
            
            return result
            
        except Exception as e:
            error_type = classify_error(e)
            logger.error(f"分析文档失败: {str(e)}, 类型: {error_type.value}")
            
            # 更新服务状态
            if error_type == ErrorType.TRANSIENT:
                degradation_manager.update_service_status("llm_service", ServiceStatus.DEGRADED)
            else:
                degradation_manager.update_service_status("llm_service", ServiceStatus.FAILED)
            
            # 保存失败状态
            session.fail_step(session.current_step, str(e))
            session.final_result = None
            session_persistence.save(session)
            
            return {
                "success": False,
                "error": str(e),
                "error_type": error_type.value,
                "session_id": session.session_id,
                "can_resume": session.can_resume(),
                "project_name": project_name,
                "audit_target": audit_target,
                "audit_period": audit_period,
                "issues": [],
                "suggestions": []
            }

    def _get_or_create_session(
        self,
        session_id: str,
        project_name: str,
        audit_target: str,
        audit_period: str,
        audit_type: str,
        file_paths: List[str]
    ) -> AnalysisSession:
        """获取或创建会话"""
        # 尝试恢复现有会话
        if session_id and self.enable_resume:
            existing_session = session_persistence.load(session_id)
            if existing_session and existing_session.can_resume():
                logger.info(f"恢复会话: {session_id}")
                return existing_session
        
        # 创建新会话
        new_session = AnalysisSession.create(
            project_id=str(uuid.uuid4()),
            project_name=project_name,
            audit_target=audit_target,
            audit_period=audit_period,
            audit_type=audit_type,
            file_paths=file_paths
        )
        
        session_persistence.save(new_session)
        logger.info(f"创建新会话: {new_session.session_id}")
        
        return new_session

    def _execute_analysis(self, session: AnalysisSession) -> Dict[str, Any]:
        """执行分析流程（支持断点续传）"""
        step_order = [
            AnalysisStep.PARSING,
            AnalysisStep.EXTRACTING,
            AnalysisStep.MATCHING,
            AnalysisStep.ANALYZING,
            AnalysisStep.ENRICHING,
            AnalysisStep.GENERATING,
        ]
        
        # 确定起始步骤
        start_step = session.get_resume_point()
        start_index = step_order.index(start_step) if start_step in step_order else 0
        
        # 获取之前步骤的结果
        parsing_result = session.step_results.get(AnalysisStep.PARSING.value)
        parsed_data = parsing_result.data.get("parsed_data") if parsing_result and parsing_result.data else None
        extracting_result = session.step_results.get(AnalysisStep.EXTRACTING.value)
        extracted_info = extracting_result.data.get("extracted_info") if extracting_result and extracting_result.data else None
        matching_result = session.step_results.get(AnalysisStep.MATCHING.value)
        matched_rules = matching_result.data.get("matched_rules") if matching_result and matching_result.data else None
        analyzing_result = session.step_results.get(AnalysisStep.ANALYZING.value)
        audit_issues = analyzing_result.data.get("issues") if analyzing_result and analyzing_result.data else None
        
        # 执行各步骤
        for i in range(start_index, len(step_order)):
            step = step_order[i]
            session.start_step(step)
            
            try:
                if step == AnalysisStep.PARSING:
                    if not parsed_data:
                        parsed_data = self.parser.parse_files(session.file_paths)
                    session.complete_step(step, {"parsed_data": parsed_data})
                    
                elif step == AnalysisStep.EXTRACTING:
                    if not extracted_info:
                        extracted_info = self._extract_key_info(parsed_data)
                    session.complete_step(step, {"extracted_info": extracted_info})
                    
                elif step == AnalysisStep.MATCHING:
                    if not matched_rules:
                        matched_rules = self._match_rules(extracted_info)
                    session.complete_step(step, {"matched_rules": matched_rules})
                    
                elif step == AnalysisStep.ANALYZING:
                    if not audit_issues:
                        audit_issues = self._ai_analyze_issues_with_fallback(
                            extracted_info, matched_rules,
                            session.project_name, session.audit_target,
                            session.audit_period, session.audit_type
                        )
                    session.complete_step(step, {"issues": audit_issues})
                    session.total_issues = len(audit_issues)
                    
                elif step == AnalysisStep.ENRICHING:
                    enriched_issues = self._enrich_issues_with_legal_basis(audit_issues)
                    session.complete_step(step, {"enriched_issues": enriched_issues})
                    
                elif step == AnalysisStep.GENERATING:
                    suggestions = self._generate_suggestions(enriched_issues)
                    session.complete_step(step, {"suggestions": suggestions})
                    
                    # 生成最终结果
                    return self._build_final_result(session, enriched_issues, suggestions, matched_rules)
                
                # 保存进度
                session_persistence.save(session)
                
            except Exception as e:
                logger.error(f"步骤 {step.value} 执行失败: {str(e)}")
                session.fail_step(step, str(e))
                session_persistence.save(session)
                raise
        
        # 生成最终结果
        enriching_result = session.step_results.get(AnalysisStep.ENRICHING.value)
        enriched_issues = enriching_result.data.get("enriched_issues", []) if enriching_result and enriching_result.data else []
        generating_result = session.step_results.get(AnalysisStep.GENERATING.value)
        suggestions = generating_result.data.get("suggestions", []) if generating_result and generating_result.data else []
        
        return self._build_final_result(session, enriched_issues, suggestions, matched_rules)

    def _build_final_result(
        self,
        session: AnalysisSession,
        enriched_issues: List[Dict],
        suggestions: List[str],
        matched_rules: List[Dict]
    ) -> Dict[str, Any]:
        """构建最终结果"""
        return {
            "success": True,
            "session_id": session.session_id,
            "project_name": session.project_name,
            "audit_target": session.audit_target,
            "audit_period": session.audit_period,
            "summary": {
                "total_issues": len(enriched_issues),
                "critical_count": sum(1 for i in enriched_issues if i.get("severity") == "重大"),
                "important_count": sum(1 for i in enriched_issues if i.get("severity") == "重要"),
                "general_count": sum(1 for i in enriched_issues if i.get("severity") == "一般"),
                "categories": self._get_issue_categories(enriched_issues)
            },
            "issues": enriched_issues,
            "suggestions": suggestions,
            "extracted_info": (session.step_results.get(AnalysisStep.EXTRACTING.value).data.get("extracted_info", {})
                              if session.step_results.get(AnalysisStep.EXTRACTING.value) and session.step_results.get(AnalysisStep.EXTRACTING.value).data else {}),
            "matched_rules_count": len(matched_rules),
            "processing_time": session.completed_at - session.created_at if session.completed_at else 0,
            "degradation_mode": degradation_manager.degradation_level.value
        }

    def _ai_analyze_issues_with_fallback(
        self,
        extracted_info: Dict,
        matched_rules: List[Dict],
        project_name: str,
        audit_target: str,
        audit_period: str,
        audit_type: str
    ) -> List[Dict[str, Any]]:
        """AI分析（带降级策略）"""
        
        try:
            # 尝试使用降级管理器执行
            result = degradation_manager.execute_with_fallback(
                "llm_service",
                self._ai_analyze_issues,
                extracted_info, matched_rules, project_name, audit_target, audit_period, audit_type
            )
            return result
        except CircuitBreakerOpenError:
            logger.warning("LLM service circuit breaker is open, using fallback")
            return self._fallback_ai_analysis(
                extracted_info, matched_rules, project_name, audit_target, audit_period, audit_type
            )
        except Exception as e:
            logger.error(f"AI分析异常: {str(e)}")
            # 返回基于规则的降级结果
            return self._fallback_ai_analysis(
                extracted_info, matched_rules, project_name, audit_target, audit_period, audit_type
            )

    def _ai_analyze_issues(
        self,
        extracted_info: Dict,
        matched_rules: List[Dict],
        project_name: str,
        audit_target: str,
        audit_period: str,
        audit_type: str
    ) -> List[Dict[str, Any]]:
        """使用AI分析问题（原始方法，保留向后兼容）"""
        # 调用原始方法
        return self._original_ai_analyze_issues(
            extracted_info, matched_rules, project_name, audit_target, audit_period, audit_type
        )

    def _original_ai_analyze_issues(
        self,
        extracted_info: Dict,
        matched_rules: List[Dict],
        project_name: str,
        audit_target: str,
        audit_period: str,
        audit_type: str
    ) -> List[Dict[str, Any]]:
        """原始AI分析方法"""
        from app.services.llm_service import llm_manager
        
        context = self._build_analysis_context(extracted_info, matched_rules)

        type_specific_prompt = ""
        if audit_type == "financial":
            type_specific_prompt = "特别关注财务收支、预算执行、会计核算等方面的问题。"
        elif audit_type == "engineering":
            type_specific_prompt = "特别关注工程项目招标、施工、结算、验收等方面的问题。"
        elif audit_type == "asset":
            type_specific_prompt = "特别关注资产管理、处置、收益等方面的问题。"

        prompt = f"""你是一名经验丰富的审计专家。请根据以下审计资料分析存在的审计问题。

## 项目信息
- 审计项目：{project_name}
- 审计对象：{audit_target}
- 审计期间：{audit_period}
- 审计类型：{audit_type}

## 审计资料摘要
{context}

## 分析要求
1. 根据提供的资料，识别可能存在的审计问题
2. 对每个问题，说明：
   - 问题名称
   - 问题描述（具体表现）
   - 严重程度（重大/重要/一般）
   - 涉及的金额（如有）
   - 问题类别（从以下类别中选择：财务收支、资产管理、工程项目、政府采购、内部控制、合规管理、政策执行、履职尽责、风险防控、生态环保）
3. 问题数量控制在8-15个之间，突出重点问题
4. {type_specific_prompt}

请以JSON数组格式输出，每个问题包含以下字段：
{{"name": "问题名称", "description": "问题描述", "severity": "严重程度", "amount": "涉及金额", "category": "问题类别"}}

只输出JSON数组，不要其他内容。
"""

        # 使用重试装饰器
        @with_retry(retry_config=RETRY_CONFIGS["ai"])
        def call_llm():
            result = None
            for model in self.model_priority:
                try:
                    result = llm_manager.generate(
                        model=model, prompt=prompt, temperature=0.2, max_tokens=4000
                    )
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

    # ========== 以下为保留的原有方法，保持向后兼容 ==========
    
    def _extract_key_info(self, parsed_data: Dict) -> Dict[str, Any]:
        """提取关键信息"""
        info = {
            "texts": [],
            "tables": [],
            "financial_data": [],
            "persons": [],
            "organizations": [],
            "money_amounts": [],
            "dates": [],
        }

        for doc in parsed_data.get("documents", []):
            text = doc.get("content", "")
            if text:
                info["texts"].append(text[:8000])

        for table in parsed_data.get("tables", []):
            table_info = {
                "headers": table.get("headers", table.get("data", [])[0] if table.get("data") else []),
                "rows": table.get("rows", table.get("data", [])[1:] if table.get("data") else [])[:100],
                "source": table.get("sheet_name", table.get("page", "unknown"))
            }
            info["tables"].append(table_info)

        money_pattern = re.compile(r"(\d+(?:\.\d+)?)\s*(万|亿|元|千元|万元|亿美元|亿日元)")
        for text in info["texts"]:
            matches = money_pattern.findall(text)
            for amount, unit in matches:
                info["money_amounts"].append({"amount": amount, "unit": unit})

        date_pattern = re.compile(r"(\d{4}[年/-]\d{1,2}[月/-]\d{1,2}[日]?)")
        for text in info["texts"]:
            matches = date_pattern.findall(text)
            info["dates"].extend(matches)

        return info

    def _match_rules(self, extracted_info: Dict) -> List[Dict]:
        """匹配规则库"""
        matched = []

        search_keywords = [
            "违规", "违法", "违反", "未按规定", "未按照", "擅自", "套取", "截留", "挪用", "侵占",
            "骗取", "超标", "超标准", "未经批准", "未履行", "未执行", "未落实", "虚假",
            "漏报", "错报", "瞒报", "虚报", "伪造", "变造", "篡改", "违规操作",
            "程序不合规", "手续不全", "资料缺失", "审批缺失", "监督不力", "管理漏洞"
        ]

        all_text = " ".join(extracted_info.get("texts", []))

        for keyword in search_keywords:
            if keyword in all_text:
                rules = self.rules_db.search_rules(keyword)[:8]
                matched.extend(rules)

        seen = set()
        unique_matched = []
        for rule in matched:
            rule_id = rule.get("id", rule.get("name", ""))
            if rule_id not in seen:
                seen.add(rule_id)
                unique_matched.append(rule)

        return unique_matched[:30]

    def _build_analysis_context(self, extracted_info: Dict, matched_rules: List[Dict]) -> str:
        """构建分析上下文"""
        context_parts = []

        if matched_rules:
            context_parts.append("## 可能适用的审计规则")
            for rule in matched_rules[:15]:
                context_parts.append(
                    f"- {rule.get('name', '')}: {rule.get('description', '')[:300]}"
                )

        if extracted_info.get("texts"):
            context_parts.append("\n## 审计资料内容摘要")
            for i, text in enumerate(extracted_info["texts"][:5], 1):
                context_parts.append(f"\n【文档{i}】\n{text[:2000]}")

        if extracted_info.get("tables"):
            context_parts.append("\n## 表格数据")
            for i, table in enumerate(extracted_info["tables"][:5], 1):
                context_parts.append(f"\n【表格{i}】(来源: {table.get('source', 'unknown')})")
                if table.get("headers"):
                    context_parts.append(f"表头: {', '.join(table['headers'])}")
                if table.get("rows"):
                    for row in table["rows"][:10]:
                        context_parts.append(f"数据行: {row}")

        if extracted_info.get("money_amounts"):
            context_parts.append("\n## 金额信息")
            amounts = extracted_info["money_amounts"][:20]
            for amt in amounts:
                context_parts.append(f"- {amt['amount']}{amt['unit']}")

        return "\n".join(context_parts)

    def _parse_json_response(self, response: str) -> List[Dict]:
        """解析JSON响应"""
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
        """验证和修复问题数据"""
        validated_issues = []
        
        for issue in issues:
            if not issue.get("name"):
                continue
            
            severity = issue.get("severity", "一般")
            if severity not in ["重大", "重要", "一般"]:
                issue["severity"] = "一般"
            
            if not issue.get("category"):
                issue["category"] = self._auto_classify_issue(issue.get("name", ""))
            
            validated_issues.append(issue)
        
        return validated_issues

    def _auto_classify_issue(self, issue_name: str) -> str:
        """自动分类问题"""
        category_keywords = {
            "财务收支": ["预算", "资金", "会计", "财务", "收支", "报表"],
            "资产管理": ["资产", "设备", "固定资产", "资产处置"],
            "工程项目": ["工程", "项目", "招标", "施工", "结算"],
            "政府采购": ["采购", "招标", "合同"],
            "内部控制": ["内控", "制度", "流程", "监督"],
            "合规管理": ["合规", "法规", "政策", "程序"],
            "政策执行": ["政策", "中央", "决策", "部署"],
            "履职尽责": ["责任", "经济责任", "决策", "职责"],
            "风险防控": ["风险", "防控", "债务", "金融"],
            "生态环保": ["环境", "生态", "资源", "污染"]
        }
        
        for category, keywords in category_keywords.items():
            for keyword in keywords:
                if keyword in issue_name:
                    return category
        
        return "合规管理"

    def _generate_fallback_issues(self, extracted_info: Dict) -> List[Dict]:
        """生成备用问题列表"""
        fallback_issues = []
        
        if extracted_info.get("money_amounts"):
            fallback_issues.append({
                "name": "资金使用情况异常",
                "description": "发现多笔金额交易，需要进一步核实资金使用的合规性。",
                "severity": "重要",
                "amount": f"涉及{len(extracted_info['money_amounts'])}笔交易",
                "category": "财务收支"
            })
        
        if extracted_info.get("tables"):
            fallback_issues.append({
                "name": "表格数据异常",
                "description": "发现表格数据存在异常，需要进一步核实数据的真实性和准确性。",
                "severity": "一般",
                "amount": "",
                "category": "财务收支"
            })
        
        if not fallback_issues:
            fallback_issues.append({
                "name": "审计资料分析",
                "description": "需要对提供的审计资料进行进一步分析，以确定是否存在违规问题。",
                "severity": "一般",
                "amount": "",
                "category": "合规管理"
            })
        
        return fallback_issues

    def _enrich_issues_with_legal_basis(self, issues: List[Dict]) -> List[Dict]:
        """为问题添加法依据和处理处罚建议"""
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

            enriched_issue = {
                "name": issue.get("name", ""),
                "description": issue.get("description", ""),
                "severity": issue.get("severity", "一般"),
                "amount": issue.get("amount", ""),
                "category": issue.get("category", "合规管理"),
                "regulation_basis": regulation_basis[:5],
                "handling_basis": handling_basis[:3],
                "legal_analysis": self._generate_legal_analysis(issue, rules),
                "evidence_links": []
            }

            enriched.append(enriched_issue)

        return enriched

    def _generate_legal_analysis(self, issue: Dict, rules: List[Dict]) -> str:
        """生成法依据分析"""
        if not rules:
            return "根据审计判断，该问题需要依据相关法律法规进行处理。"

        prompt = f"""作为审计专家，请为以下审计问题提供法依据分析：

问题: {issue.get('name', '')}
描述: {issue.get('description', '')}
类别: {issue.get('category', '')}

相关法规条目:
{chr(10).join([f'- {r.get("name", "")}: {r.get("regulation_basis", ["无"])[:2]}' for r in rules[:5]])}

请用150字以内说明适用的法依据和处理处罚建议，要具体、专业、符合审计实务要求。
"""

        try:
            result = None
            for model in self.model_priority:
                try:
                    result = llm_manager.generate(
                        model=model, prompt=prompt, temperature=0.2, max_tokens=600
                    )
                    if result:
                        break
                except Exception:
                    continue
            if not result:
                return "建议依据相关法律法规进行处理。"
            return result
        except Exception:
            return "建议依据相关法律法规进行处理。"

    def _generate_suggestions(self, issues: List[Dict]) -> List[str]:
        """生成审计建议"""
        if not issues:
            return ["未发现重大问题，建议继续加强内部控制。"]

        critical = [i for i in issues if i.get("severity") == "重大"]
        important = [i for i in issues if i.get("severity") == "重要"]
        general = [i for i in issues if i.get("severity") == "一般"]
        
        category_issues = {}
        for issue in issues:
            category = issue.get("category", "其他")
            if category not in category_issues:
                category_issues[category] = []
            category_issues[category].append(issue)

        prompt = f"""作为审计专家，请为以下审计问题生成审计建议。

### 重大问题 ({len(critical)}个):
{chr(10).join([f'- {issue.get("name", "")} ({issue.get("category", "")})' for issue in critical])}

### 重要问题 ({len(important)}个):
{chr(10).join([f'- {issue.get("name", "")} ({issue.get("category", "")})' for issue in important])}

### 一般问题 ({len(general)}个):
{chr(10).join([f'- {issue.get("name", "")} ({issue.get("category", "")})' for issue in general[:5]])}

## 要求:
1. 针对重大问题，提出具体整改建议，包括责任落实和整改时限
2. 针对重要问题，提出改进建议，包括制度完善和流程优化
3. 针对一般问题，提出预防建议
4. 建议要具体可操作，符合审计实务要求
5. 语气正式、专业

请以JSON数组格式输出建议列表，每个建议为一个字符串。
"""

        try:
            result = None
            for model in self.model_priority:
                try:
                    result = llm_manager.generate(
                        model=model, prompt=prompt, temperature=0.4, max_tokens=3000
                    )
                    if result:
                        break
                except Exception:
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
        """生成默认建议"""
        suggestions = []

        critical = [i for i in issues if i.get("severity") == "重大"]
        important = [i for i in issues if i.get("severity") == "重要"]

        if critical:
            suggestions.append(
                f"针对发现的{len(critical)}个重大问题，建议立即组织整改，明确整改责任人和整改时限，确保问题得到及时解决。"
            )

        if important:
            suggestions.append(
                f"针对{len(important)}个重要问题，建议相关单位完善内部控制制度，加强日常监督，防止类似问题再次发生。"
            )

        suggestions.append("建议加强财务管理和会计核算工作，确保各项经济业务合法合规。")
        suggestions.append("建议建立健全问题整改长效机制，定期开展自查自纠。")
        suggestions.append("建议加强对审计发现问题的跟踪检查，确保整改措施落实到位。")

        return suggestions

    def _get_issue_categories(self, issues: List[Dict]) -> Dict[str, int]:
        """获取问题分类统计"""
        categories = {}
        for issue in issues:
            category = issue.get("category", "其他")
            categories[category] = categories.get(category, 0) + 1
        return categories
    
    # ===== 会话管理方法 =====
    
    def get_session_status(self, session_id: str) -> Optional[Dict[str, Any]]:
        """获取会话状态"""
        session = session_persistence.load(session_id)
        if session:
            return session.to_dict()
        return None
    
    def list_sessions(self, project_id: str = None) -> List[Dict[str, Any]]:
        """列出所有会话"""
        sessions = session_persistence.list_sessions(project_id)
        return [s.to_dict() for s in sessions]
    
    def delete_session(self, session_id: str) -> bool:
        """删除会话"""
        session_persistence.delete(session_id)
        return True

    def analyze_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """直接分析传入的审计数据字典

        Args:
            data: 审计数据字典，包含 texts、tables、financial_data 等字段

        Returns:
            包含分析结果的字典，包含 issues 和 suggestions
        """
        logger.info("开始分析审计数据（无文件模式）")

        try:
            extracted_info = self._extract_info_from_data(data)

            matched_rules = self._match_rules(extracted_info)

            audit_issues = self._ai_analyze_issues_with_fallback(
                extracted_info,
                matched_rules,
                project_name=data.get("project_name", "未知项目"),
                audit_target=data.get("audit_target", "未知对象"),
                audit_period=data.get("audit_period", "未知期间"),
                audit_type=data.get("audit_type", "general")
            )

            enriched_issues = self._enrich_issues_with_legal_basis(audit_issues)
            suggestions = self._generate_suggestions(enriched_issues)

            return {
                "success": True,
                "data_type": "direct_analysis",
                "summary": {
                    "total_issues": len(enriched_issues),
                    "critical_count": sum(1 for i in enriched_issues if i.get("severity") == "重大"),
                    "important_count": sum(1 for i in enriched_issues if i.get("severity") == "重要"),
                    "general_count": sum(1 for i in enriched_issues if i.get("severity") == "一般"),
                    "categories": self._get_issue_categories(enriched_issues)
                },
                "issues": enriched_issues,
                "suggestions": suggestions,
                "extracted_info": extracted_info,
                "matched_rules_count": len(matched_rules),
                "degradation_mode": degradation_manager.degradation_level.value
            }

        except CircuitBreakerOpenError as e:
            logger.warning(f"LLM服务熔断器开启: {str(e)}")
            return self._generate_degraded_response(data, "LLM服务暂时不可用，请稍后重试")
        except Exception as e:
            logger.error(f"分析审计数据失败: {str(e)}")
            return self._generate_degraded_response(data, f"分析失败: {str(e)}")

    def _extract_info_from_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """从传入的数据字典中提取信息"""
        info = {
            "texts": [],
            "tables": [],
            "financial_data": [],
            "persons": data.get("persons", []),
            "organizations": data.get("organizations", []),
            "money_amounts": [],
            "dates": data.get("dates", [])
        }

        if "texts" in data:
            info["texts"] = data["texts"][:50] if isinstance(data["texts"], list) else [str(data["texts"])][:50]
        elif "content" in data:
            info["texts"] = [str(data["content"])]

        if "tables" in data:
            for table in data["tables"][:20]:
                if isinstance(table, dict):
                    info["tables"].append(table)
                elif isinstance(table, list):
                    info["tables"].append({"headers": table[0] if table else [], "rows": table[1:] if len(table) > 1 else []})

        if "financial_data" in data:
            info["financial_data"] = data["financial_data"][:100] if isinstance(data["financial_data"], list) else []

        money_pattern = re.compile(r"(\d+(?:\.\d+)?)\s*(万|亿|元|千元|万元|亿美元|亿日元)")
        for text in info["texts"]:
            matches = money_pattern.findall(str(text))
            for amount, unit in matches:
                info["money_amounts"].append({"amount": amount, "unit": unit})

        return info

    def _generate_degraded_response(self, data: Dict[str, Any], error_message: str) -> Dict[str, Any]:
        """生成降级响应"""
        return {
            "success": False,
            "error": error_message,
            "data_type": "direct_analysis",
            "summary": {
                "total_issues": 0,
                "critical_count": 0,
                "important_count": 0,
                "general_count": 0,
                "categories": {}
            },
            "issues": [{
                "name": "AI分析服务暂不可用",
                "description": error_message,
                "severity": "一般",
                "amount": "",
                "category": "服务状态",
                "regulation_basis": [],
                "handling_basis": [],
                "legal_analysis": "建议在AI服务恢复后重新进行分析，或联系管理员检查LLM服务状态。",
                "evidence_links": [],
                "is_fallback": True
            }],
            "suggestions": [
                "AI分析服务当前不可用，请稍后重试",
                "如问题持续存在，请联系系统管理员",
                "您可以尝试上传文档进行完整分析"
            ],
            "degradation_mode": degradation_manager.degradation_level.value
        }

    def get_assistance(self, query: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """根据查询和上下文提供AI辅助

        Args:
            query: 用户查询/问题
            context: 包含项目信息、审计目标等上下文字典

        Returns:
            包含AI辅助结果的字典
        """
        logger.info(f"获取AI辅助: query={query[:50]}...")

        try:
            context = context or {}

            project_name = context.get("project_name", "未知项目")
            audit_target = context.get("audit_target", "未知对象")
            audit_period = context.get("audit_period", "未知期间")
            audit_type = context.get("audit_type", "general")
            existing_issues = context.get("existing_issues", [])

            prompt = f"""你是一名经验丰富的审计专家。请回答以下审计相关问题。

## 项目信息
- 审计项目：{project_name}
- 审计对象：{audit_target}
- 审计期间：{audit_period}
- 审计类型：{audit_type}

## 用户问题
{query}

## 相关上下文
"""

            if existing_issues:
                prompt += f"\n已发现的问题:\n"
                for issue in existing_issues[:10]:
                    prompt += f"- {issue.get('name', '')}: {issue.get('description', '')}\n"

            if context.get("extracted_info"):
                prompt += f"\n审计资料摘要:\n{str(context['extracted_info'])[:2000]}\n"

            prompt += """
## 回答要求
1. 回答要专业、准确、符合审计实务
2. 如需要，可以提出进一步核实建议
3. 如涉及法规依据，应指明相关法规
4. 回答应简洁明了，便于理解
"""

            response = self._call_llm_with_fallback(prompt)

            return {
                "success": True,
                "query": query,
                "response": response,
                "project_name": project_name,
                "audit_target": audit_target,
                "degradation_mode": degradation_manager.degradation_level.value
            }

        except CircuitBreakerOpenError as e:
            logger.warning(f"LLM服务熔断器开启: {str(e)}")
            return self._generate_degraded_assistance_response(query, "LLM服务暂时不可用，请稍后重试")
        except Exception as e:
            logger.error(f"获取AI辅助失败: {str(e)}")
            return self._generate_degraded_assistance_response(query, f"处理失败: {str(e)}")

    def _call_llm_with_fallback(self, prompt: str, max_tokens: int = 2000) -> str:
        """调用LLM服务，带降级策略"""
        try:
            result = degradation_manager.execute_with_fallback(
                "llm_service",
                self._direct_llm_call,
                prompt,
                max_tokens
            )
            return result if result else self._default_assistance_response()
        except CircuitBreakerOpenError:
            logger.warning("LLM service circuit breaker is open")
            return self._default_assistance_response()
        except Exception as e:
            logger.error(f"LLM调用失败: {str(e)}")
            return self._default_assistance_response()

    def _direct_llm_call(self, prompt: str, max_tokens: int = 2000) -> str:
        """直接调用LLM服务"""
        result = None
        for model in self.model_priority:
            try:
                result = llm_manager.generate(
                    model=model,
                    prompt=prompt,
                    temperature=0.3,
                    max_tokens=max_tokens
                )
                if result and result.strip():
                    return result
            except Exception as e:
                logger.warning(f"模型 {model} 调用失败: {str(e)}")
                continue
        return result if result else ""

    def _default_assistance_response(self) -> str:
        """默认辅助响应"""
        return """您好，AI辅助服务当前暂时不可用。请稍后重试。

如需紧急帮助，建议您：
1. 查阅相关审计法规和制度文件
2. 联系有经验的审计人员
3. 尝试提供更详细的上下文信息

如有其他问题，欢迎随时咨询。"""

    def _generate_degraded_assistance_response(self, query: str, error_message: str) -> Dict[str, Any]:
        """生成降级的辅助响应"""
        return {
            "success": False,
            "query": query,
            "response": f"{error_message}\n\n建议您稍后重试，或联系系统管理员检查AI服务状态。",
            "degradation_mode": degradation_manager.degradation_level.value
        }

    def generate_content(self, prompt: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """根据提示生成审计内容

        Args:
            prompt: 内容生成提示
            context: 包含项目信息、审计数据等上下文字典

        Returns:
            包含生成内容的字典
        """
        logger.info(f"生成审计内容: prompt={prompt[:50]}...")

        try:
            context = context or {}

            project_name = context.get("project_name", "未知项目")
            audit_target = context.get("audit_target", "未知对象")
            audit_period = context.get("audit_period", "未知期间")
            content_type = context.get("content_type", "general")

            content_prompt = self._build_content_generation_prompt(
                prompt, project_name, audit_target, audit_period, content_type, context
            )

            generated_content = self._call_llm_with_fallback(content_prompt, max_tokens=3000)

            return {
                "success": True,
                "prompt": prompt,
                "generated_content": generated_content,
                "content_type": content_type,
                "project_name": project_name,
                "degradation_mode": degradation_manager.degradation_level.value
            }

        except CircuitBreakerOpenError as e:
            logger.warning(f"LLM服务熔断器开启: {str(e)}")
            return self._generate_degraded_content_response(prompt, "内容生成服务暂时不可用，请稍后重试")
        except Exception as e:
            logger.error(f"生成审计内容失败: {str(e)}")
            return self._generate_degraded_content_response(prompt, f"内容生成失败: {str(e)}")

    def _build_content_generation_prompt(
        self,
        prompt: str,
        project_name: str,
        audit_target: str,
        audit_period: str,
        content_type: str,
        context: Dict[str, Any]
    ) -> str:
        """构建内容生成提示"""
        type_specific_instructions = {
            "report": "请生成一份规范的审计报告段落，包含：背景介绍、主要发现、问题描述、整改建议。",
            "finding": "请生成审计发现描述，包含：问题事实、涉及金额、法规依据、处理建议。",
            "suggestion": "请生成审计整改建议，包含：整改措施、责任部门、整改时限、预期效果。",
            "summary": "请生成审计工作总结，包含：工作概述、主要成果、存在问题、后续计划。",
            "general": "请根据提示生成专业的审计相关内容。"
        }

        instruction = type_specific_instructions.get(content_type, type_specific_instructions["general"])

        full_prompt = f"""你是一名专业的审计文书撰写专家。请根据以下要求生成审计内容。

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
1. 语言要正式、专业、规范
2. 内容要客观、准确、完整
3. 格式要清晰、层次分明
4. 符合审计文书规范要求
"""

        if context.get("issues"):
            full_prompt += f"\n\n## 相关审计发现\n"
            for issue in context["issues"][:5]:
                full_prompt += f"- {issue.get('name', '')}: {issue.get('description', '')}\n"

        if context.get("extracted_info"):
            full_prompt += f"\n## 参考资料\n{str(context['extracted_info'])[:1500]}\n"

        return full_prompt

    def _generate_degraded_content_response(self, prompt: str, error_message: str) -> Dict[str, Any]:
        """生成降级的内容响应"""
        return {
            "success": False,
            "prompt": prompt,
            "generated_content": f"【提示】{error_message}\n\n建议稍后重试，或联系系统管理员检查AI服务状态。",
            "content_type": "degraded",
            "degradation_mode": degradation_manager.degradation_level.value
        }

    def chat(self, query: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """自然语言对话接口

        Args:
            query: 用户查询/问题
            context: 包含项目信息、审计数据等上下文字典

        Returns:
            包含对话响应的字典
        """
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
                "issues": context.get("issues", [])
            }

            result = audit_document_chat.chat(
                session_id=session_id,
                message=query,
                document_type=document_type,
                context=project_info
            )

            return {
                "success": True,
                "session_id": session_id,
                "response": result.get("response", ""),
                "document_type": result.get("document_type"),
                "timestamp": result.get("timestamp"),
                "degradation_mode": degradation_manager.degradation_level.value
            }

        except CircuitBreakerOpenError as e:
            logger.warning(f"对话服务熔断器开启: {str(e)}")
            return {
                "success": False,
                "error": "AI对话服务暂时不可用，请稍后重试",
                "degradation_mode": degradation_manager.degradation_level.value
            }
        except Exception as e:
            logger.error(f"AI对话失败: {str(e)}")
            return {
                "success": False,
                "error": f"对话处理失败: {str(e)}",
                "degradation_mode": degradation_manager.degradation_level.value
            }

    def get_suggestions(self, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """获取AI建议接口

        根据当前审计数据生成建议

        Args:
            context: 包含审计项目信息和问题的上下文字典

        Returns:
            包含建议列表的字典
        """
        logger.info("获取AI审计建议")

        try:
            context = context or {}
            issues = context.get("issues", [])
            project_name = context.get("project_name", "未知项目")
            audit_target = context.get("audit_target", "未知对象")
            audit_period = context.get("audit_period", "未知期间")

            if not issues:
                return {
                    "success": True,
                    "suggestions": ["当前暂无审计问题，建议继续加强内部控制。"],
                    "project_name": project_name,
                    "count": 0
                }

            suggestions = self._generate_suggestions(issues)

            return {
                "success": True,
                "suggestions": suggestions,
                "count": len(suggestions),
                "project_name": project_name,
                "audit_target": audit_target,
                "audit_period": audit_period,
                "degradation_mode": degradation_manager.degradation_level.value
            }

        except CircuitBreakerOpenError as e:
            logger.warning(f"建议服务熔断器开启: {str(e)}")
            return {
                "success": False,
                "error": "AI建议服务暂时不可用，请稍后重试",
                "suggestions": self._default_suggestions([]),
                "degradation_mode": degradation_manager.degradation_level.value
            }
        except Exception as e:
            logger.error(f"获取AI建议失败: {str(e)}")
            return {
                "success": False,
                "error": f"建议生成失败: {str(e)}",
                "suggestions": self._default_suggestions([]),
                "degradation_mode": degradation_manager.degradation_level.value
            }

    def list_models(self) -> Dict[str, Any]:
        """获取模型状态接口

        调用llm_manager.list_models()获取可用模型

        Returns:
            包含模型列表和默认模型的字典
        """
        logger.info("获取AI模型列表")

        try:
            models = llm_manager.list_models()
            default_model = os.environ.get("DEFAULT_LLM_MODEL", "")

            return {
                "success": True,
                "models": models,
                "count": len(models),
                "default_model": default_model,
                "degradation_mode": degradation_manager.degradation_level.value
            }

        except Exception as e:
            logger.error(f"获取模型列表失败: {str(e)}")
            return {
                "success": False,
                "error": f"获取模型列表失败: {str(e)}",
                "models": [],
                "count": 0,
                "default_model": ""
            }


# 创建全局实例
enhanced_audit_ai_assistant = EnhancedAuditAIAssistant()

# 保持原有实例的兼容性
audit_ai_assistant = EnhancedAuditAIAssistant(enable_resume=False)
