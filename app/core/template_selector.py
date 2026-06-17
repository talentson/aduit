"""R144: 报告模板智能选择。

根据项目类型、规模、行业自动选择最合适的报告模板。
- 规则匹配优先
- 关键词相似度匹配兜底

模板类型:
  - engineering_audit: 工程类审计
  - financial_audit: 财务类审计
  - internal_control: 内控评价
  - economic_responsibility: 经济责任审计
  - general: 通用模板
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ProjectInfo:
    name: str
    type: str = "通用"
    scale: str = "中"  # 大/中/小
    industry: str = ""


class TemplateSelector:
    """根据项目特征选择报告模板。"""

    # 关键词 → 模板
    _KEYWORD_RULES: list[tuple[set[str], str]] = [
        ({"工程", "造价", "结算", "招标", "施工", "建设"}, "engineering_audit"),
        ({"财务", "报表", "收支", "资产负债", "损益"}, "financial_audit"),
        ({"内控", "控制", "合规", "制度"}, "internal_control"),
        ({"经济责任", "离任", "任中", "履职"}, "economic_responsibility"),
        ({"绩效", "评价", "专项", "资金"}, "performance_audit"),
    ]

    # 项目 type 字段直接映射
    _TYPE_RULES: dict[str, str] = {
        "工程": "engineering_audit",
        "财务": "financial_audit",
        "内控": "internal_control",
        "经济责任": "economic_responsibility",
        "绩效": "performance_audit",
    }

    def select(self, project: ProjectInfo) -> str:
        # 1. 项目 type 字段优先
        if project.type in self._TYPE_RULES:
            return self._TYPE_RULES[project.type]
        # 2. 关键词匹配
        name = project.name or ""
        for keywords, tpl in self._KEYWORD_RULES:
            if any(kw in name for kw in keywords):
                return tpl
        # 3. 兜底
        return "general"

    def list_templates(self) -> list[str]:
        return list(set(self._TYPE_RULES.values())) + ["general"]


__all__ = ["TemplateSelector", "ProjectInfo"]
