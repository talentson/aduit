"""
双模型任务路由器

当评估结果建议双模型共存时，根据任务类型智能路由到基础模型或微调模型。

使用方式:
    from app.ai.task_router import task_router
    model = task_router.get_model_for_task("issue_analysis")
"""

from typing import Dict, Optional
from app.core.logger import logger


TASK_MODEL_MAPPING: Dict[str, str] = {
    "issue_analysis": "finetuned",
    "regulation_match": "finetuned",
    "report_generation": "finetuned",
    "evidence_extract": "finetuned",
    "risk_assessment": "finetuned",
    "audit_ner": "finetuned",
    "audit_entity_classification": "finetuned",
    "legal_recommendation": "finetuned",
    "audit_legal_question": "finetuned",
    "document_chat": "base",
    "document_summarize": "base",
    "general_question": "base",
    "audit_case_analysis": "base",
    "audit_doc_generation": "base",
    "relation_classification": "finetuned",
    "phrase_classification": "finetuned",
    "definition_of_audit_entity": "finetuned",
    "audit_issue_summary": "finetuned",
    "audit_other_question": "base",
}


class TaskRouter:

    def __init__(
        self,
        base_model: str = "qwen2.5:3b",
        finetuned_model: str = "audit-qwen-3b-finetuned",
    ):
        self.base_model = base_model
        self.finetuned_model = finetuned_model
        self.use_dual = False
        self.mapping = TASK_MODEL_MAPPING.copy()

    def enable_dual_model(self, enabled: bool = True):
        self.use_dual = enabled
        logger.info(f"双模型路由: {'启用' if enabled else '关闭'}")

    def update_routing(self, task_name: str, model_preference: str):
        if model_preference in ("base", "finetuned"):
            self.mapping[task_name] = model_preference
            logger.info(f"路由更新: {task_name} -> {model_preference}")

    def get_model_for_task(self, task_name: str) -> str:
        if not self.use_dual:
            from app.core.settings import settings
            if settings.USE_FINETUNED_MODEL:
                return self.finetuned_model
            return self.base_model

        preference = self.mapping.get(task_name, "base")
        if preference == "finetuned":
            return self.finetuned_model
        return self.base_model

    def get_default_model(self) -> str:
        return self.get_model_for_task("general_question")

    def get_routing_summary(self) -> Dict[str, int]:
        base_count = sum(
            1 for v in self.mapping.values() if v == "base"
        )
        ft_count = sum(
            1 for v in self.mapping.values() if v == "finetuned"
        )
        return {
            "total_tasks": len(self.mapping),
            "base_model_tasks": base_count,
            "finetuned_model_tasks": ft_count,
            "base_model_name": self.base_model,
            "finetuned_model_name": self.finetuned_model,
        }


task_router = TaskRouter()