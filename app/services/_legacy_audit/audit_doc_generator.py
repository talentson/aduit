from datetime import datetime
from typing import Any, Dict

from app.services._legacy_audit.doc_generator import DocumentGenerator


class AuditDocumentGenerator(DocumentGenerator):
    """审计文档生成器"""

    def generate_audit_report(self, report_data: Dict[str, Any], output_path: str):
        """生成审计报告"""
        self.add_title(report_data.get("title", "审计报告"))

        if "subtitle" in report_data:
            self.add_subtitle(report_data["subtitle"])

        self.add_heading("一、审计概况", level=2)
        self.add_paragraph(f"审计时间：{report_data.get('audit_time', '未知')}")
        self.add_paragraph(f"审计对象：{report_data.get('audit_object', '未知')}")
        self.add_paragraph(f"审计范围：{report_data.get('audit_scope', '未知')}")

        self.add_heading("二、审计发现", level=2)
        issues = report_data.get("issues", [])

        for i, issue in enumerate(issues, 1):
            self.add_heading(f"{i}. {issue.get('title', '问题')}", level=3)
            self.add_paragraph(f"问题描述：{issue.get('description', '无')}")
            self.add_paragraph(f"严重程度：{issue.get('severity', '无')}")
            self.add_paragraph(f"建议措施：{issue.get('suggestion', '无')}")

            if "evidence" in issue:
                self.add_heading(f"{i}.1 证据", level=4)
                for j, evidence in enumerate(issue["evidence"], 1):
                    self.add_paragraph(f"{j}. {evidence}")

        self.add_heading("三、审计结论", level=2)
        self.add_paragraph(report_data.get("conclusion", "无"))

        self.add_heading("四、建议", level=2)
        suggestions = report_data.get("suggestions", [])
        for i, suggestion in enumerate(suggestions, 1):
            self.add_paragraph(f"{i}. {suggestion}")

        self.add_footer()
        return self.save(output_path)

    def generate_audit_summary_report(self, data: Dict[str, Any], output_path: str):
        """生成审计摘要报告"""
        self.add_title("审计摘要报告")

        if "subtitle" in data:
            self.add_subtitle(data["subtitle"])

        self.add_heading("一、项目基本信息", level=2)
        self.add_paragraph(f"项目名称：{data.get('project_name', '未知')}")
        self.add_paragraph(f"审计对象：{data.get('audit_object', '未知')}")
        self.add_paragraph(f"审计期间：{data.get('audit_period', '未知')}")
        self.add_paragraph(f"审计时间：{data.get('audit_time', '未知')}")

        self.add_heading("二、审计发现概述", level=2)
        issues = data.get("issues", [])
        self.add_paragraph(
            f"共发现 {len(issues)} 个问题，其中重大问题 {sum(1 for i in issues if i.get('severity') == '重大')} 个，重要问题 {sum(1 for i in issues if i.get('severity') == '重要')} 个，一般问题 {sum(1 for i in issues if i.get('severity') == '一般')} 个。"
        )

        if issues:
            self.add_heading("三、主要问题", level=2)
            for i, issue in enumerate(issues[:5], 1):
                self.add_heading(f"{i}. {issue.get('title', '问题')}", level=3)
                self.add_paragraph(f"问题描述：{issue.get('description', '无')}")
                self.add_paragraph(f"严重程度：{issue.get('severity', '无')}")

        self.add_heading("四、审计建议", level=2)
        suggestions = data.get("suggestions", [])
        for i, suggestion in enumerate(suggestions, 1):
            self.add_paragraph(f"{i}. {suggestion}")

        self.add_footer()
        return self.save(output_path)

    def generate_audit整改方案(self, data: Dict[str, Any], output_path: str):
        """生成审计整改方案"""
        self.add_title("审计整改方案")

        if "subtitle" in data:
            self.add_subtitle(data["subtitle"])

        self.add_heading("一、整改目标", level=2)
        self.add_paragraph(data.get("整改目标", "无"))

        self.add_heading("二、整改任务", level=2)
        issues = data.get("issues", [])
        for i, issue in enumerate(issues, 1):
            self.add_heading(f"{i}. {issue.get('title', '问题')}", level=3)
            self.add_paragraph(f"问题描述：{issue.get('description', '无')}")
            self.add_paragraph(f"整改措施：{issue.get('rectification', '无')}")
            self.add_paragraph(f"责任部门：{issue.get('department', '无')}")
            self.add_paragraph(f"整改期限：{issue.get('deadline', '无')}")

        self.add_heading("三、整改保障措施", level=2)
        measures = data.get("保障措施", [])
        for i, measure in enumerate(measures, 1):
            self.add_paragraph(f"{i}. {measure}")

        self.add_footer()
        return self.save(output_path)

    def generate_custom_template(self, data: Dict[str, Any], output_path: str):
        """生成自定义模板文档"""
        template_name = data.get("template_name", "自定义文档")
        self.add_title(template_name)

        if "subtitle" in data:
            self.add_subtitle(data["subtitle"])

        sections = data.get("sections", [])
        for section in sections:
            if "heading" in section:
                level = section.get("level", 2)
                self.add_heading(section["heading"], level=level)
            if "content" in section:
                if isinstance(section["content"], list):
                    for item in section["content"]:
                        self.add_paragraph(item)
                else:
                    self.add_paragraph(section["content"])
            if "table" in section:
                table_data = section["table"].get("data", [])
                headers = section["table"].get("headers", [])
                if table_data and headers:
                    self.add_table(table_data, headers)

        self.add_footer()
        return self.save(output_path)

    def generate_audit_notification(self, data: Dict[str, Any], output_path: str):
        """生成审计通知书"""
        self.add_title("审计通知书")

        if "document_number" in data:
            self.add_paragraph(f"文号：{data['document_number']}", indent=False)

        self.add_paragraph(f"{data.get('audit_object', '被审计单位')}：")

        self.add_paragraph(
            f"根据《中华人民共和国审计法》规定，我单位决定对你单位进行审计。现将有关事项通知如下："
        )

        self.add_heading("一、审计范围和内容", level=2)
        self.add_paragraph(f"审计范围：{data.get('audit_scope', '未知')}")
        self.add_paragraph(f"审计内容：{data.get('audit_content', '未知')}")

        self.add_heading("二、审计时间", level=2)
        self.add_paragraph(
            f"自{data.get('start_date', '未知')}起，预计需要{data.get('duration', '未知')}个工作日。"
        )

        self.add_heading("三、审计组成员", level=2)
        team_members = data.get("team_members", [])
        for i, member in enumerate(team_members, 1):
            self.add_paragraph(f"{i}. {member}")

        self.add_heading("四、要求", level=2)
        self.add_paragraph("1. 请提供相关资料和必要的工作条件。")
        self.add_paragraph("2. 请及时提供真实、完整的财务会计资料。")
        self.add_paragraph("3. 请安排相关人员配合审计工作。")

        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计单位')}", indent=False)
        self.add_paragraph(
            f"{data.get('date', datetime.now().strftime('%Y年%m月%d日'))}", indent=False
        )

        self.add_footer()
        return self.save(output_path)

    def generate_audit_implementation_plan(self, data: Dict[str, Any], output_path: str):
        """生成审计实施方案"""
        self.add_title("审计实施方案")

        if "subtitle" in data:
            self.add_subtitle(data["subtitle"])

        self.add_heading("一、编制依据", level=2)
        self.add_paragraph("根据《中华人民共和国审计法》和相关审计准则。")

        self.add_heading("二、审计目标", level=2)
        self.add_paragraph(data.get("audit_objective", "无"))

        self.add_heading("三、审计范围", level=2)
        self.add_paragraph(f"时间范围：{data.get('time_scope', '未知')}")
        self.add_paragraph(f"空间范围：{data.get('space_scope', '未知')}")

        self.add_heading("四、审计内容和重点", level=2)
        audit_contents = data.get("audit_contents", [])
        for i, content in enumerate(audit_contents, 1):
            self.add_heading(f"{i}. {content.get('title', '内容')}", level=3)
            self.add_paragraph(content.get("description", "无"))

        self.add_heading("五、审计方法", level=2)
        self.add_paragraph(data.get("audit_method", "无"))

        self.add_heading("六、审计步骤和时间安排", level=2)
        schedule = data.get("schedule", [])
        for i, step in enumerate(schedule, 1):
            self.add_paragraph(
                f"{i}. {step.get('stage', '阶段')}：{step.get('time', '未知')} - {step.get('content', '无')}"
            )

        self.add_heading("七、审计组成员及分工", level=2)
        team = data.get("team", [])
        for member in team:
            self.add_paragraph(
                f"{member.get('name', '姓名')}：{member.get('responsibility', '职责')}"
            )

        self.add_heading("八、工作要求", level=2)
        requirements = data.get("requirements", [])
        for i, req in enumerate(requirements, 1):
            self.add_paragraph(f"{i}. {req}")

        self.add_footer()
        return self.save(output_path)

    def generate_audit_evidence(self, data: Dict[str, Any], output_path: str):
        """生成审计取证单"""
        self.add_title("审计取证单")

        info_table = [
            ["审计项目", data.get("project_name", "未知")],
            ["被审计单位", data.get("audit_object", "未知")],
            ["取证事项", data.get("evidence_item", "未知")],
            ["取证时间", data.get("evidence_time", datetime.now().strftime("%Y年%m月%d日"))],
            ["取证地点", data.get("evidence_location", "未知")],
            ["取证方法", data.get("evidence_method", "未知")],
        ]
        self.add_table(info_table, ["项目", "内容"])

        self.add_heading("一、取证内容", level=2)
        content = data.get("content", "无")
        self.add_paragraph(content)

        self.add_heading("二、附件", level=2)
        attachments = data.get("attachments", [])
        for i, attachment in enumerate(attachments, 1):
            self.add_paragraph(f"{i}. {attachment}")

        self.add_paragraph("")
        self.add_paragraph("审计人员（签字）：____________________", indent=False)
        self.add_paragraph("日期：____________________", indent=False)
        self.add_paragraph("")
        self.add_paragraph("被审计单位意见：____________________", indent=False)
        self.add_paragraph("负责人（签字）：____________________", indent=False)
        self.add_paragraph("日期：____________________", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_audit_working_paper(self, data: Dict[str, Any], output_path: str):
        """生成审计工作底稿"""
        self.add_title("审计工作底稿")

        info_table = [
            ["审计项目", data.get("project_name", "未知")],
            ["被审计单位", data.get("audit_object", "未知")],
            ["审计事项", data.get("audit_item", "未知")],
            ["审计人员", data.get("auditor", "未知")],
            ["审计时间", data.get("audit_time", datetime.now().strftime("%Y年%m月%d日"))],
            ["复核人员", data.get("reviewer", "未知")],
            ["复核时间", data.get("review_time", "")],
        ]
        self.add_table(info_table, ["项目", "内容"])

        self.add_heading("一、审计过程", level=2)
        process = data.get("audit_process", "无")
        self.add_paragraph(process)

        self.add_heading("二、审计发现", level=2)
        findings = data.get("findings", [])
        for i, finding in enumerate(findings, 1):
            self.add_paragraph(f"{i}. {finding}")

        self.add_heading("三、审计结论", level=2)
        conclusion = data.get("conclusion", "无")
        self.add_paragraph(conclusion)

        self.add_heading("四、附件", level=2)
        attachments = data.get("attachments", [])
        for i, attachment in enumerate(attachments, 1):
            self.add_paragraph(f"{i}. {attachment}")

        self.add_footer()
        return self.save(output_path)

    def generate_audit_decision(self, data: Dict[str, Any], output_path: str):
        """生成审计决定书"""
        self.add_title("审计决定书")

        if "document_number" in data:
            self.add_paragraph(f"文号：{data['document_number']}", indent=False)

        self.add_paragraph(f"{data.get('audit_object', '被审计单位')}：")

        self.add_paragraph(
            f"根据《中华人民共和国审计法》的规定，我单位对你单位进行了审计，现作出如下审计决定："
        )

        self.add_heading("一、审计发现的问题", level=2)
        issues = data.get("issues", [])
        for i, issue in enumerate(issues, 1):
            self.add_paragraph(f"{i}. {issue.get('description', '无')}")

        self.add_heading("二、审计处理决定", level=2)
        decisions = data.get("decisions", [])
        for i, decision in enumerate(decisions, 1):
            self.add_paragraph(f"{i}. {decision}")

        self.add_heading("三、执行要求", level=2)
        self.add_paragraph(
            "1. 你单位应当自收到本决定之日起30日内执行完毕，并将执行结果书面报告我单位。"
        )
        self.add_paragraph(
            "2. 如对本决定不服，可以在收到本决定之日起60日内，向本级人民政府或者上一级审计机关申请复议。"
        )

        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计单位')}", indent=False)
        self.add_paragraph(
            f"{data.get('date', datetime.now().strftime('%Y年%m月%d日'))}", indent=False
        )

        self.add_footer()
        return self.save(output_path)

    def generate_audit_transfer(self, data: Dict[str, Any], output_path: str):
        """生成审计移送处理书"""
        self.add_title("审计移送处理书")

        if "document_number" in data:
            self.add_paragraph(f"文号：{data['document_number']}", indent=False)

        self.add_paragraph(f"{data.get('transfer_to', '移送单位')}：")

        self.add_paragraph(
            f"根据《中华人民共和国审计法》的规定，我单位在对{data.get('audit_object', '被审计单位')}进行审计时，发现以下问题需要移送你单位处理："
        )

        self.add_heading("一、移送事项", level=2)
        transfer_items = data.get("transfer_items", [])
        for i, item in enumerate(transfer_items, 1):
            self.add_heading(f"{i}. {item.get('title', '事项')}", level=3)
            self.add_paragraph(f"问题描述：{item.get('description', '无')}")
            self.add_paragraph(f"相关证据：{item.get('evidence', '无')}")

        self.add_heading("二、移送依据", level=2)
        self.add_paragraph(data.get("transfer_basis", "根据相关法律法规的规定"))

        self.add_heading("三、附件", level=2)
        attachments = data.get("attachments", [])
        for i, attachment in enumerate(attachments, 1):
            self.add_paragraph(f"{i}. {attachment}")

        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计单位')}", indent=False)
        self.add_paragraph(
            f"{data.get('date', datetime.now().strftime('%Y年%m月%d日'))}", indent=False
        )

        self.add_footer()
        return self.save(output_path)

    def generate_audit_work_plan(self, data: Dict[str, Any], output_path: str):
        """生成审计工作方案"""
        self.add_title("审计工作方案")

        if "subtitle" in data:
            self.add_subtitle(data["subtitle"])

        self.add_heading("一、编制依据", level=2)
        self.add_paragraph("根据年度审计工作计划和相关要求。")

        self.add_heading("二、审计目标", level=2)
        self.add_paragraph(data.get("audit_objective", "无"))

        self.add_heading("三、审计范围", level=2)
        self.add_paragraph(f"被审计单位：{data.get('audit_object', '未知')}")
        self.add_paragraph(f"审计期间：{data.get('audit_period', '未知')}")

        self.add_heading("四、审计内容和重点", level=2)
        audit_contents = data.get("audit_contents", [])
        for i, content in enumerate(audit_contents, 1):
            self.add_heading(f"{i}. {content.get('title', '内容')}", level=3)
            self.add_paragraph(content.get("description", "无"))

        self.add_heading("五、审计组织和分工", level=2)
        team = data.get("team", [])
        for member in team:
            self.add_paragraph(
                f"{member.get('name', '姓名')}：{member.get('responsibility', '职责')}"
            )

        self.add_heading("六、审计时间安排", level=2)
        schedule = data.get("schedule", [])
        for i, step in enumerate(schedule, 1):
            self.add_paragraph(f"{i}. {step.get('stage', '阶段')}：{step.get('time', '未知')}")

        self.add_heading("七、审计要求", level=2)
        requirements = data.get("requirements", [])
        for i, req in enumerate(requirements, 1):
            self.add_paragraph(f"{i}. {req}")

        self.add_footer()
        return self.save(output_path)

    def generate_audit_issue_list(self, data: Dict[str, Any], output_path: str):
        """生成审计发现问题情况表"""
        self.add_title("审计发现问题情况表")

        self.add_paragraph(f"被审计单位：{data.get('audit_object', '_______________')}")
        self.add_paragraph(f"审计项目：{data.get('project_name', '_______________')}")
        self.add_paragraph(f"审计期间：{data.get('audit_period', '_______________')}")

        self.add_paragraph("")

        issues = data.get("issues", [])

        if not issues:
            self.add_paragraph("本次审计未发现需要整改的问题。")
            self.add_footer()
            return self.save(output_path)

        self.add_heading(f"共发现 {len(issues)} 个问题", level=2)

        for idx, issue in enumerate(issues, 1):
            self.add_heading(f"问题{idx}：{issue.get('title', '')}", level=3)

            info_items = [
                ["问题类别", issue.get("category", "")],
                ["严重程度", issue.get("severity", "")],
                ["涉及金额", f"{issue.get('amount', '')} 万元" if issue.get("amount") else ""],
            ]
            self.add_table(info_items, ["项目", "内容"])

            self.add_paragraph(f"问题描述：{issue.get('description', '')}")

            if issue.get("evidence"):
                self.add_paragraph(f"审计证据：{issue.get('evidence', '')}")

            if issue.get("regulation"):
                self.add_paragraph(f"定性依据：{issue.get('regulation', '')}")

            rect_type = issue.get("rectification_type", "")
            if not rect_type:
                severity = issue.get("severity", "")
                if severity == "重大":
                    rect_type = "立行立改"
                elif severity == "重要":
                    rect_type = "分阶段整改"
                else:
                    rect_type = "持续整改"

            self.add_paragraph(f"整改类型：{rect_type}")
            self.add_paragraph(f"整改要求：{issue.get('suggestion', '')}")
            self.add_paragraph(f"整改时限：{issue.get('deadline', '')}")

            if issue.get("responsibility"):
                self.add_paragraph(f"责任界定：{issue.get('responsibility', '')}")

            self.add_paragraph("")

        summary = data.get("summary", "")
        if summary:
            self.add_heading("问题汇总", level=2)
            self.add_paragraph(summary)

        self.add_footer()
        return self.save(output_path)
