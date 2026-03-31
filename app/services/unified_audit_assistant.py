"""
统一审计助手服务
整合审计训练大模型、个人知识库和AuditWen，提供无缝的用户体验
"""

import json
import time
import hashlib
import threading
from typing import Any, Dict, List, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime
import asyncio

from app.core.logger import logger
from app.services.llm_service import llm_manager
from app.services.enhanced_audit_analyzer import get_enhanced_analyzer
from app.services.knowledge_import_export import get_import_export_manager
from app.services.knowledge_graph import get_knowledge_graph_service
from app.services.training_data_processor import get_training_pipeline
from app.services.prompt_engineering import get_prompt_engine


class TaskType(str, Enum):
    """任务类型"""
    AUDIT_ANALYSIS = "audit_analysis"
    KNOWLEDGE_QUERY = "knowledge_query"
    REPORT_GENERATION = "report_generation"
    QUESTION_ANSWERING = "question_answering"
    TRAINING_DATA = "training_data"
    GRAPH_QUERY = "graph_query"
    DOCUMENT_IMPORT = "document_import"
    CUSTOM = "custom"


class Intent(str, Enum):
    """用户意图"""
    ANALYZE_AUDIT = "analyze_audit"
    QUERY_KNOWLEDGE = "query_knowledge"
    GENERATE_REPORT = "generate_report"
    ASK_QUESTION = "ask_question"
    IMPORT_DOCUMENT = "import_document"
    BUILD_GRAPH = "build_graph"
    MANAGE_TRAINING = "manage_training"
    UNKNOWN = "unknown"


@dataclass
class UserSession:
    """用户会话"""
    session_id: str
    user_id: str = "default"
    context: Dict[str, Any] = field(default_factory=dict)
    history: List[Dict[str, Any]] = field(default_factory=list)
    preferences: Dict[str, Any] = field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""

    def add_interaction(self, user_input: str, system_response: Dict[str, Any]):
        """添加交互记录"""
        self.history.append({
            "timestamp": datetime.now().isoformat(),
            "user_input": user_input,
            "system_response": system_response
        })
        self.updated_at = datetime.now().isoformat()


@dataclass
class AuditResult:
    """审计结果"""
    task_type: TaskType
    success: bool
    data: Any = None
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    processing_time: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_type": self.task_type.value,
            "success": self.success,
            "data": self.data,
            "errors": self.errors,
            "warnings": self.warnings,
            "metadata": self.metadata,
            "processing_time": self.processing_time
        }


class IntentRecognizer:
    """意图识别器"""

    AUDIT_KEYWORDS = ["审计", "违规", "问题", "风险", "资金", "财务", "预算"]
    KNOWLEDGE_KEYWORDS = ["知识库", "检索", "查询", "查找", "搜索"]
    REPORT_KEYWORDS = ["报告", "生成报告", "编制", "撰写"]
    QUESTION_KEYWORDS = ["为什么", "如何", "怎么办", "是什么", "请问"]
    IMPORT_KEYWORDS = ["导入", "上传", "批量导入", "导入文件"]
    GRAPH_KEYWORDS = ["图谱", "关系", "实体", "关联"]

    def recognize(self, user_input: str) -> Intent:
        """识别用户意图"""
        input_lower = user_input.lower()

        if any(kw in input_lower for kw in self.AUDIT_KEYWORDS):
            if "分析" in user_input or "审计" in user_input:
                return Intent.ANALYZE_AUDIT
            return Intent.QUERY_KNOWLEDGE

        if any(kw in user_input for kw in self.REPORT_KEYWORDS):
            return Intent.GENERATE_REPORT

        if any(kw in user_input for kw in self.QUESTION_KEYWORDS):
            return Intent.ASK_QUESTION

        if any(kw in user_input for kw in self.IMPORT_KEYWORDS):
            return Intent.IMPORT_DOCUMENT

        if any(kw in user_input for kw in self.GRAPH_KEYWORDS):
            return Intent.BUILD_GRAPH

        return Intent.UNKNOWN

    def extract_parameters(self, user_input: str, intent: Intent) -> Dict[str, Any]:
        """提取参数"""
        params = {}

        import re
        amounts = re.findall(r'(\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:万|亿|元)', user_input)
        if amounts:
            params["amounts"] = amounts

        dates = re.findall(r'(\d{4})\s*年', user_input)
        if dates:
            params["years"] = dates

        if "严重" in user_input or "重大" in user_input:
            params["severity_filter"] = ["重大", "重要"]

        return params


class UnifiedAuditAssistant:
    """统一审计助手"""

    def __init__(self):
        self.llm = llm_manager
        self.analyzer = get_enhanced_analyzer()
        self.knowledge_manager = get_import_export_manager()
        self.graph_service = get_knowledge_graph_service()
        self.training_pipeline = get_training_pipeline()
        self.prompt_engine = get_prompt_engine()
        self.intent_recognizer = IntentRecognizer()

        self.sessions: Dict[str, UserSession] = {}
        self._lock = threading.Lock()

        logger.info("统一审计助手初始化完成")

    def _get_or_create_session(self, session_id: str, user_id: str = "default") -> UserSession:
        """获取或创建会话"""
        with self._lock:
            if session_id not in self.sessions:
                self.sessions[session_id] = UserSession(
                    session_id=session_id,
                    user_id=user_id,
                    created_at=datetime.now().isoformat(),
                    updated_at=datetime.now().isoformat()
                )
            return self.sessions[session_id]

    def process(
        self,
        user_input: str,
        session_id: str = "default",
        user_id: str = "default",
        context: Optional[Dict[str, Any]] = None,
        model_name: Optional[str] = None
    ) -> AuditResult:
        """
        处理用户输入

        Args:
            user_input: 用户输入
            session_id: 会话ID
            user_id: 用户ID
            context: 额外上下文
            model_name: 指定模型

        Returns:
            AuditResult: 处理结果
        """
        start_time = time.time()
        session = self._get_or_create_session(session_id, user_id)

        if context:
            session.context.update(context)

        try:
            intent = self.intent_recognizer.recognize(user_input)
            params = self.intent_recognizer.extract_parameters(user_input, intent)

            logger.info(f"识别到意图: {intent.value}, 参数: {params}")

            if intent == Intent.ANALYZE_AUDIT:
                result = self._handle_audit_analysis(user_input, session, params, model_name)
            elif intent == Intent.GENERATE_REPORT:
                result = self._handle_report_generation(user_input, session, params, model_name)
            elif intent == Intent.QUERY_KNOWLEDGE:
                result = self._handle_knowledge_query(user_input, session, params)
            elif intent == Intent.ASK_QUESTION:
                result = self._handle_question(user_input, session, params, model_name)
            elif intent == Intent.IMPORT_DOCUMENT:
                result = self._handle_document_import(user_input, session, params)
            elif intent == Intent.BUILD_GRAPH:
                result = self._handle_graph_build(user_input, session, params)
            else:
                result = self._handle_general_query(user_input, session, model_name)

            result.processing_time = time.time() - start_time

            session.add_interaction(user_input, result.to_dict())

            return result

        except Exception as e:
            logger.error(f"处理用户输入失败: {e}")
            return AuditResult(
                task_type=TaskType.CUSTOM,
                success=False,
                errors=[str(e)],
                processing_time=time.time() - start_time
            )

    def _handle_audit_analysis(
        self,
        user_input: str,
        session: UserSession,
        params: Dict[str, Any],
        model_name: Optional[str]
    ) -> AuditResult:
        """处理审计分析"""
        document_text = session.context.get("document_text", user_input)

        analysis_result = self.analyzer.analyze(
            document_text=document_text,
            project_name=session.context.get("project_name", ""),
            audit_target=session.context.get("audit_target", ""),
            audit_period=session.context.get("audit_period", "")
        )

        llm_analysis = None
        if model_name or session.preferences.get("enable_llm"):
            try:
                llm_analysis = self.analyzer.get_llm_analysis(
                    analysis_result,
                    self.llm
                )
            except Exception as e:
                logger.warning(f"LLM分析失败: {e}")

        return AuditResult(
            task_type=TaskType.AUDIT_ANALYSIS,
            success=True,
            data={
                "statistics": analysis_result.get("statistics", {}),
                "matched_issues": analysis_result.get("matched_issues", [])[:10],
                "extracted_keywords": analysis_result.get("extracted_keywords", []),
                "llm_analysis": llm_analysis
            },
            metadata={"intent": Intent.ANALYZE_AUDIT.value}
        )

    def _handle_report_generation(
        self,
        user_input: str,
        session: UserSession,
        params: Dict[str, Any],
        model_name: Optional[str]
    ) -> AuditResult:
        """处理报告生成"""
        document_text = session.context.get("document_text", user_input)

        analysis_result = self.analyzer.analyze(document_text)

        llm_analysis = ""
        if model_name:
            try:
                llm_analysis = self.analyzer.get_llm_analysis(analysis_result, self.llm)
            except Exception as e:
                logger.warning(f"报告生成LLM失败: {e}")

        report = self.analyzer.generate_full_report(analysis_result, llm_analysis)

        return AuditResult(
            task_type=TaskType.REPORT_GENERATION,
            success=True,
            data={"report": report},
            metadata={"intent": Intent.GENERATE_REPORT.value}
        )

    def _handle_knowledge_query(
        self,
        user_input: str,
        session: UserSession,
        params: Dict[str, Any]
    ) -> AuditResult:
        """处理知识查询"""
        query = user_input.replace("查询", "").replace("搜索", "").replace("查找", "").strip()

        knowledge_results = self.knowledge_manager.search_knowledge(
            query=query,
            top_k=10
        )

        return AuditResult(
            task_type=TaskType.KNOWLEDGE_QUERY,
            success=True,
            data={"results": knowledge_results},
            metadata={"query": query}
        )

    def _handle_question(
        self,
        user_input: str,
        session: UserSession,
        params: Dict[str, Any],
        model_name: Optional[str]
    ) -> AuditResult:
        """处理问答"""
        model = model_name or session.preferences.get("default_model", "ollama-qwen3-8b")

        prompt = self.prompt_engine.render_prompt(
            "tpl_knowledge_qa_v1" if "tpl_knowledge_qa_v1" in [t.id for t in self.prompt_engine.library.templates.values()] else "tpl_audit_analysis_v1",
            {
                "question": user_input,
                "context": session.context.get("document_text", "")[:2000]
            }
        )

        try:
            response = self.llm.generate(
                model,
                prompt,
                temperature=0.7,
                max_tokens=1500
            )
        except Exception as e:
            response = f"AI服务暂时不可用: {str(e)}"
            logger.error(f"问答处理失败: {e}")

        return AuditResult(
            task_type=TaskType.QUESTION_ANSWERING,
            success=True,
            data={"answer": response},
            metadata={"question": user_input, "model": model}
        )

    def _handle_document_import(
        self,
        user_input: str,
        session: UserSession,
        params: Dict[str, Any]
    ) -> AuditResult:
        """处理文档导入"""
        file_paths = session.context.get("file_paths", [])

        if not file_paths:
            return AuditResult(
                task_type=TaskType.DOCUMENT_IMPORT,
                success=False,
                errors=["未提供文件路径"]
            )

        session_obj = self.knowledge_manager.create_import_session(file_paths)

        return AuditResult(
            task_type=TaskType.DOCUMENT_IMPORT,
            success=True,
            data={
                "session_id": session_obj.session_id,
                "total_files": session_obj.total_files
            },
            metadata={"intent": Intent.IMPORT_DOCUMENT.value}
        )

    def _handle_graph_build(
        self,
        user_input: str,
        session: UserSession,
        params: Dict[str, Any]
    ) -> AuditResult:
        """处理图谱构建"""
        documents = session.context.get("documents", [])

        if not documents:
            documents = [{"content": session.context.get("document_text", user_input)}]

        result = self.graph_service.build_graph_from_documents(documents)

        return AuditResult(
            task_type=TaskType.GRAPH_QUERY,
            success=result.get("success", False),
            data=result.get("statistics", {}),
            metadata={"intent": Intent.BUILD_GRAPH.value, "entities": len(result.get("graph", {}).get("entities", {}))}
        )

    def _handle_general_query(
        self,
        user_input: str,
        session: UserSession,
        model_name: Optional[str]
    ) -> AuditResult:
        """处理通用查询"""
        model = model_name or session.preferences.get("default_model", "ollama-qwen3-8b")

        prompt = f"""你是一个专业的审计AI助手。用户的问题是：{user_input}

请根据审计专业知识，提供专业、准确的回答。"""

        try:
            response = self.llm.generate(model, prompt, temperature=0.7, max_tokens=1500)
        except Exception as e:
            response = f"AI服务暂时不可用: {str(e)}"
            logger.error(f"通用查询失败: {e}")

        return AuditResult(
            task_type=TaskType.CUSTOM,
            success=True,
            data={"response": response},
            metadata={"model": model}
        )

    def set_session_preference(
        self,
        session_id: str,
        key: str,
        value: Any
    ):
        """设置会话偏好"""
        session = self._get_or_create_session(session_id)
        session.preferences[key] = value

    def get_session_context(self, session_id: str) -> Optional[Dict[str, Any]]:
        """获取会话上下文"""
        session = self.sessions.get(session_id)
        return session.context if session else None

    def clear_session(self, session_id: str):
        """清除会话"""
        with self._lock:
            if session_id in self.sessions:
                del self.sessions[session_id]

    def get_session_history(self, session_id: str) -> List[Dict[str, Any]]:
        """获取会话历史"""
        session = self.sessions.get(session_id)
        return session.history if session else []


class AuditWorkflowOrchestrator:
    """审计工作流编排器"""

    def __init__(self, assistant: UnifiedAuditAssistant):
        self.assistant = assistant

    def run_audit_pipeline(
        self,
        documents: List[str],
        steps: List[str] = None
    ) -> Dict[str, Any]:
        """
        运行审计流水线

        Args:
            documents: 文档路径列表
            steps: 执行的步骤列表

        Returns:
            流水线执行结果
        """
        steps = steps or ["import", "analyze", "graph", "report"]

        results = {}
        session_id = hashlib.md5(str(time.time()).encode()).hexdigest()[:12]

        if "import" in steps:
            import_result = self.assistant.process(
                "导入文档",
                session_id=session_id,
                context={"file_paths": documents}
            )
            results["import"] = import_result.to_dict()

        if "analyze" in steps:
            for doc in documents[:3]:
                analyze_result = self.assistant.process(
                    f"分析审计文档: {doc}",
                    session_id=session_id,
                    context={"document_text": open(doc, 'r', errors='ignore').read()[:5000] if isinstance(doc, str) and os.path.exists(doc) else doc}
                )
                results["analyze"] = analyze_result.to_dict()

        if "graph" in steps:
            graph_result = self.assistant.process(
                "构建知识图谱",
                session_id=session_id
            )
            results["graph"] = graph_result.to_dict()

        if "report" in steps:
            report_result = self.assistant.process(
                "生成审计报告",
                session_id=session_id
            )
            results["report"] = report_result.to_dict()

        return results

    def run_feedback_loop(
        self,
        issue_id: str,
        feedback: str,
        model_name: str = "ollama-qwen3-8b"
    ) -> Dict[str, Any]:
        """
        运行反馈循环，优化系统

        Args:
            issue_id: 问题ID
            feedback: 用户反馈
            model_name: 模型名称

        Returns:
            优化结果
        """
        evaluation = {
            "issue_id": issue_id,
            "feedback": feedback,
            "timestamp": datetime.now().isoformat()
        }

        if "正确" in feedback or "准确" in feedback:
            evaluation["quality"] = "good"
        elif "错误" in feedback or "不准" in feedback:
            evaluation["quality"] = "poor"

        return {
            "feedback_recorded": True,
            "evaluation": evaluation,
            "auto_optimization": self._suggest_optimization(evaluation)
        }

    def _suggest_optimization(self, evaluation: Dict) -> Dict[str, Any]:
        """建议优化"""
        suggestions = []

        if evaluation.get("quality") == "poor":
            suggestions.append("建议调整提示词模板")
            suggestions.append("考虑更换基础模型")

        return {"suggestions": suggestions}


import os


_unified_assistant: Optional[UnifiedAuditAssistant] = None


def get_unified_assistant() -> UnifiedAuditAssistant:
    """获取统一审计助手单例"""
    global _unified_assistant
    if _unified_assistant is None:
        _unified_assistant = UnifiedAuditAssistant()
    return _unified_assistant
