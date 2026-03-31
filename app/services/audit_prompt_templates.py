"""审计指令模板服务，基于AuditWen三层任务架构"""

import json
from typing import Dict, Any, Optional, List
from pathlib import Path

from app.core.logger import logger
from app.services.audit_task_router import AuditTaskType


SENTENCE_LEVEL_TEMPLATES = {
    AuditTaskType.SENTENCE_NER: {
        "name": "审计命名实体识别",
        "prompt": "文本: {context}\n在上面的文本中，请完成命名实体识别任务，即识别代表审计疑点('audit_issue')、机构('ORG')、审计法律法规('audit_basis')三类实体类型的实体名称。答案应遵循格式: '实体名称, 实体类型'",
        "example": {
            "input": "通过对证券公司和国有企业审计，发现存在违规行为",
            "output": "证券公司, ORG\n国有企业, ORG\n违规行为, audit_issue"
        }
    },
    AuditTaskType.SENTENCE_RELATION: {
        "name": "审计实体关系分类",
        "prompt": "给定以下实体对和句子，请判断它们之间的关系。\n句子: {context}\n实体1: {entity1}\n实体2: {entity2}\n关系类别: {relation_categories}\n请从上述类别中选择最合适的关系。",
        "relation_categories": ["违规依据", "审计对象", "处罚依据", "整改措施", "关联方"]
    },
    AuditTaskType.SENTENCE_PHRASE: {
        "name": "审计短语分类",
        "prompt": "请将以下审计短语分类到正确的类别中。\n短语: {phrase}\n类别选项: {categories}\n请输出最合适的类别名称。",
        "categories": ["审计问题", "审计依据", "审计对象", "审计程序", "审计结论"]
    }
}

PARAGRAPH_LEVEL_TEMPLATES = {
    AuditTaskType.PARAGRAPH_QA: {
        "name": "审计问答",
        "prompt": "请回答以下审计相关问题。\n问题: {question}\n请基于审计准则和法规提供专业、准确的回答。",
        "system_prompt": "你是一个专业的审计问答助手，请基于审计知识库和法规提供准确的回答。"
    },
    AuditTaskType.PARAGRAPH_LEGAL: {
        "name": "法规推荐",
        "prompt": "针对以下审计问题，请推荐适用的法规条款。\n审计问题: {issue}\n问题描述: {description}\n请列出适用的法规名称、条款编号和具体内容。",
        "system_prompt": "你是审计法规专家，请根据审计问题推荐最相关的法规条款。"
    },
    AuditTaskType.PARAGRAPH_ISSUE: {
        "name": "审计问题摘要",
        "prompt": "请根据以下审计案例描述，生成审计问题摘要。\n案例描述: {case_description}\n请输出：\n1. 问题摘要（一句话）\n2. 问题类别\n3. 严重程度（高/中/低）\n4. 相关法规",
        "system_prompt": "你是审计问题分析专家，请从案例中提炼核心问题。"
    }
}

DOCUMENT_LEVEL_TEMPLATES = {
    AuditTaskType.DOCUMENT_RISK: {
        "name": "审计风险分析",
        "prompt": "请对以下审计项目进行风险分析。\n项目背景: {project_background}\n相关资料: {materials}\n请分析：\n1. 主要风险点\n2. 风险等级评估\n3. 建议的审计程序",
        "system_prompt": "你是审计风险评估专家，请全面分析项目风险。"
    },
    AuditTaskType.DOCUMENT_REPORT: {
        "name": "审计报告生成",
        "prompt": "请根据以下审计发现生成审计报告。\n项目名称: {project_name}\n审计发现: {findings}\n报告类型: {report_type}\n请按照标准审计报告格式生成完整报告。",
        "system_prompt": "你是审计报告撰写专家，请生成专业、规范的审计报告。",
        "report_types": ["财务审计报告", "绩效审计报告", "合规审计报告", "经济责任审计报告"]
    }
}


class AuditPromptTemplateService:
    """审计指令模板服务"""

    def __init__(self):
        self.templates = {
            **SENTENCE_LEVEL_TEMPLATES,
            **PARAGRAPH_LEVEL_TEMPLATES,
            **DOCUMENT_LEVEL_TEMPLATES
        }

    def get_template(self, task_type: AuditTaskType) -> Optional[Dict[str, Any]]:
        """获取任务模板"""
        return self.templates.get(task_type)

    def render_prompt(
        self,
        task_type: AuditTaskType,
        variables: Dict[str, Any]
    ) -> str:
        """渲染提示词"""
        template = self.get_template(task_type)
        if not template:
            raise ValueError(f"未找到任务类型 {task_type} 的模板")

        prompt = template["prompt"]
        try:
            return prompt.format(**variables)
        except KeyError as e:
            logger.error(f"模板变量缺失: {e}")
            raise ValueError(f"模板渲染失败，缺少变量: {e}")

    def get_system_prompt(self, task_type: AuditTaskType) -> Optional[str]:
        """获取系统提示词"""
        template = self.get_template(task_type)
        return template.get("system_prompt") if template else None

    def list_templates(self) -> List[Dict[str, Any]]:
        """列出所有模板"""
        result = []
        for task_type, template in self.templates.items():
            result.append({
                "task_type": task_type.value,
                "name": template["name"],
                "has_system_prompt": "system_prompt" in template
            })
        return result

    def create_messages(
        self,
        task_type: AuditTaskType,
        variables: Dict[str, Any]
    ) -> List[Dict[str, str]]:
        """创建完整的对话消息"""
        messages = []

        system_prompt = self.get_system_prompt(task_type)
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})

        user_prompt = self.render_prompt(task_type, variables)
        messages.append({"role": "user", "content": user_prompt})

        return messages


def create_audit_prompt_template_service() -> AuditPromptTemplateService:
    """创建审计指令模板服务实例"""
    return AuditPromptTemplateService()


audit_prompt_template_service = create_audit_prompt_template_service()
