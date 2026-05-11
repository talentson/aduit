from dataclasses import dataclass, field
from typing import Any, Dict, List
from app.core.logger import logger
# logger migrated to app.core.logger
@dataclass
class AuditIssue:
    """审计问题数据类"""

    issue_id: str
    category: str
    description: str
    severity: str
    evidence: List[str]
    regulations: List[str]
    suggestion: str
    match_score: float
    location: str = ""
    amount: float = 0
    context: str = ""


class AuditIssueListGenerator:
    """审计问题列表生成器"""

    def __init__(self):
        self.rectification_types = ["立行立改", "分阶段整改", "持续整改"]

    def extract_issues_from_analysis(self, analysis_result: Dict[str, Any]) -> List[Dict[str, Any]]:
        """从审计分析结果中提取问题列表"""
        issues = []

        if "issues" in analysis_result:
            raw_issues = analysis_result["issues"]
            for idx, issue in enumerate(raw_issues, 1):
                processed_issue = {
                    "序号": idx,
                    "report_no": analysis_result.get("report_no", ""),
                    "title": issue.get("title", f"问题{idx}"),
                    "main_unit": issue.get("audit_unit", analysis_result.get("audit_object", "")),
                    "specific_unit": issue.get("responsible_unit", ""),
                    "detail": issue.get("description", ""),
                    "amount": issue.get("amount", ""),
                    "basis": issue.get("regulation", ""),
                    "severity": issue.get("severity", ""),
                    "responsibility": issue.get("responsibility", ""),
                    "rectification_type": self._determine_rectification_type(issue),
                    "requirement": issue.get("suggestion", ""),
                    "deadline": issue.get("deadline", ""),
                    "category": issue.get("category", ""),
                }
                issues.append(processed_issue)

        return issues

    def _determine_rectification_type(self, issue: Dict[str, Any]) -> str:
        """根据问题严重程度确定整改类型"""
        severity = issue.get("severity", "")
        if severity == "重大":
            return "立行立改"
        elif severity == "重要":
            return "分阶段整改"
        else:
            return "持续整改"

    def generate_issue_list_data(self, audit_data: Dict[str, Any]) -> Dict[str, Any]:
        """生成问题清单数据"""
        audit_object = audit_data.get("audit_object", "")
        audit_period = audit_data.get("audit_period", "")
        project_name = audit_data.get("project_name", "")

        if "analysis_result" in audit_data:
            issues = self.extract_issues_from_analysis(audit_data["analysis_result"])
        elif "issues" in audit_data:
            issues = self._process_direct_issues(audit_data["issues"])
        else:
            issues = []

        return {
            "audit_object": audit_object,
            "audit_period": audit_period,
            "project_name": project_name,
            "issues": issues,
            "total_issues": len(issues),
            "major_issues": len([i for i in issues if i.get("severity") == "重大"]),
            "important_issues": len([i for i in issues if i.get("severity") == "重要"]),
            "general_issues": len([i for i in issues if i.get("severity") == "一般"]),
        }

    def _process_direct_issues(self, issues: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """处理直接传入的问题列表"""
        processed = []
        for idx, issue in enumerate(issues, 1):
            processed.append(
                {
                    "序号": idx,
                    "report_no": "",
                    "title": issue.get("title", f"问题{idx}"),
                    "main_unit": issue.get("main_unit", issue.get("audit_unit", "")),
                    "specific_unit": issue.get("specific_unit", issue.get("responsible_unit", "")),
                    "detail": issue.get("detail", issue.get("description", "")),
                    "amount": issue.get("amount", ""),
                    "basis": issue.get("basis", issue.get("regulation", "")),
                    "severity": issue.get("severity", ""),
                    "responsibility": issue.get("responsibility", ""),
                    "rectification_type": issue.get(
                        "rectification_type", self._determine_rectification_type(issue)
                    ),
                    "requirement": issue.get("requirement", issue.get("suggestion", "")),
                    "deadline": issue.get("deadline", ""),
                    "category": issue.get("category", ""),
                }
            )
        return processed

    def generate_issue_summary(self, issue_list_data: Dict[str, Any]) -> str:
        """生成问题摘要"""
        issues = issue_list_data.get("issues", [])
        if not issues:
            return "本次审计未发现需要整改的问题。"

        summary = f"本次审计共发现 {len(issues)} 个问题，其中：\n"

        major = issue_list_data.get("major_issues", 0)
        important = issue_list_data.get("important_issues", 0)
        general = issue_list_data.get("general_issues", 0)

        if major > 0:
            summary += f"- 重大问题 {major} 个\n"
        if important > 0:
            summary += f"- 重要问题 {important} 个\n"
        if general > 0:
            summary += f"- 一般问题 {general} 个\n"

        category_count = {}
        for issue in issues:
            cat = issue.get("category", "其他")
            category_count[cat] = category_count.get(cat, 0) + 1

        if category_count:
            summary += "\n问题分类统计：\n"
            for cat, count in category_count.items():
                summary += f"- {cat}: {count} 个\n"

        return summary

    def group_issues_by_category(
        self, issues: List[Dict[str, Any]]
    ) -> Dict[str, List[Dict[str, Any]]]:
        """按类别分组问题"""
        grouped = {}
        for issue in issues:
            category = issue.get("category", "其他")
            if category not in grouped:
                grouped[category] = []
            grouped[category].append(issue)
        return grouped

    def group_issues_by_rectification_type(
        self, issues: List[Dict[str, Any]]
    ) -> Dict[str, List[Dict[str, Any]]]:
        """按整改类型分组问题"""
        grouped = {}
        for issue in issues:
            rect_type = issue.get("rectification_type", "其他")
            if rect_type not in grouped:
                grouped[rect_type] = []
            grouped[rect_type].append(issue)
        return grouped

    def get_issues_by_severity(
        self, issues: List[Dict[str, Any]], severity: str
    ) -> List[Dict[str, Any]]:
        """按严重程度筛选问题"""
        return [i for i in issues if i.get("severity") == severity]

    def calculate_total_amount(self, issues: List[Dict[str, Any]]) -> float:
        """计算问题涉及总金额"""
        total = 0.0
        for issue in issues:
            amount = issue.get("amount", 0)
            if isinstance(amount, (int, float)):
                total += amount
            elif isinstance(amount, str) and amount:
                try:
                    total += float(amount.replace(",", ""))
                except ValueError as exc:
                    logger.warning(f"[audit.result_aggregator] Unhandled ValueError: {exc}", exc_info=True)
                    pass
        return total

    def export_to_excel_format(
        self, issue_list_data: Dict[str, Any], template_type: str = "default"
    ) -> List[Dict[str, Any]]:
        """导出为Excel格式数据"""
        issues = issue_list_data.get("issues", [])

        if template_type == "economic":
            return [
                {
                    "序号": i.get("序号", idx + 1),
                    "报告序号": i.get("report_no", ""),
                    "问题标题": i.get("title", ""),
                    "主体责任单位": i.get("main_unit", ""),
                    "具体责任单位": i.get("specific_unit", ""),
                    "问题具体表述": i.get("detail", ""),
                    "问题金额（万元）": i.get("amount", ""),
                    "定性依据": i.get("basis", ""),
                    "责任界定": i.get("responsibility", ""),
                    "整改要求": i.get("requirement", ""),
                    "整改完成时限": i.get("deadline", ""),
                }
                for idx, i in enumerate(issues)
            ]
        else:
            result = []
            for idx, i in enumerate(issues):
                rect_type = i.get("rectification_type", "")
                result.append(
                    {
                        "序号": i.get("序号", idx + 1),
                        "报告序号": i.get("report_no", ""),
                        "问题标题": i.get("title", ""),
                        "主体责任单位": i.get("main_unit", ""),
                        "具体责任单位": i.get("specific_unit", ""),
                        "问题具体表述": i.get("detail", ""),
                        "问题金额（万元）": i.get("amount", ""),
                        "定性依据": i.get("basis", ""),
                        "立行立改": "√" if "立行立改" in rect_type else "",
                        "分阶段整改": "√" if "分阶段" in rect_type else "",
                        "持续整改": "√" if "持续" in rect_type else "",
                        "整改要求": i.get("requirement", ""),
                        "整改完成时限": i.get("deadline", ""),
                    }
                )
            return result


def create_issue_list_generator() -> AuditIssueListGenerator:
    """创建审计问题列表生成器实例"""
    return AuditIssueListGenerator()


audit_issue_list_generator = AuditIssueListGenerator()
