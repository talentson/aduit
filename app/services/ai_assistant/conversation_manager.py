"""
对话生命周期管理逻辑
会话创建/恢复、分析流程编排、降级初始化、会话管理
"""

import time
import uuid
from typing import Any, Dict, List, Optional

from app.services.legacy_audit import OptimizedAuditAnalyzer
from app.core.logger import logger
from app.services.ai_assistant.constants import ISSUE_CATEGORIES, MODEL_PRIORITY
from app.services.analysis_session import (
    AnalysisSession,
    AnalysisStep,
    StepStatus,
    session_persistence,
)
from app.services.document_parser import create_parser
from app.services.error_handler import (
    CircuitBreakerOpenError,
    ErrorType,
    ServiceStatus,
    classify_error,
    degradation_manager,
)
from app.services.audit_rules_database import audit_rules_database as rules_db


class ConversationManagerMixin:
    """对话生命周期管理 Mixin - 初始化、会话管理、分析流程编排"""

    ISSUE_CATEGORIES = ISSUE_CATEGORIES

    def __init__(self, enable_resume: bool = True):
        self.parser = create_parser(enable_ocr=True)
        self.analyzer = OptimizedAuditAnalyzer(max_workers=4)
        self.rules_db = rules_db
        self.enable_resume = enable_resume
        self.model_priority = list(MODEL_PRIORITY)

        self._init_degradation()

    def _init_degradation(self):
        """初始化降级管理器"""
        degradation_manager.update_service_status("llm_service", ServiceStatus.HEALTHY)
        degradation_manager.update_service_status("document_parser", ServiceStatus.HEALTHY)
        degradation_manager.update_service_status("rules_database", ServiceStatus.HEALTHY)

        degradation_manager.register_circuit_breaker("llm_service", failure_threshold=5, recovery_timeout=60.0)
        degradation_manager.register_circuit_breaker("document_parser", failure_threshold=3, recovery_timeout=30.0)

        degradation_manager.register_fallback("llm_service", self._fallback_ai_analysis)
        degradation_manager.register_fallback("document_parser", self._fallback_parse)

    def _fallback_parse(self, file_paths: List[str]) -> Dict[str, Any]:
        """文档解析降级处理"""
        logger.warning("Using fallback document parser")
        return {
            "documents": [{"content": "[文档解析失败，使用简化模式]", "file_path": fp} for fp in file_paths],
            "tables": [],
            "errors": [],
        }

    def _fallback_ai_analysis(
        self,
        extracted_info: Dict,
        matched_rules: List[Dict],
        project_name: str,
        audit_target: str,
        audit_period: str,
        audit_type: str,
    ) -> List[Dict[str, Any]]:
        """AI分析降级处理 - 使用规则匹配"""
        logger.warning("Using fallback AI analysis - rule based")

        fallback_issues = []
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
                "is_fallback": True,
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
                "is_fallback": True,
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

        session = self._get_or_create_session(
            session_id, project_name, audit_target, audit_period, audit_type, file_paths
        )

        try:
            result = self._execute_analysis(session)
            session.final_result = result
            session.overall_status = StepStatus.COMPLETED
            session.completed_at = time.time()
            session_persistence.save(session)
            degradation_manager.update_service_status("llm_service", ServiceStatus.HEALTHY)
            return result

        except Exception as e:
            error_type = classify_error(e)
            logger.error(f"分析文档失败: {str(e)}, 类型: {error_type.value}")

            if error_type == ErrorType.TRANSIENT:
                degradation_manager.update_service_status("llm_service", ServiceStatus.DEGRADED)
            else:
                degradation_manager.update_service_status("llm_service", ServiceStatus.FAILED)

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
                "suggestions": [],
            }

    def _get_or_create_session(
        self, session_id: str, project_name: str, audit_target: str,
        audit_period: str, audit_type: str, file_paths: List[str],
    ) -> AnalysisSession:
        if session_id and self.enable_resume:
            existing_session = session_persistence.load(session_id)
            if existing_session and existing_session.can_resume():
                logger.info(f"恢复会话: {session_id}")
                return existing_session

        new_session = AnalysisSession.create(
            project_id=str(uuid.uuid4()), project_name=project_name,
            audit_target=audit_target, audit_period=audit_period,
            audit_type=audit_type, file_paths=file_paths,
        )
        session_persistence.save(new_session)
        logger.info(f"创建新会话: {new_session.session_id}")
        return new_session

    def _execute_analysis(self, session: AnalysisSession) -> Dict[str, Any]:
        """执行分析流程（支持断点续传）"""
        step_order = [
            AnalysisStep.PARSING, AnalysisStep.EXTRACTING, AnalysisStep.MATCHING,
            AnalysisStep.ANALYZING, AnalysisStep.ENRICHING, AnalysisStep.GENERATING,
        ]

        start_step = session.get_resume_point()
        start_index = step_order.index(start_step) if start_step in step_order else 0

        parsing_result = session.step_results.get(AnalysisStep.PARSING.value)
        parsed_data = parsing_result.data.get("parsed_data") if parsing_result and parsing_result.data else None
        extracting_result = session.step_results.get(AnalysisStep.EXTRACTING.value)
        extracted_info = extracting_result.data.get("extracted_info") if extracting_result and extracting_result.data else None
        matching_result = session.step_results.get(AnalysisStep.MATCHING.value)
        matched_rules = matching_result.data.get("matched_rules") if matching_result and matching_result.data else None
        analyzing_result = session.step_results.get(AnalysisStep.ANALYZING.value)
        audit_issues = analyzing_result.data.get("issues") if analyzing_result and analyzing_result.data else None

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
                            session.audit_period, session.audit_type,
                        )
                    session.complete_step(step, {"issues": audit_issues})
                    session.total_issues = len(audit_issues)

                elif step == AnalysisStep.ENRICHING:
                    enriched_issues = self._enrich_issues_with_legal_basis(audit_issues)
                    session.complete_step(step, {"enriched_issues": enriched_issues})

                elif step == AnalysisStep.GENERATING:
                    suggestions = self._generate_suggestions(enriched_issues)
                    session.complete_step(step, {"suggestions": suggestions})
                    return self._build_final_result(session, enriched_issues, suggestions, matched_rules)

                session_persistence.save(session)

            except Exception as e:
                logger.error(f"步骤 {step.value} 执行失败: {str(e)}")
                session.fail_step(step, str(e))
                session_persistence.save(session)
                raise

        enriching_result = session.step_results.get(AnalysisStep.ENRICHING.value)
        enriched_issues = enriching_result.data.get("enriched_issues", []) if enriching_result and enriching_result.data else []
        generating_result = session.step_results.get(AnalysisStep.GENERATING.value)
        suggestions = generating_result.data.get("suggestions", []) if generating_result and generating_result.data else []

        return self._build_final_result(session, enriched_issues, suggestions, matched_rules)

    def _build_final_result(
        self, session: AnalysisSession, enriched_issues: List[Dict],
        suggestions: List[str], matched_rules: List[Dict],
    ) -> Dict[str, Any]:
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
                "categories": self._get_issue_categories(enriched_issues),
            },
            "issues": enriched_issues,
            "suggestions": suggestions,
            "extracted_info": (
                session.step_results.get(AnalysisStep.EXTRACTING.value).data.get("extracted_info", {})
                if session.step_results.get(AnalysisStep.EXTRACTING.value)
                and session.step_results.get(AnalysisStep.EXTRACTING.value).data
                else {}
            ),
            "matched_rules_count": len(matched_rules),
            "processing_time": session.completed_at - session.created_at if session.completed_at else 0,
            "degradation_mode": degradation_manager.degradation_level.value,
        }

    def get_session_status(self, session_id: str) -> Optional[Dict[str, Any]]:
        session = session_persistence.load(session_id)
        return session.to_dict() if session else None

    def list_sessions(self, project_id: str = None) -> List[Dict[str, Any]]:
        sessions = session_persistence.list_sessions(project_id)
        return [s.to_dict() for s in sessions]

    def delete_session(self, session_id: str) -> bool:
        session_persistence.delete(session_id)
        return True

    def analyze_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        logger.info("开始分析审计数据（无文件模式）")

        try:
            extracted_info = self._extract_info_from_data(data)
            matched_rules = self._match_rules(extracted_info)
            audit_issues = self._ai_analyze_issues_with_fallback(
                extracted_info, matched_rules,
                project_name=data.get("project_name", "未知项目"),
                audit_target=data.get("audit_target", "未知对象"),
                audit_period=data.get("audit_period", "未知期间"),
                audit_type=data.get("audit_type", "general"),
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
                    "categories": self._get_issue_categories(enriched_issues),
                },
                "issues": enriched_issues,
                "suggestions": suggestions,
                "extracted_info": extracted_info,
                "matched_rules_count": len(matched_rules),
                "degradation_mode": degradation_manager.degradation_level.value,
            }

        except CircuitBreakerOpenError as e:
            logger.warning(f"LLM服务熔断器开启: {str(e)}")
            return self._generate_degraded_response(data, "LLM服务暂时不可用，请稍后重试")
        except Exception as e:
            logger.error(f"分析审计数据失败: {str(e)}")
            return self._generate_degraded_response(data, f"分析失败: {str(e)}")

    def _generate_degraded_response(self, data: Dict[str, Any], error_message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": error_message,
            "data_type": "direct_analysis",
            "summary": {"total_issues": 0, "critical_count": 0, "important_count": 0, "general_count": 0, "categories": {}},
            "issues": [{
                "name": "AI分析服务暂不可用",
                "description": error_message,
                "severity": "一般", "amount": "", "category": "服务状态",
                "regulation_basis": [], "handling_basis": [],
                "legal_analysis": "建议在AI服务恢复后重新进行分析，或联系管理员检查LLM服务状态。",
                "evidence_links": [], "is_fallback": True,
            }],
            "suggestions": [
                "AI分析服务当前不可用，请稍后重试",
                "如问题持续存在，请联系系统管理员",
                "您可以尝试上传文档进行完整分析",
            ],
            "degradation_mode": degradation_manager.degradation_level.value,
        }
