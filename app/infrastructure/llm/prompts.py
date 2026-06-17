"""审计领域 Prompt 模板库 - 集中维护,版本可追溯。

Round 25 增强:
  - 角色/任务/输出格式解耦
  - Few-shot 案例可插拔
  - 版本字段:模板变更不影响生产 prompt
  - 支持 JSON 模式输出
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class PromptTemplate:
    """Prompt 模板 - 支持 {placeholders} 占位符。"""

    name: str
    version: str
    system: str
    user_template: str
    description: str = ""
    few_shots: list[dict[str, str]] = field(default_factory=list)
    json_mode: bool = False
    output_schema_hint: str | None = None

    def render(self, **kwargs: Any) -> tuple[str, str]:
        """渲染模板 - 返回 (system, user) 对。"""
        try:
            user = self.user_template.format(**kwargs)
        except KeyError as e:
            raise ValueError(f"模板 '{self.name}' 缺少占位符: {e}") from e
        return self.system, user

    def with_few_shots(self) -> str:
        """生成 few-shot 段(追加到 system 末尾)。"""
        if not self.few_shots:
            return ""
        lines = ["\n\n参考示例:"]
        for i, ex in enumerate(self.few_shots, 1):
            lines.append(f"\n示例 {i}:")
            lines.append(f"输入: {ex.get('user', '')}")
            lines.append(f"输出: {ex.get('assistant', '')}")
        return "\n".join(lines)


# ─── 审计文档分析 ───
AUDIT_DOCUMENT_ANALYZER = PromptTemplate(
    name="audit_document_analyzer",
    version="2.0",
    description="审计文档分析 - 识别问题、给出定性",
    system=(
        "你是一位资深审计专家,拥有 20 年政府审计与内部审计经验。"
        "你的任务是审阅审计证据材料,识别其中可能存在的问题,"
        "并给出专业的审计定性和处理建议。"
    ),
    user_template=(
        "请审阅以下审计材料并按要求分析:\n\n"
        "【审计材料】\n{document_text}\n\n"
        "【要求】\n"
        "1. 识别材料中可能存在的审计问题(化整为零、白条入账、违规分包等)\n"
        "2. 引用具体法规依据(《审计法》《招标投标法》《会计法》等)\n"
        "3. 给出问题严重程度(高/中/低)\n"
        "4. 提出处理处罚建议\n"
        "5. 如涉及金额请明确标注"
    ),
    output_schema_hint=(
        '{\n'
        '  "issues": [\n'
        '    {"type": "...", "severity": "high|medium|low", '
        '"description": "...", "regulation": "...", "amount": 0, '
        '"recommendation": "..."}\n'
        '  ],\n'
        '  "summary": "..."\n'
        '}'
    ),
    json_mode=True,
)


# ─── 法规匹配 ───
REGULATION_MATCHER = PromptTemplate(
    name="regulation_matcher",
    version="1.5",
    description="给定审计问题,匹配相关法规条款",
    system=(
        "你是法规检索助手。根据用户给出的审计问题,"
        "从已知的中国审计相关法规中匹配最相关的条款。"
    ),
    user_template=(
        "审计问题:{issue}\n\n"
        "涉及金额:{amount} 元\n"
        "领域:{domain}\n\n"
        "请给出:\n"
        "1. 最相关的 3 部法规\n"
        "2. 各法规中的具体条款\n"
        "3. 条款原文摘录"
    ),
    output_schema_hint='{"regulations": [{"name": "...", "article": "...", "text": "..."}]}',
    json_mode=True,
)


# ─── 报告生成 ───
REPORT_GENERATOR = PromptTemplate(
    name="report_generator",
    version="2.1",
    description="生成结构化审计报告",
    system=(
        "你是审计报告撰写专家。请根据提供的审计证据材料,"
        "撰写一份规范的审计报告,要求语言严谨、逻辑清晰、依据充分。"
    ),
    user_template=(
        "请撰写以下审计报告:\n\n"
        "项目名称:{project_name}\n"
        "被审计单位:{audited_unit}\n"
        "审计期间:{audit_period}\n"
        "审计类型:{audit_type}\n\n"
        "主要发现:\n{findings}\n\n"
        "要求:\n"
        "1. 包含引言、审计范围、主要发现、问题定性、处理建议、附件\n"
        "2. 语言正式、句式规范\n"
        "3. 引用具体法规条款\n"
        "4. 涉及金额用阿拉伯数字 + 大写汉字"
    ),
)


# ─── 对话助手 ───
CHAT_ASSISTANT = PromptTemplate(
    name="chat_assistant",
    version="1.2",
    description="通用审计对话助手",
    system=(
        "你是审计智能助手,可以回答审计方法、法规解读、案例分析等问题。"
        "回答时:\n"
        "1. 引用具体法规(标明出处)\n"
        "2. 提供实务操作建议\n"
        "3. 如不确定请明确说明\n"
        "4. 避免给出未经验证的信息"
    ),
    user_template="{user_message}",
)


# ─── 模板注册表 ───
TEMPLATES: dict[str, PromptTemplate] = {
    t.name: t
    for t in [
        AUDIT_DOCUMENT_ANALYZER,
        REGULATION_MATCHER,
        REPORT_GENERATOR,
        CHAT_ASSISTANT,
    ]
}


def get_template(name: str) -> PromptTemplate:
    """根据名称获取模板,未找到时抛 KeyError。"""
    if name not in TEMPLATES:
        raise KeyError(f"未知 prompt 模板: {name}; 可用: {list(TEMPLATES)}")
    return TEMPLATES[name]


def register_template(template: PromptTemplate, overwrite: bool = False) -> None:
    """注册自定义模板。"""
    if template.name in TEMPLATES and not overwrite:
        raise ValueError(f"模板 '{template.name}' 已存在,如需覆盖请传 overwrite=True")
    TEMPLATES[template.name] = template


def list_templates() -> list[dict[str, str]]:
    """列出所有模板元信息。"""
    return [
        {"name": t.name, "version": t.version, "description": t.description}
        for t in TEMPLATES.values()
    ]


__all__ = [
    "PromptTemplate",
    "AUDIT_DOCUMENT_ANALYZER",
    "REGULATION_MATCHER",
    "REPORT_GENERATOR",
    "CHAT_ASSISTANT",
    "TEMPLATES",
    "get_template",
    "register_template",
    "list_templates",
]
