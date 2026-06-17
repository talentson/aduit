"""多格式渲染器 - Round 47 增强。

支持 Markdown / HTML / JSON / 纯文本 多种输出格式。
"""
from __future__ import annotations

import json
import re
from typing import Any

from app.reports.types import Finding, Report, ReportSection


# ─── Markdown ───
def render_markdown(report: Report) -> str:
    """渲染为 Markdown。"""
    lines: list[str] = []

    # 标题
    lines.append(f"# {report.title}")
    lines.append("")

    # 元信息
    lines.append("## 报告信息")
    lines.append("")
    lines.append(f"- **项目名称**: {report.project_name or '(未提供)'}")
    lines.append(f"- **被审计单位**: {report.audited_unit or '(未提供)'}")
    lines.append(f"- **审计期间**: {report.audit_period or '(未提供)'}")
    lines.append(f"- **审计类型**: {report.audit_type}")
    lines.append(f"- **生成时间**: {report.generated_at}")
    lines.append(f"- **风险等级**: **{report.risk_level.value}**")
    lines.append(f"- **涉及总金额**: {report.total_amount:,.2f} 元")
    lines.append(f"- **问题总数**: {len(report.findings)}")
    lines.append("")

    # 摘要
    if report.summary:
        lines.append("## 摘要")
        lines.append("")
        lines.append(report.summary)
        lines.append("")

    # 章节
    for section in report.sections:
        if section.level == 0:
            # 封面 - 仅元数据
            continue
        lines.append("#" * min(6, section.level + 1) + " " + section.title)
        if section.content:
            lines.append("")
            lines.append(section.content)
            lines.append("")
        if section.findings:
            lines.append("")
            lines.append("| ID | 问题 | 严重度 | 金额 | 状态 |")
            lines.append("|---|---|---|---|---|")
            for f in section.findings:
                issue_short = f.issue[:50] + "..." if len(f.issue) > 50 else f.issue
                lines.append(
                    f"| {f.id[:8]} | {issue_short} | {f.severity.value} | "
                    f"{f.amount:,.2f} | {f.status} |"
                )
            lines.append("")
        for sub in section.subsections:
            lines.append("##" * (sub.level) + " " + sub.title)
            if sub.findings:
                for f in sub.findings:
                    lines.append(f"- **{f.severity.value}** {f.issue} ({f.amount:,.2f} 元)")
            lines.append("")

    return "\n".join(lines).strip() + "\n"


# ─── HTML ───
def _esc(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def render_html(report: Report) -> str:
    """渲染为简单 HTML。"""
    severity_color = {
        "high": "#dc2626",
        "medium": "#f59e0b",
        "low": "#10b981",
        "info": "#6b7280",
    }
    risk_color = {
        "critical": "#991b1b",
        "high": "#dc2626",
        "medium": "#f59e0b",
        "low": "#10b981",
        "minimal": "#6b7280",
    }

    html = [f"<!DOCTYPE html><html><head><meta charset='utf-8'>"]
    html.append(f"<title>{_esc(report.title)}</title>")
    html.append("<style>")
    html.append("body{font-family:system-ui,sans-serif;max-width:900px;margin:2em auto;padding:0 1em;line-height:1.6;color:#1f2937}")
    html.append("h1{border-bottom:2px solid #1e40af;padding-bottom:.3em}")
    html.append("h2{color:#1e40af;margin-top:1.5em}")
    html.append("h3{color:#374151}")
    html.append("table{border-collapse:collapse;width:100%;margin:1em 0}")
    html.append("th,td{border:1px solid #e5e7eb;padding:.5em;text-align:left}")
    html.append("th{background:#f3f4f6}")
    html.append(".risk{font-weight:bold;padding:.2em .5em;border-radius:4px;color:#fff}")
    html.append(".meta{color:#6b7280;font-size:.9em}")
    html.append(".summary{background:#f9fafb;padding:1em;border-left:4px solid #1e40af;margin:1em 0}")
    html.append(".recommendation{margin:.5em 0;padding:.5em;background:#f0f9ff;border-radius:4px}")
    html.append("</style></head><body>")

    html.append(f"<h1>{_esc(report.title)}</h1>")
    html.append("<div class='meta'>")
    html.append(f"<p>项目名称:{_esc(report.project_name)}<br>")
    html.append(f"被审计单位:{_esc(report.audited_unit)}<br>")
    html.append(f"审计期间:{_esc(report.audit_period)}<br>")
    html.append(f"生成时间:{_esc(report.generated_at)}</p>")
    html.append("</div>")

    risk_cls = severity_color.get(report.risk_level.value, "#6b7280")
    risk_bg = risk_color.get(report.risk_level.value, "#6b7280")
    html.append(
        f"<p><span class='risk' style='background:{risk_bg}'>风险等级:{report.risk_level.value}</span> "
        f"涉及金额:<strong>{report.total_amount:,.2f} 元</strong> "
        f"问题总数:<strong>{len(report.findings)}</strong></p>"
    )

    if report.summary:
        html.append("<div class='summary'>")
        html.append(f"<h2>摘要</h2><p>{_esc(report.summary)}</p>")
        html.append("</div>")

    # 章节
    for section in report.sections:
        if section.level == 0:
            continue
        html.append(f"<h{section.level + 1}>{_esc(section.title)}</h{section.level + 1}>")
        if section.content:
            for p in section.content.split("\n"):
                if p.strip():
                    html.append(f"<p>{_esc(p)}</p>")
        if section.findings:
            html.append("<table><tr><th>严重度</th><th>问题</th><th>金额</th><th>状态</th></tr>")
            for f in section.findings:
                color = severity_color.get(f.severity.value, "#6b7280")
                html.append(
                    f"<tr><td style='color:{color}'>{f.severity.value}</td>"
                    f"<td>{_esc(f.issue)}</td>"
                    f"<td>{f.amount:,.2f}</td>"
                    f"<td>{_esc(f.status)}</td></tr>"
                )
            html.append("</table>")
        for sub in section.subsections:
            html.append(f"<h{sub.level + 1}>{_esc(sub.title)}</h{sub.level + 1}>")
            html.append("<ul>")
            for f in sub.findings:
                html.append(
                    f"<li><strong>{f.severity.value}</strong> "
                    f"{_esc(f.issue)} ({f.amount:,.2f} 元)</li>"
                )
            html.append("</ul>")

    if report.recommendations:
        html.append("<h2>处理建议</h2>")
        for r in report.recommendations:
            html.append(f"<div class='recommendation'>{_esc(r)}</div>")

    html.append("</body></html>")
    return "\n".join(html)


# ─── 纯文本 ───
def render_text(report: Report) -> str:
    """渲染为纯文本(适合终端查看)。"""
    lines: list[str] = []
    width = 80
    lines.append("=" * width)
    lines.append(report.title.center(width))
    lines.append("=" * width)
    lines.append(f"项目: {report.project_name}")
    lines.append(f"被审计单位: {report.audited_unit}")
    lines.append(f"审计期间: {report.audit_period}")
    lines.append(f"风险等级: {report.risk_level.value}")
    lines.append(f"问题总数: {len(report.findings)}")
    lines.append(f"涉及金额: {report.total_amount:,.2f} 元")
    lines.append("=" * width)

    if report.summary:
        lines.append("\n【摘要】")
        lines.append(report.summary)
        lines.append("")

    for section in report.sections:
        if section.level == 0:
            continue
        lines.append(f"\n【{section.title}】")
        if section.content:
            for line in section.content.split("\n"):
                lines.append(f"  {line}")
        if section.findings:
            for i, f in enumerate(section.findings, 1):
                lines.append(f"  {i}. [{f.severity.value}] {f.issue} ({f.amount:,.2f} 元)")

    if report.recommendations:
        lines.append("\n【处理建议】")
        for r in report.recommendations:
            lines.append(f"  {r}")

    return "\n".join(lines) + "\n"


# ─── JSON ───
def render_json(report: Report, indent: int = 2) -> str:
    """渲染为 JSON。"""
    return json.dumps(report.to_dict(), ensure_ascii=False, indent=indent)


# ─── 工厂 ───
def render(report: Report, format: str = "markdown") -> str:
    """统一渲染入口。"""
    if format == "markdown" or format == "md":
        return render_markdown(report)
    if format == "html":
        return render_html(report)
    if format == "text" or format == "txt":
        return render_text(report)
    if format == "json":
        return render_json(report)
    raise ValueError(f"不支持的格式: {format}; 可用: markdown/html/text/json")


__all__ = [
    "render_markdown",
    "render_html",
    "render_text",
    "render_json",
    "render",
]
