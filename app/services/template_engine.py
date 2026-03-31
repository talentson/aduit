"""
审计文书模板引擎
支持动态模板、版本管理、变量替换、多格式导出
"""

import json
import os
import re
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from app.core.logger import logger


@dataclass
class TemplateVariable:
    """模板变量"""

    name: str
    description: str
    default_value: str = ""
    required: bool = True
    variable_type: str = "string"


@dataclass
class DocumentTemplate:
    """文档模板"""

    id: str
    name: str
    doc_type: str
    description: str
    content_template: str
    variables: List[TemplateVariable] = field(default_factory=list)
    version: str = "1.0"
    is_active: bool = True
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "doc_type": self.doc_type,
            "description": self.description,
            "content_template": self.content_template,
            "variables": [
                {
                    "name": v.name,
                    "description": v.description,
                    "default_value": v.default_value,
                    "required": v.required,
                    "variable_type": v.variable_type,
                }
                for v in self.variables
            ],
            "version": self.version,
            "is_active": self.is_active,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class TemplateEngine:
    """模板引擎"""

    VARIABLE_PATTERN = re.compile(r"\{\{(\w+)\}\}")
    CONDITION_PATTERN = re.compile(
        r"\{%\s*if\s+(\w+)\s*%\}(.*?)\{%\s*endif\s*%\}", re.DOTALL
    )

    def __init__(self, templates_dir: str = "审计模板"):
        self.templates_dir = Path(templates_dir)
        self.templates: Dict[str, DocumentTemplate] = {}
        self._load_templates()

    def _load_templates(self) -> None:
        self._register_default_templates()

        if self.templates_dir.exists():
            for template_file in self.templates_dir.glob("*.json"):
                try:
                    self._load_template_from_file(str(template_file))
                except Exception as e:
                    logger.warning(f"加载模板文件失败 {template_file}: {e}")

        logger.info(f"模板引擎初始化完成: {len(self.templates)} 个模板")

    def _register_default_templates(self) -> None:
        templates = self._get_default_templates()
        for template in templates:
            self.templates[template.id] = template

    def _load_template_from_file(self, file_path: str) -> None:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        templates_data = data if isinstance(data, list) else [data]
        for template_data in templates_data:
            variables = [
                TemplateVariable(**v) for v in template_data.get("variables", [])
            ]
            template = DocumentTemplate(
                id=template_data["id"],
                name=template_data["name"],
                doc_type=template_data.get("doc_type", ""),
                description=template_data.get("description", ""),
                content_template=template_data["content_template"],
                variables=variables,
                version=template_data.get("version", "1.0"),
            )
            self.templates[template.id] = template

    def render(self, template_id: str, variables: Dict[str, Any]) -> Dict[str, Any]:
        template = self.templates.get(template_id)
        if not template:
            return {"success": False, "error": f"模板不存在: {template_id}"}

        missing = [
            v.name for v in template.variables if v.required and v.name not in variables
        ]
        if missing:
            return {"success": False, "error": f"缺少必填变量: {', '.join(missing)}"}

        merged_vars = {}
        for v in template.variables:
            merged_vars[v.name] = variables.get(v.name, v.default_value)
        merged_vars.update(variables)

        content = template.content_template
        content = self._process_conditions(content, merged_vars)
        content = self._replace_variables(content, merged_vars)

        return {
            "success": True,
            "template_id": template_id,
            "template_name": template.name,
            "doc_type": template.doc_type,
            "content": content,
            "variables_used": merged_vars,
            "generated_at": datetime.now().isoformat(),
        }

    def _process_conditions(self, content: str, variables: Dict[str, Any]) -> str:
        def replace_condition(match):
            var_name = match.group(1)
            inner_content = match.group(2)
            if variables.get(var_name):
                return inner_content
            return ""

        return self.CONDITION_PATTERN.sub(replace_condition, content)

    def _replace_variables(self, content: str, variables: Dict[str, Any]) -> str:
        def replace_var(match):
            var_name = match.group(1)
            value = variables.get(var_name, f"{{{{{var_name}}}}}")
            return str(value) if value is not None else ""

        return self.VARIABLE_PATTERN.sub(replace_var, content)

    def get_templates_by_type(self, doc_type: str) -> List[DocumentTemplate]:
        return [
            t for t in self.templates.values() if t.doc_type == doc_type and t.is_active
        ]

    def get_all_types(self) -> List[str]:
        return list(set(t.doc_type for t in self.templates.values()))

    def add_template(self, template: DocumentTemplate) -> bool:
        if template.id in self.templates:
            return False
        self.templates[template.id] = template
        return True

    def get_stats(self) -> Dict[str, Any]:
        active_count = sum(1 for t in self.templates.values() if t.is_active)
        type_dist = {}
        for t in self.templates.values():
            type_dist[t.doc_type] = type_dist.get(t.doc_type, 0) + 1
        return {
            "total_templates": len(self.templates),
            "active_templates": active_count,
            "type_distribution": type_dist,
        }

    def _get_default_templates(self) -> List[DocumentTemplate]:
        return [
            DocumentTemplate(
                id="TPL001",
                name="审计报告征求意见稿",
                doc_type="audit_report",
                description="审计报告征求意见稿标准模板",
                content_template="""审计报告征求意见稿

审计项目：{{project_name}}
被审计单位：{{audit_target}}
审计期间：{{audit_period}}
报告日期：{{report_date}}

一、审计依据
{{audit_basis}}

二、被审计单位基本情况
{{target基本情况}}

三、审计发现的问题
{% if has_issues %}
{{issues_content}}
{% endif %}

四、审计建议
{{suggestions}}

五、被审计单位意见
{{target意见}}

审计组组长：{{auditor组长}}
审计组成员：{{auditor成员}}
日期：{{report_date}}""",
                variables=[
                    TemplateVariable("project_name", "审计项目名称", required=True),
                    TemplateVariable("audit_target", "被审计单位", required=True),
                    TemplateVariable("audit_period", "审计期间", required=True),
                    TemplateVariable("report_date", "报告日期", required=True),
                    TemplateVariable("audit_basis", "审计依据", required=True),
                    TemplateVariable(
                        "target基本情况", "被审计单位基本情况", required=True
                    ),
                    TemplateVariable(
                        "has_issues",
                        "是否发现问题",
                        default_value="true",
                        required=False,
                    ),
                    TemplateVariable("issues_content", "问题内容", required=False),
                    TemplateVariable("suggestions", "审计建议", required=True),
                    TemplateVariable("target意见", "被审计单位意见", required=False),
                    TemplateVariable("auditor组长", "审计组组长", required=True),
                    TemplateVariable("auditor成员", "审计组成员", required=True),
                ],
            ),
            DocumentTemplate(
                id="TPL002",
                name="审计取证单",
                doc_type="forensics",
                description="审计取证单标准模板",
                content_template="""审计取证单

编号：{{evidence_number}}

审计项目：{{project_name}}
被审计单位：{{audit_target}}
审计期间：{{audit_period}}

取证事项：
{{evidence_matter}}

证据内容：
{{evidence_content}}

取证人：{{auditor}}
取证日期：{{evidence_date}}

被取证人意见：
{{target意见}}

被取证人签字：____________
日期：____________""",
                variables=[
                    TemplateVariable("evidence_number", "取证单编号", required=True),
                    TemplateVariable("project_name", "审计项目名称", required=True),
                    TemplateVariable("audit_target", "被审计单位", required=True),
                    TemplateVariable("audit_period", "审计期间", required=True),
                    TemplateVariable("evidence_matter", "取证事项", required=True),
                    TemplateVariable("evidence_content", "证据内容", required=True),
                    TemplateVariable("auditor", "取证人", required=True),
                    TemplateVariable("evidence_date", "取证日期", required=True),
                    TemplateVariable("target意见", "被取证人意见", required=False),
                ],
            ),
            DocumentTemplate(
                id="TPL003",
                name="审计问题清单",
                doc_type="issue_list",
                description="审计问题清单标准模板",
                content_template="""审计问题清单

审计项目：{{project_name}}
编制日期：{{report_date}}

序号 | 问题名称 | 问题类别 | 严重程度 | 定性依据 | 处理建议
{{issues_table}}

审计组组长：{{auditor组长}}
日期：{{report_date}}""",
                variables=[
                    TemplateVariable("project_name", "审计项目名称", required=True),
                    TemplateVariable("report_date", "编制日期", required=True),
                    TemplateVariable("issues_table", "问题表格", required=True),
                    TemplateVariable("auditor组长", "审计组组长", required=True),
                ],
            ),
        ]


template_engine = TemplateEngine()
