"""
智能审计内容生成器
基于审计规则和模板自动生成审计文书
"""

import json
from typing import Any, Dict, List, Optional
from datetime import datetime

from app.core.logger import logger


class IntelligentContentGenerator:
    """智能内容生成器"""

    SEVERITY_DESCRIPTIONS = {
        "重大": "该问题性质严重，违反了相关法律法规的明确规定，可能造成较大经济损失或不良社会影响。",
        "重要": "该问题较为严重，违反了相关规定，需要引起重视并及时整改。",
        "一般": "该问题性质一般，属于管理不规范，建议改进。",
    }

    def __init__(self):
        pass

    def generate_issue_description(
        self,
        rule_name: str,
        evidence: str,
        amount: Optional[float] = None,
        severity: str = "一般",
    ) -> Dict[str, str]:
        severity_desc = self.SEVERITY_DESCRIPTIONS.get(severity, "")
        amount_text = f"，涉及金额{amount:,.2f}元" if amount else ""

        description = f"审计发现：{rule_name}{amount_text}。\n\n具体情况：{evidence}\n\n{severity_desc}"
        return {"description": description, "severity": severity}

    def generate_regulation_reference(self, regulation_basis: List[str]) -> str:
        if not regulation_basis:
            return "根据相关财务管理规定"
        refs = "\n".join([f"{i + 1}. {reg}" for i, reg in enumerate(regulation_basis)])
        return f"依据：\n{refs}"

    def generate_handling_suggestion(
        self,
        base_suggestion: str,
        severity: str = "一般",
        amount: Optional[float] = None,
    ) -> str:
        suggestions = [base_suggestion]

        if severity == "重大":
            suggestions.append("追究相关责任人责任")
            if amount and amount > 100000:
                suggestions.append("涉嫌违法的移送司法机关处理")

        return "；".join(suggestions) + "。"

    def generate_audit_report_section(
        self,
        issues: List[Dict[str, Any]],
        section_type: str = "issues",
    ) -> str:
        if section_type == "issues":
            return self._generate_issues_section(issues)
        elif section_type == "summary":
            return self._generate_summary_section(issues)
        elif section_type == "suggestions":
            return self._generate_suggestions_section(issues)
        return ""

    def _generate_issues_section(self, issues: List[Dict[str, Any]]) -> str:
        if not issues:
            return "本次审计未发现重大问题。"

        lines = ["二、审计发现的问题\n"]

        for i, issue in enumerate(issues, 1):
            lines.append(f"（{i}）{issue.get('name', '未命名问题')}")
            lines.append(f"严重程度：{issue.get('severity', '一般')}")
            lines.append(f"问题描述：{issue.get('description', '')}")

            if issue.get("regulation_basis"):
                lines.append(
                    f"定性依据：{self.generate_regulation_reference(issue['regulation_basis'])}"
                )

            if issue.get("handling_suggestion"):
                lines.append(f"处理建议：{issue['handling_suggestion']}")

            lines.append("")

        return "\n".join(lines)

    def _generate_summary_section(self, issues: List[Dict[str, Any]]) -> str:
        total = len(issues)
        if total == 0:
            return "本次审计共发现问题0个。"

        severity_count = {}
        total_amount = 0.0

        for issue in issues:
            severity = issue.get("severity", "一般")
            severity_count[severity] = severity_count.get(severity, 0) + 1
            amount = issue.get("amount", 0)
            if amount:
                total_amount += amount

        summary = f"本次审计共发现问题{total}个，"
        severity_parts = []
        for sev in ["重大", "重要", "一般"]:
            count = severity_count.get(sev, 0)
            if count > 0:
                severity_parts.append(f"{sev}{count}个")

        summary += "，".join(severity_parts)

        if total_amount > 0:
            summary += f"，涉及金额共计{total_amount:,.2f}元"

        summary += "。"
        return summary

    def _generate_suggestions_section(self, issues: List[Dict[str, Any]]) -> str:
        lines = ["三、审计建议\n"]

        suggestions = set()
        for issue in issues:
            if issue.get("handling_suggestion"):
                suggestions.add(issue["handling_suggestion"])

        if not suggestions:
            return "建议被审计单位加强内部管理，完善相关制度。"

        for i, suggestion in enumerate(suggestions, 1):
            lines.append(f"{i}. {suggestion}")

        return "\n".join(lines)

    def generate_forensics_content(
        self,
        evidence_matter: str,
        evidence_content: str,
        regulation_basis: List[str],
    ) -> str:
        lines = [
            f"取证事项：{evidence_matter}",
            "",
            f"证据内容：\n{evidence_content}",
            "",
        ]

        if regulation_basis:
            lines.append("定性依据：")
            for reg in regulation_basis:
                lines.append(f"  - {reg}")

        return "\n".join(lines)

    def generate_issue_table(self, issues: List[Dict[str, Any]]) -> str:
        header = "| 序号 | 问题名称 | 类别 | 严重程度 | 涉及金额 | 定性依据 |"
        separator = "|------|----------|------|----------|----------|----------|"

        rows = []
        for i, issue in enumerate(issues, 1):
            amount = issue.get("amount", 0)
            amount_str = f"{amount:,.2f}元" if amount else "-"
            basis = issue.get("regulation_basis", ["-"])[0]

            rows.append(
                f"| {i} | {issue.get('name', '-')} | {issue.get('category', '-')} | "
                f"{issue.get('severity', '-')} | {amount_str} | {basis} |"
            )

        return "\n".join([header, separator] + rows)


intelligent_content_generator = IntelligentContentGenerator()
