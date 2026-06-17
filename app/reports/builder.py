"""报告构建器 - Round 46 增强。

根据模板 + 证据自动生成 Report 对象。
"""
from __future__ import annotations

from typing import Any

from app.reports.findings import group_by_category, group_by_severity, summarize
from app.reports.risk import assess
from app.reports.templates import ReportTemplate, get_template
from app.reports.types import Finding, Report, ReportSection


def _make_intro(project_name: str, audit_period: str) -> str:
    return (
        f"受派出,审计组于 {audit_period} 期间对 {project_name} 进行了审计。"
        "本次审计旨在摸清被审计单位相关业务的管理状况,"
        "识别可能存在的风险与问题,并提出改进建议。"
    )


def _make_scope(audit_period: str, audited_unit: str) -> str:
    return (
        f"本次审计范围为 {audited_unit} 在 {audit_period} 期间的"
        "相关业务活动,涵盖财务管理、项目管理、内部控制等方面。"
    )


def _make_method() -> str:
    return (
        "审计组采用了以下方法:\n"
        "1. 审阅相关账簿、凭证、合同、文件等资料;\n"
        "2. 抽样检查关键业务环节;\n"
        "3. 访谈相关人员,核实情况;\n"
        "4. 综合运用规则引擎与 AI 智能分析,识别异常。"
    )


def _make_findings_section(findings: list[Finding]) -> ReportSection:
    section = ReportSection(title="四、主要审计发现", level=1)
    summary = summarize(findings)
    section.content = (
        f"本次审计共发现 {summary.total_count} 项问题,"
        f"涉及总金额 {summary.total_amount:,.2f} 元。"
        f"其中:\n"
        f"- 高风险问题 {summary.by_severity.get('high', 0)} 项\n"
        f"- 中风险问题 {summary.by_severity.get('medium', 0)} 项\n"
        f"- 低风险问题 {summary.by_severity.get('low', 0)} 项\n"
    )
    for f in findings:
        section.findings.append(f)
    return section


def _make_analysis_section(findings: list[Finding]) -> ReportSection:
    section = ReportSection(title="五、问题分析", level=1)
    by_cat = group_by_category(findings)
    for cat, items in by_cat.items():
        sub = ReportSection(title=f"{cat}({len(items)} 项)", level=2)
        sub.findings = items
        sub.metadata["total_amount"] = sum(f.amount for f in items)
        section.subsections.append(sub)
    return section


def _make_recommendations_section(findings: list[Finding], risk_level: str) -> ReportSection:
    section = ReportSection(title="六、处理建议", level=1)
    recommendations: list[str] = []
    by_sev = group_by_severity(findings)
    high_count = len(by_sev.get("high", []))
    medium_count = len(by_sev.get("medium", []))
    if high_count > 0:
        recommendations.append(
            f"1. 对 {high_count} 项高风险问题,依法依规严肃处理,"
            "涉及违规违纪的,移送有关部门处理。"
        )
    if medium_count > 0:
        recommendations.append(
            f"2. 对 {medium_count} 项中风险问题,要求被审计单位限期整改,"
            "并跟踪整改落实情况。"
        )
    low_count = len(by_sev.get("low", []))
    if low_count > 0:
        recommendations.append(
            f"3. 对 {low_count} 项低风险问题,建议加强内部管理,"
            "完善相关制度,防止问题再次发生。"
        )
    if risk_level in ("critical", "high"):
        recommendations.append(
            "4. 项目整体风险较高,建议纳入重点监督,"
            "适时开展专项审计或跟踪审计。"
        )
    section.content = "\n".join(recommendations)
    section.metadata["recommendation_count"] = len(recommendations)
    return section


def _make_appendix_section(findings: list[Finding]) -> ReportSection:
    section = ReportSection(title="七、附件", level=1)
    section.content = "本报告附件包括:\n- 审计证据清单\n- 审计工作底稿\n- 相关法规依据"
    section.metadata["finding_count"] = len(findings)
    return section


def build_report(
    project_id: str,
    project_name: str,
    audited_unit: str,
    audit_period: str,
    findings: list[Finding],
    template_id: str = "standard",
    summary: str = "",
    extra_metadata: dict | None = None,
) -> Report:
    """根据模板构建报告。

    Args:
        project_id: 项目 ID
        project_name: 项目名称
        audited_unit: 被审计单位
        audit_period: 审计期间
        findings: 证据列表
        template_id: 模板 ID
        summary: 摘要(可选,用于报告头部)
        extra_metadata: 额外元数据
    """
    template = get_template(template_id)
    report = Report(
        title=f"{project_name}审计报告",
        project_id=project_id,
        project_name=project_name,
        audited_unit=audited_unit,
        audit_period=audit_period,
        audit_type=template.name,
        metadata={"template_id": template_id, "template_version": template.version},
    )

    # 添加 findings
    for f in findings:
        report.add_finding(f)

    # 风险评估
    s = summarize(findings)
    risk = assess(s)
    report.risk_level = risk.level
    report.total_amount = s.total_amount

    # 摘要
    if summary:
        report.summary = summary
    else:
        report.summary = (
            f"本次审计共发现 {len(findings)} 项问题,"
            f"涉及总金额 {s.total_amount:,.2f} 元,"
            f"整体风险等级为 {risk.level.value}。"
        )

    # 章节
    for section_spec in template.sections:
        if section_spec.key == "cover":
            sec = ReportSection(title=template.name, level=0)
            sec.metadata = {
                "project_id": project_id,
                "project_name": project_name,
                "audited_unit": audited_unit,
                "audit_period": audit_period,
            }
            report.add_section(sec)
        elif section_spec.key in ("introduction", "background", "summary"):
            sec = ReportSection(title=section_spec.title, level=section_spec.level)
            sec.content = _make_intro(project_name, audit_period)
            report.add_section(sec)
        elif section_spec.key == "scope":
            sec = ReportSection(title=section_spec.title, level=section_spec.level)
            sec.content = _make_scope(audit_period, audited_unit)
            report.add_section(sec)
        elif section_spec.key == "method":
            sec = ReportSection(title=section_spec.title, level=section_spec.level)
            sec.content = _make_method()
            report.add_section(sec)
        elif section_spec.key in ("findings",):
            report.add_section(_make_findings_section(findings))
        elif section_spec.key in ("analysis", "evidence", "facts", "issues", "risks", "progress"):
            report.add_section(_make_analysis_section(findings))
        elif section_spec.key in ("recommendations", "suggestions"):
            sec = _make_recommendations_section(findings, risk.level.value)
            report.recommendations = sec.content.split("\n") if sec.content else []
            report.add_section(sec)
        elif section_spec.key in ("appendix", "conclusion"):
            report.add_section(_make_appendix_section(findings))
        else:
            # 未知章节 → 创建空章节
            sec = ReportSection(title=section_spec.title, level=section_spec.level)
            report.add_section(sec)

    if extra_metadata:
        report.metadata.update(extra_metadata)

    return report


__all__ = ["build_report"]
