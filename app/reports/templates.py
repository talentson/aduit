"""报告模板 - Round 43 增强。

定义可复用的报告骨架,包括章节结构、占位符。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TemplateSection:
    """模板章节定义。"""

    key: str  # 程序访问用的键
    title: str
    level: int = 1
    required: bool = True
    description: str = ""
    fields: list[str] = field(default_factory=list)


@dataclass
class ReportTemplate:
    """报告模板 - 描述完整骨架。"""

    id: str
    name: str
    description: str
    sections: list[TemplateSection] = field(default_factory=list)
    metadata_fields: list[str] = field(default_factory=list)
    style: str = "formal"  # formal / concise / detailed
    version: str = "1.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "style": self.style,
            "sections": [
                {
                    "key": s.key,
                    "title": s.title,
                    "level": s.level,
                    "required": s.required,
                    "description": s.description,
                    "fields": s.fields,
                }
                for s in self.sections
            ],
            "metadata_fields": self.metadata_fields,
        }


# ─── 内置模板 ───
STANDARD_TEMPLATE = ReportTemplate(
    id="standard",
    name="标准审计报告",
    description="适用于常规审计任务的标准报告模板",
    version="2.0",
    style="formal",
    metadata_fields=[
        "project_id", "project_name", "audited_unit",
        "audit_period", "audit_type", "generated_at",
    ],
    sections=[
        TemplateSection(key="cover", title="封面", level=0, required=True),
        TemplateSection(key="introduction", title="一、引言", level=1, required=True,
                       description="审计背景、目的、范围"),
        TemplateSection(key="scope", title="二、审计范围", level=1, required=True,
                       description="审计期间、对象、范围"),
        TemplateSection(key="method", title="三、审计方法", level=1, required=True,
                       description="使用的审计方法和技术"),
        TemplateSection(key="findings", title="四、主要审计发现", level=1, required=True,
                       description="按问题严重程度分类列示"),
        TemplateSection(key="analysis", title="五、问题分析", level=1, required=True,
                       description="问题定性、法规依据、金额影响"),
        TemplateSection(key="recommendations", title="六、处理建议", level=1, required=True,
                       description="整改建议与处理处罚"),
        TemplateSection(key="appendix", title="七、附件", level=1, required=False,
                       description="证据清单、相关材料"),
    ],
)


SPECIAL_TEMPLATE = ReportTemplate(
    id="special",
    name="专项审计调查报告",
    description="针对特定事项的专项审计报告",
    version="1.5",
    style="detailed",
    metadata_fields=[
        "project_id", "project_name", "audited_unit",
        "audit_period", "audit_type", "generated_at",
    ],
    sections=[
        TemplateSection(key="cover", title="专项审计调查报告", level=0, required=True),
        TemplateSection(key="background", title="一、调查背景", level=1, required=True),
        TemplateSection(key="scope", title="二、调查范围", level=1, required=True),
        TemplateSection(key="facts", title="三、基本事实", level=1, required=True),
        TemplateSection(key="evidence", title="四、证据材料", level=1, required=True),
        TemplateSection(key="conclusion", title="五、调查结论", level=1, required=True),
        TemplateSection(key="suggestions", title="六、意见建议", level=1, required=True),
    ],
)


FOLLOW_UP_TEMPLATE = ReportTemplate(
    id="follow_up",
    name="跟踪审计报告",
    description="对前期审计发现问题整改情况的跟踪审计",
    version="1.0",
    style="concise",
    metadata_fields=[
        "project_id", "project_name", "audited_unit",
        "original_report_id", "audit_period", "generated_at",
    ],
    sections=[
        TemplateSection(key="cover", title="跟踪审计报告", level=0, required=True),
        TemplateSection(key="introduction", title="一、跟踪审计概述", level=1, required=True),
        TemplateSection(key="progress", title="二、整改进度", level=1, required=True,
                       description="分已整改 / 整改中 / 未整改"),
        TemplateSection(key="issues", title="三、未整改问题", level=1, required=False),
        TemplateSection(key="recommendations", title="四、后续建议", level=1, required=True),
    ],
)


INTERNAL_TEMPLATE = ReportTemplate(
    id="internal",
    name="内部审计报告",
    description="企事业内审部门使用的内部审计报告",
    version="1.0",
    style="formal",
    metadata_fields=[
        "project_id", "project_name", "audited_unit",
        "audit_period", "audit_type", "generated_at",
    ],
    sections=[
        TemplateSection(key="cover", title="内部审计报告", level=0, required=True),
        TemplateSection(key="summary", title="执行摘要", level=1, required=True),
        TemplateSection(key="scope", title="审计范围", level=1, required=True),
        TemplateSection(key="findings", title="审计发现", level=1, required=True),
        TemplateSection(key="risks", title="风险评估", level=1, required=True),
        TemplateSection(key="recommendations", title="改进建议", level=1, required=True),
    ],
)


# ─── 模板注册表 ───
TEMPLATES: dict[str, ReportTemplate] = {
    t.id: t
    for t in [STANDARD_TEMPLATE, SPECIAL_TEMPLATE, FOLLOW_UP_TEMPLATE, INTERNAL_TEMPLATE]
}


def get_template(template_id: str) -> ReportTemplate:
    """根据 ID 获取模板。"""
    if template_id not in TEMPLATES:
        raise KeyError(f"未知模板: {template_id}; 可用: {list(TEMPLATES)}")
    return TEMPLATES[template_id]


def list_templates() -> list[dict[str, str]]:
    """列出所有模板元信息。"""
    return [
        {"id": t.id, "name": t.name, "version": t.version, "description": t.description}
        for t in TEMPLATES.values()
    ]


def register_template(template: ReportTemplate, overwrite: bool = False) -> None:
    """注册自定义模板。"""
    if template.id in TEMPLATES and not overwrite:
        raise ValueError(f"模板 '{template.id}' 已存在")
    TEMPLATES[template.id] = template


__all__ = [
    "TemplateSection",
    "ReportTemplate",
    "STANDARD_TEMPLATE",
    "SPECIAL_TEMPLATE",
    "FOLLOW_UP_TEMPLATE",
    "INTERNAL_TEMPLATE",
    "TEMPLATES",
    "get_template",
    "list_templates",
    "register_template",
]
