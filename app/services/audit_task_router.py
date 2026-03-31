"""审计任务路由器，根据任务类型智能选择LLM模型"""

from typing import List, Dict, Any, Optional
from enum import Enum

from app.core.logger import logger


class AuditTaskType(str, Enum):
    """审计任务类型（基于AuditWen三层架构）"""
    SENTENCE_NER = "sentence_ner"
    SENTENCE_RELATION = "sentence_relation"
    SENTENCE_PHRASE = "sentence_phrase"
    PARAGRAPH_QA = "paragraph_qa"
    PARAGRAPH_LEGAL = "paragraph_legal"
    PARAGRAPH_ISSUE = "paragraph_issue"
    DOCUMENT_RISK = "document_risk"
    DOCUMENT_REPORT = "document_report"
    GENERAL = "general"


TASK_MODEL_MAPPING = {
    AuditTaskType.SENTENCE_NER: "auditwen",
    AuditTaskType.SENTENCE_RELATION: "auditwen",
    AuditTaskType.SENTENCE_PHRASE: "auditwen",
    AuditTaskType.PARAGRAPH_QA: "auditwen",
    AuditTaskType.PARAGRAPH_LEGAL: "auditwen",
    AuditTaskType.PARAGRAPH_ISSUE: "auditwen",
    AuditTaskType.DOCUMENT_RISK: "auditwen",
    AuditTaskType.DOCUMENT_REPORT: "auditwen",
    AuditTaskType.GENERAL: "qwen",
}

AUDIT_KEYWORDS = {
    AuditTaskType.SENTENCE_NER: ["实体", "识别", "抽取", "NER", "命名实体"],
    AuditTaskType.SENTENCE_RELATION: ["关系", "关联", "relation"],
    AuditTaskType.SENTENCE_PHRASE: ["分类", "短语", "classify"],
    AuditTaskType.PARAGRAPH_QA: ["什么是", "如何", "为什么", "怎么"],
    AuditTaskType.PARAGRAPH_LEGAL: ["法规", "法律", "条例", "规定", "条款", "处罚"],
    AuditTaskType.PARAGRAPH_ISSUE: ["问题", "风险", "违规", "审计发现"],
    AuditTaskType.DOCUMENT_RISK: ["风险分析", "风险评估", "风险点"],
    AuditTaskType.DOCUMENT_REPORT: ["报告", "生成", "撰写", "编制"],
}


class AuditTaskRouter:
    """审计任务路由器"""

    def __init__(self, llm_service):
        self.llm_service = llm_service

    def detect_task_type(self, messages: List[Dict[str, str]]) -> AuditTaskType:
        """检测任务类型"""
        if not messages:
            return AuditTaskType.GENERAL

        last_message = messages[-1].get("content", "").lower()

        scores = {task_type: 0 for task_type in AuditTaskType}

        for task_type, keywords in AUDIT_KEYWORDS.items():
            for keyword in keywords:
                if keyword.lower() in last_message:
                    scores[task_type] += 1

        best_task = max(scores, key=scores.get)

        if scores[best_task] > 0:
            return best_task

        return AuditTaskType.GENERAL

    def select_model(self, task_type: AuditTaskType) -> str:
        """根据任务类型选择模型"""
        selected = TASK_MODEL_MAPPING.get(task_type, "qwen")
        logger.info(f"任务类型: {task_type}, 选择模型: {selected}")
        return selected

    def chat(
        self,
        messages: List[Dict[str, str]],
        task_type: Optional[AuditTaskType] = None,
        provider: Optional[str] = None,
        **kwargs
    ) -> str:
        """智能路由对话请求"""
        if provider:
            selected_provider = provider
        elif task_type:
            selected_provider = self.select_model(task_type)
        else:
            detected_type = self.detect_task_type(messages)
            selected_provider = self.select_model(detected_type)

        try:
            return self.llm_service.chat(messages, provider=selected_provider, **kwargs)
        except Exception as e:
            logger.warning(f"模型 {selected_provider} 调用失败: {e}，尝试降级")
            fallback = "qwen" if selected_provider != "qwen" else "auditwen"
            return self.llm_service.chat(messages, provider=fallback, **kwargs)

    def stream_chat(
        self,
        messages: List[Dict[str, str]],
        task_type: Optional[AuditTaskType] = None,
        provider: Optional[str] = None,
        **kwargs
    ) -> str:
        """智能路由流式对话请求"""
        if provider:
            selected_provider = provider
        elif task_type:
            selected_provider = self.select_model(task_type)
        else:
            detected_type = self.detect_task_type(messages)
            selected_provider = self.select_model(detected_type)

        try:
            return self.llm_service.stream_chat(messages, provider=selected_provider, **kwargs)
        except Exception as e:
            logger.warning(f"模型 {selected_provider} 流式调用失败: {e}，尝试降级")
            fallback = "qwen" if selected_provider != "qwen" else "auditwen"
            return self.llm_service.stream_chat(messages, provider=fallback, **kwargs)


def create_audit_task_router(llm_service) -> AuditTaskRouter:
    """创建审计任务路由器实例"""
    return AuditTaskRouter(llm_service)
