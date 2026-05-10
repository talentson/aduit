from typing import Any, Dict

from app.services.document.base import DocumentGenerator


class WorkingDocMixin(DocumentGenerator):
    """Document generation mixin: working document-type documents."""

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

    def generate_audit_implementation_plan(self, data: Dict[str, Any], output_path: str):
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
        self.add_title("审计取证单")

        info_table = [
            ["审计项目", data.get("project_name", "未知")],
            ["被审计单位", data.get("audit_object", "未知")],
            ["取证事项", data.get("evidence_item", "未知")],
            ["取证时间", data.get("evidence_time", "未知")],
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
        self.add_title("审计工作底稿")

        info_table = [
            ["审计项目", data.get("project_name", "未知")],
            ["被审计单位", data.get("audit_object", "未知")],
            ["审计事项", data.get("audit_item", "未知")],
            ["审计人员", data.get("auditor", "未知")],
            ["审计时间", data.get("audit_time", "未知")],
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

    def generate_audit_work_plan(self, data: Dict[str, Any], output_path: str):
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
