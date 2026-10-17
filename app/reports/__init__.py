"""报告生成子包 - Round 41-50 增强。

模块:
  - types:数据类型(Section, Finding, Risk)
  - templates:报告模板
  - findings:证据汇总
  - risk:风险评估
  - builder:报告构建
  - renderers:多格式输出(MD/HTML/DOCX/Text)
  - cache:LRU 缓存
  - exporter:导出与文件管理
"""
from app.reports.exporter import (
    EXPORT_FORMAT_EXT,
    SUPPORTED_FORMATS,
    ExportResult,
    export_multi_format,
    export_report,
)
from app.reports.findings import FindingsSummary, group_by_category, group_by_severity, summarize
from app.reports.renderers import render, render_html, render_json, render_markdown, render_text
from app.reports.risk import RiskScore, assess
from app.reports.templates import (
    FOLLOW_UP_TEMPLATE,
    INTERNAL_TEMPLATE,
    SPECIAL_TEMPLATE,
    STANDARD_TEMPLATE,
    TEMPLATES,
    ReportTemplate,
    TemplateSection,
    get_template,
    list_templates,
    register_template,
)
from app.reports.types import (
    Finding,
    Report,
    ReportSection,
    RiskLevel,
    Severity,
    finding_from_evidence,
)

__all__ = [
    "EXPORT_FORMAT_EXT",
    "SUPPORTED_FORMATS",
    "ExportResult",
    "export_multi_format",
    "export_report",
    "FindingsSummary",
    "group_by_category",
    "group_by_severity",
    "summarize",
    "render",
    "render_html",
    "render_json",
    "render_markdown",
    "render_text",
    "RiskScore",
    "assess",
    "INTERNAL_TEMPLATE",
    "FOLLOW_UP_TEMPLATE",
    "SPECIAL_TEMPLATE",
    "STANDARD_TEMPLATE",
    "TEMPLATES",
    "ReportTemplate",
    "TemplateSection",
    "get_template",
    "list_templates",
    "register_template",
    "Finding",
    "Report",
    "ReportSection",
    "RiskLevel",
    "Severity",
    "finding_from_evidence",
]
