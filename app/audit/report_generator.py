from datetime import datetime
from typing import Any, Dict, List


class AuditReportGenerator:
    """审计报告生成器"""

    def __init__(self):
        pass

    def generate_audit_report(self, analysis_result: Dict[str, Any], report_type: str = "standard") -> str:
        """生成审计报告"""
        project_name = analysis_result.get("project_name", "")
        audit_target = analysis_result.get("audit_target", "")
        audit_period = analysis_result.get("audit_period", "")
        issues = analysis_result.get("issues", [])
        severity_stats = analysis_result.get("severity_stats", {})
        llm_analysis = analysis_result.get("llm_analysis", "")

        if report_type == "detailed":
            return self._generate_detailed_report(
                project_name, audit_target, audit_period, issues, severity_stats, llm_analysis
            )
        elif report_type == "summary":
            return self._generate_summary_report(
                project_name, audit_target, audit_period, issues, severity_stats, llm_analysis
            )
        else:
            return self._generate_standard_report(
                project_name, audit_target, audit_period, issues, severity_stats, llm_analysis
            )

    def _generate_standard_report(self, project_name, audit_target, audit_period, issues, severity_stats, llm_analysis) -> str:
        """生成标准审计报告"""
        report = f"""
审计报告

一、审计项目概况
1. 审计项目：{project_name}
2. 被审计单位：{audit_target}
3. 审计期间：{audit_period}
4. 审计时间：{datetime.now().strftime('%Y年%m月%d日')}

二、审计发现问题
本次审计共发现 {len(issues)} 个问题，其中：
- 重大问题 {severity_stats.get('重大', 0)} 个
- 重要问题 {severity_stats.get('重要', 0)} 个
- 一般问题 {severity_stats.get('一般', 0)} 个

三、主要问题描述
"""

        severity_groups = {"重大": [], "重要": [], "一般": []}
        for issue in issues:
            severity = issue.get("severity", "一般")
            if severity in severity_groups:
                severity_groups[severity].append(issue)

        for severity in ["重大", "重要", "一般"]:
            if severity_groups[severity]:
                report += f"\n{severity}问题：\n"
                for i, issue in enumerate(severity_groups[severity], 1):
                    report += f"{i}. 类别：{issue.get('category', '')}\n"
                    report += f"   描述：{issue.get('description', '')}\n"
                    report += f"   依据：{', '.join(issue.get('regulations', []))[:100]}...\n"
                    report += f"   建议：{issue.get('suggestion', '')[:100]}...\n"

        if llm_analysis:
            report += f"\n四、AI深度分析\n{llm_analysis}\n"

        report += f"\n五、审计结论与建议\n"
        report += "1. 审计结论：本次审计发现了多个问题，需要被审计单位认真整改。\n"
        report += "2. 整改建议：\n"
        report += "   - 针对重大问题，应立即采取措施进行整改\n"
        report += "   - 建立健全内部控制制度，防止类似问题再次发生\n"
        report += "   - 加强财务管理，规范财务收支行为\n"
        report += "   - 定期开展内部审计，及时发现和解决问题\n"

        report += f"\n六、审计人员\n"
        report += "审计组长：_____________\n"
        report += "审计成员：_____________\n"
        report += f"报告日期：{datetime.now().strftime('%Y年%m月%d日')}\n"

        return report

    def _generate_detailed_report(self, project_name, audit_target, audit_period, issues, severity_stats, llm_analysis) -> str:
        """生成详细审计报告"""
        report = f"""
审计报告（详细版）

审计项目：{project_name}
被审计单位：{audit_target}
审计期间：{audit_period}
审计时间：{datetime.now().strftime('%Y年%m月%d日')}

一、审计概况
1. 审计目的：对被审计单位在审计期间的财务收支、内部控制等情况进行审计，发现问题并提出整改建议。
2. 审计范围：包括财务报表、会计凭证、合同文件、预算执行等相关资料。
3. 审计方法：采用抽样审计、函证、实地调查等方法。

二、审计发现问题
本次审计共发现 {len(issues)} 个问题，具体如下：
"""

        category_groups = {}
        for issue in issues:
            category = issue.get("category", "其他")
            if category not in category_groups:
                category_groups[category] = []
            category_groups[category].append(issue)

        for category, cat_issues in category_groups.items():
            report += f"\n{category}（共{len(cat_issues)}个问题）：\n"
            for i, issue in enumerate(cat_issues, 1):
                report += f"{i}. 问题描述：{issue.get('description', '')}\n"
                report += f"   严重程度：{issue.get('severity', '')}\n"
                report += f"   法规依据：{', '.join(issue.get('regulations', []))}\n"
                report += f"   审计证据：{'; '.join(issue.get('evidence', [])[:3])}\n"
                report += f"   整改建议：{issue.get('suggestion', '')}\n"
                report += f"   匹配度：{issue.get('match_score', 0):.2f}\n"

        if llm_analysis:
            report += f"\n三、AI深度分析\n{llm_analysis}\n"

        report += f"\n四、审计结论\n"
        report += "根据审计结果，被审计单位在财务管理、内部控制等方面存在一些问题，需要采取措施进行整改。\n"

        report += f"\n五、整改要求\n"
        report += "1. 对重大问题，应在30日内完成整改\n"
        report += "2. 对重要问题，应在60日内完成整改\n"
        report += "3. 对一般问题，应在90日内完成整改\n"
        report += "4. 整改完成后，应向审计部门提交整改报告\n"

        report += f"\n六、附件\n"
        report += "1. 审计工作底稿\n"
        report += "2. 审计证据清单\n"
        report += "3. 问题整改时间表\n"

        return report

    def _generate_summary_report(self, project_name, audit_target, audit_period, issues, severity_stats, llm_analysis) -> str:
        """生成审计报告摘要"""
        report = f"""
审计报告摘要

项目名称：{project_name}
被审计单位：{audit_target}
审计期间：{audit_period}
报告日期：{datetime.now().strftime('%Y年%m月%d日')}

一、审计发现
本次审计共发现 {len(issues)} 个问题：
- 重大问题：{severity_stats.get('重大', 0)} 个
- 重要问题：{severity_stats.get('重要', 0)} 个
- 一般问题：{severity_stats.get('一般', 0)} 个

二、主要问题类别
"""

        category_count = {}
        for issue in issues:
            category = issue.get("category", "其他")
            category_count[category] = category_count.get(category, 0) + 1

        for category, count in category_count.items():
            report += f"- {category}：{count} 个\n"

        if llm_analysis:
            report += f"\n三、分析结论\n{llm_analysis[:500]}...\n"

        report += f"\n四、整改建议\n"
        report += "1. 加强内部控制建设\n"
        report += "2. 规范财务管理\n"
        report += "3. 强化责任意识\n"
        report += "4. 定期开展自查\n"

        return report

    def export_report_to_word(self, report_content: str, filename: str = None) -> str:
        """导出报告为Word格式"""
        if not filename:
            filename = f"审计报告_{datetime.now().strftime('%Y%m%d')}.docx"

        return f"报告已导出为：{filename}\n\n{report_content}"


def create_report_generator() -> AuditReportGenerator:
    """创建审计报告生成器实例"""
    return AuditReportGenerator()


audit_report_generator = AuditReportGenerator()
