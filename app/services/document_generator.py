import datetime
from typing import Any, Dict, List

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


class DocumentGenerator:
    def __init__(self):
        self.document = Document()
        self._setup_document_style()

    def _setup_document_style(self):
        sections = self.document.sections
        for section in sections:
            section.top_margin = Inches(1.5)
            section.bottom_margin = Inches(1.5)
            section.left_margin = Inches(2.5)
            section.right_margin = Inches(2.5)

        style = self.document.styles["Normal"]
        font = style.font
        font.name = "仿宋"
        font.size = Pt(12)
        font._element.rPr.rFonts.set(qn("w:eastAsia"), "仿宋")

    def add_title(self, title: str):
        title_paragraph = self.document.add_heading(title, 0)
        title_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = title_paragraph.runs[0]
        run.font.name = "华文中宋"
        run.font.size = Pt(22)
        run.font._element.rPr.rFonts.set(qn("w:eastAsia"), "华文中宋")
        run.font.bold = True
        self.document.add_paragraph()

    def add_subtitle(self, subtitle: str):
        subtitle_paragraph = self.document.add_heading(subtitle, level=1)
        subtitle_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = subtitle_paragraph.runs[0]
        run.font.name = "黑体"
        run.font.size = Pt(16)
        run.font._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
        run.font.bold = True
        self.document.add_paragraph()

    def add_heading(self, text: str, level: int = 2):
        if level < 2:
            level = 2
        elif level > 5:
            level = 5

        heading_paragraph = self.document.add_heading(text, level=level)
        run = heading_paragraph.runs[0]

        if level == 2:
            run.font.name = "黑体"
            run.font.size = Pt(14)
            run.font._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
        elif level == 3:
            run.font.name = "楷体"
            run.font.size = Pt(12)
            run.font._element.rPr.rFonts.set(qn("w:eastAsia"), "楷体")
        else:
            run.font.name = "仿宋"
            run.font.size = Pt(12)
            run.font._element.rPr.rFonts.set(qn("w:eastAsia"), "仿宋")

        run.font.bold = True

    def add_paragraph(self, text: str, indent: bool = True):
        paragraph = self.document.add_paragraph()
        if indent:
            paragraph.paragraph_format.first_line_indent = Inches(0.5)

        run = paragraph.add_run(text)
        run.font.name = "仿宋"
        run.font.size = Pt(12)
        run.font._element.rPr.rFonts.set(qn("w:eastAsia"), "仿宋")

    def add_table(self, data: List[List[str]], headers: List[str]):
        table = self.document.add_table(rows=1, cols=len(headers))
        hdr_cells = table.rows[0].cells

        for i, header in enumerate(headers):
            hdr_cells[i].text = header
            hdr_run = hdr_cells[i].paragraphs[0].runs[0]
            hdr_run.font.name = "黑体"
            hdr_run.font.size = Pt(12)
            hdr_run.font._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
            hdr_run.font.bold = True
            hdr_cells[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

        for row_data in data:
            row_cells = table.add_row().cells
            for i, cell_data in enumerate(row_data):
                row_cells[i].text = str(cell_data)
                cell_run = row_cells[i].paragraphs[0].runs[0]
                cell_run.font.name = "仿宋"
                cell_run.font.size = Pt(12)
                cell_run.font._element.rPr.rFonts.set(qn("w:eastAsia"), "仿宋")
                row_cells[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

        table.style = "Table Grid"

    def add_quote(self, text: str):
        paragraph = self.document.add_paragraph()
        paragraph.paragraph_format.left_indent = Inches(1.0)
        paragraph.paragraph_format.right_indent = Inches(1.0)

        run = paragraph.add_run(text)
        run.font.name = "仿宋"
        run.font.size = Pt(12)
        run.font._element.rPr.rFonts.set(qn("w:eastAsia"), "仿宋")
        run.font.italic = True

    def add_footer(self, text: str = None):
        for section in self.document.sections:
            footer = section.footer
            paragraph = footer.add_paragraph()
            if text:
                paragraph.text = text
            else:
                paragraph.text = f"生成日期：{datetime.datetime.now().strftime('%Y年%m月%d日')}"
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = paragraph.runs[0]
            run.font.name = "仿宋"
            run.font.size = Pt(10)
            run.font._element.rPr.rFonts.set(qn("w:eastAsia"), "仿宋")

    def save(self, filename: str):
        self.document.save(filename)
        return filename


class AuditDocumentGenerator(DocumentGenerator):
    def generate_audit_report(self, report_data: Dict[str, Any], output_path: str):
        """生成符合《国家审计准则》的审计报告"""
        self.add_title(report_data.get("title", "审计报告"))

        if "subtitle" in report_data:
            self.add_subtitle(report_data["subtitle"])

        # 审计概况
        self.add_heading("一、审计概况", level=2)
        self.add_paragraph(f"审计时间：{report_data.get('audit_time', '未知')}")
        self.add_paragraph(f"审计对象：{report_data.get('audit_object', '未知')}")
        self.add_paragraph(f"审计范围：{report_data.get('audit_scope', '未知')}")
        self.add_paragraph(f"审计依据：《中华人民共和国审计法》及其实施条例、《国家审计准则》")

        # 审计发现
        self.add_heading("二、审计发现的主要问题", level=2)
        issues = report_data.get("issues", [])

        if not issues:
            self.add_paragraph("经审计，未发现重大违规问题。")
        else:
            for i, issue in enumerate(issues, 1):
                issue_name = issue.get("name", issue.get("title", "问题"))
                self.add_heading(f"{i}. {issue_name}", level=3)
                self.add_paragraph(f"问题描述：{issue.get('description', '无')}")
                self.add_paragraph(f"严重程度：{issue.get('severity', '一般')}")
                if issue.get('amount'):
                    self.add_paragraph(f"涉及金额：{issue.get('amount')}")
                if issue.get('category'):
                    self.add_paragraph(f"问题类别：{issue.get('category')}")
                
                # 法依据
                if issue.get('regulation_basis'):
                    self.add_heading(f"{i}.1 定性依据", level=4)
                    for j, basis in enumerate(issue['regulation_basis'], 1):
                        self.add_paragraph(f"{j}. {basis}")
                
                # 处理处罚建议
                if issue.get('handling_basis'):
                    self.add_heading(f"{i}.2 处理建议", level=4)
                    for j, handling in enumerate(issue['handling_basis'], 1):
                        self.add_paragraph(f"{j}. {handling}")
                
                # 法分析
                if issue.get('legal_analysis'):
                    self.add_heading(f"{i}.3 法分析", level=4)
                    self.add_paragraph(issue['legal_analysis'])

        # 审计评价
        self.add_heading("三、审计评价", level=2)
        self.add_paragraph(report_data.get("conclusion", "无"))

        # 审计建议
        self.add_heading("四、审计建议", level=2)
        suggestions = report_data.get("suggestions", [])
        if suggestions:
            for i, suggestion in enumerate(suggestions, 1):
                self.add_paragraph(f"{i}. {suggestion}")
        else:
            self.add_paragraph("建议被审计单位进一步加强内部控制，完善财务管理制度，确保各项经济活动合法合规。")

        # 被审计单位意见
        self.add_heading("五、被审计单位意见", level=2)
        self.add_paragraph("（待被审计单位反馈）")

        # 审计组信息
        self.add_heading("六、审计组信息", level=2)
        self.add_paragraph("审计组长：____________________")
        self.add_paragraph("日期：____________________")
        self.add_paragraph("主审：____________________")
        self.add_paragraph("日期：____________________")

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
            for i, issue in enumerate(issues[:5], 1):  # 只显示前5个问题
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

        # 处理自定义内容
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
        self.add_title("审计通知书")

        # 文号
        if "document_number" in data:
            self.add_paragraph(f"文号：{data['document_number']}", indent=False)

        # 被审计单位
        self.add_paragraph(f"{data.get('audit_object', '被审计单位')}：")

        # 正文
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

        # 落款
        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计单位')}", indent=False)
        self.add_paragraph(
            f"{data.get('date', datetime.datetime.now().strftime('%Y年%m月%d日'))}", indent=False
        )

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

        # 基本信息
        info_table = [
            ["审计项目", data.get("project_name", "未知")],
            ["被审计单位", data.get("audit_object", "未知")],
            ["取证事项", data.get("evidence_item", "未知")],
            [
                "取证时间",
                data.get("evidence_time", datetime.datetime.now().strftime("%Y年%m月%d日")),
            ],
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

        # 签字部分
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

        # 基本信息
        info_table = [
            ["审计项目", data.get("project_name", "未知")],
            ["被审计单位", data.get("audit_object", "未知")],
            ["审计事项", data.get("audit_item", "未知")],
            ["审计人员", data.get("auditor", "未知")],
            ["审计时间", data.get("audit_time", datetime.datetime.now().strftime("%Y年%m月%d日"))],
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
        self.add_title("审计决定书")

        # 文号
        if "document_number" in data:
            self.add_paragraph(f"文号：{data['document_number']}", indent=False)

        # 被审计单位
        self.add_paragraph(f"{data.get('audit_object', '被审计单位')}：")

        # 正文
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

        # 落款
        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计单位')}", indent=False)
        self.add_paragraph(
            f"{data.get('date', datetime.datetime.now().strftime('%Y年%m月%d日'))}", indent=False
        )

        self.add_footer()
        return self.save(output_path)

    def generate_audit_transfer(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计移送处理书")

        # 文号
        if "document_number" in data:
            self.add_paragraph(f"文号：{data['document_number']}", indent=False)

        # 移送单位
        self.add_paragraph(f"{data.get('transfer_to', '移送单位')}：")

        # 正文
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

        # 落款
        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计单位')}", indent=False)
        self.add_paragraph(
            f"{data.get('date', datetime.datetime.now().strftime('%Y年%m月%d日'))}", indent=False
        )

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

    def generate_economic_responsibility_notification(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计通知书")

        if "committee_office" in data:
            self.add_paragraph(data["committee_office"], indent=False)

        if "document_number" in data:
            self.add_paragraph(f"*审（委）办经责通〔20**〕**号", indent=False)

        leader_position = data.get("leader_position", "被审计领导干部所在单位及职务")
        leader_name = data.get("leader_name", "同志")
        self.add_heading(f"关于开展（{leader_position}）\n{leader_name}经济责任审计的通知", level=2)

        self.add_paragraph(
            f"{data.get('leader_name', '同志')}并{data.get('unit_name', '被审计领导干部所在单位')}："
        )

        self.add_paragraph(
            "根据《中华人民共和国审计法》第五十八条和中共中央办公厅、国务院办公厅《党政主要领导干部和国有企事业单位主要领导人员经济责任审计规定》，经***审计委员会批准，***审计委员会办公室、***（审计机关全称）派出审计组，自20**年**月**日起，对***同志开展经济责任审计，重大事项将追溯到相关年度或延伸审计有关单位。请予以配合，并提供有关资料（包括电子数据资料）和必要的工作条件。***同志及***（被审计领导干部所在单位）应当对所提供资料的及时性、真实性和完整性负责，并作出书面承诺。"
        )

        self.add_heading("审计组", level=2)
        self.add_paragraph(
            "审计组由***（审计项目实施单位）人员组成，审计组组长由***担任，副组长由***担任，成员包括***（现场负责人）、***（主审）、***、***、*** 。"
        )

        self.add_heading("附件", level=2)
        self.add_paragraph("*********")

        self.add_paragraph("")
        self.add_paragraph(
            f"（**审计委员会办公室署名及印章）  （审计机关署名及印章）", indent=False
        )
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_natural_resources_notification(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计通知书")

        if "committee_office" in data:
            self.add_paragraph(data["committee_office"], indent=False)

        if "document_number" in data:
            self.add_paragraph(f"*审（委）办资环通〔20**〕**号", indent=False)

        leader_position = data.get("leader_position", "被审计领导干部所在单位及职务")
        leader_name = data.get("leader_name", "同志")
        self.add_heading(
            f"关于开展（{leader_position}）\n{leader_name}自然资源资产离任（任中）审计的通知",
            level=2,
        )

        self.add_paragraph(
            f"{data.get('leader_name', '同志')}并{data.get('unit_name', '被审计领导干部所在单位')}："
        )

        self.add_paragraph(
            "根据《中华人民共和国审计法》第五十八条和中共中央办公厅、国务院办公厅《领导干部自然资源资产离任审计规定（试行）》，经***审计委员会批准，***审计委员会办公室、***（审计机关全称）派出审计组，自20**年**月**日起，对***同志开展自然资源资产离任（任中）审计，重大事项将追溯到相关年度或延伸审计有关单位。请予以配合，并提供有关资料（包括电子数据资料）和必要的工作条件。***同志及***（被审计领导干部所在单位）应当对所提供资料的及时性、真实性和完整性负责，并作出书面承诺。"
        )

        self.add_heading("审计组", level=2)
        self.add_paragraph(
            "审计组由***（审计项目实施单位）人员组成，审计组组长由***担任，副组长由***担任，成员包括***（现场负责人）、***（主审）、***、***、*** 。"
        )

        self.add_heading("附件", level=2)
        self.add_paragraph("*********")

        self.add_paragraph("")
        self.add_paragraph(
            f"（**审计委员会办公室署名及印章）  （审计机关署名及印章）", indent=False
        )
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_special_survey_notification(self, data: Dict[str, Any], output_path: str):
        self.add_title("专项审计调查通知书")

        if "document_number" in data:
            self.add_paragraph(f"*审**调〔20**〕**号", indent=False)

        self.add_paragraph(f"{data.get('audit_unit', '审计机关全称')}")

        project_name = data.get("project_name", "项目名称")
        self.add_heading(f"关于对{project_name}进行\n专项审计调查的通知", level=2)

        self.add_paragraph(f"{data.get('unit_name', '主送单位')}：")

        self.add_paragraph(
            "根据《中华人民共和国审计法》第二十九条的规定，我署（厅、局、办）派出专项审计调查组，自20**年**月**日起，对你单位***进行专项审计调查，必要时将追溯到相关年度或者延伸调查有关单位。请予以配合，并提供有关资料（包括电子数据资料）和必要的工作条件。你单位负责人应当对本单位提供资料的及时性、真实性和完整性负责，并作出书面承诺。"
        )

        self.add_heading("专项审计调查组", level=2)
        self.add_paragraph(
            "专项审计调查组由***（审计项目实施单位）人员组成，组长由***担任，副组长由***担任，成员包括***（现场负责人）、***（主审）、***、***、*** 。"
        )

        self.add_heading("附件", level=2)
        self.add_paragraph("*********")

        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计机关署名及印章')}", indent=False)
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_account_query_notice(self, data: Dict[str, Any], output_path: str):
        self.add_title("协助查询单位账户通知书")

        if "document_number" in data:
            self.add_paragraph(f"*审*查〔****〕*号", indent=False)

        self.add_paragraph(f"签发人：", indent=False)
        self.add_paragraph("")
        self.add_paragraph("_______________：")

        self.add_paragraph(
            "我署（厅、局、办）在对***（被审计单位）进行审计过程中，发现***（单位）在你***设有***账户。现根据《中华人民共和国审计法》第三十七条的规定，由我署（厅、局、办）（或者委托****）对该账户进行查询，请予协助、配合，并提供有关资料。"
        )

        self.add_heading("账户信息", level=2)
        info_table = [
            ["账户名称", data.get("account_name", "_______________")],
            ["开户金融机构名称", data.get("bank_name", "_______________")],
            ["账号", data.get("account_number", "_______________")],
            ["查询内容", data.get("query_content", "_______________")],
            ["查询人", data.get("query_person", "_______________")],
        ]
        self.add_table(info_table, ["项目", "内容"])

        self.add_paragraph("")
        self.add_paragraph(
            "执行查询任务时，应当由两名以上审计人员参加，并同时出示协助查询通知书、审计人员的工作证件和审计通知书复印件。三件缺一，此件无效。"
        )

        self.add_paragraph(
            "以上协助查询事项，请你单位及有关工作人员依法严格保密。否则，将依法提请相关部门追究法律责任。"
        )

        self.add_paragraph("")
        self.add_paragraph("金融机构盖章或者主管人员签名确认：", indent=False)
        self.add_paragraph("                                     *年*月*日", indent=False)

        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计机关署名及印章')}", indent=False)
        self.add_paragraph(f"{data.get('date', '*年*月*日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_deposit_query_notice(self, data: Dict[str, Any], output_path: str):
        self.add_title("协助查询单位、个人存款通知书")

        if "document_number" in data:
            self.add_paragraph(f"*审*查〔****〕*号", indent=False)

        self.add_paragraph(f"签发人：", indent=False)
        self.add_paragraph("")
        self.add_paragraph("_______________：")

        self.add_paragraph(
            "我署（厅、局、办）在对***（被审计单位）进行审计过程中，根据相关证据，认定***（单位）违反国家规定将公款转入***（单位、个人）账户。现根据《中华人民共和国审计法》第三十七条的规定，由我署（厅、局、办）（或者委托****）对与审计事项相关的存款进行查询，请予协助、配合，并提供有关资料。"
        )

        self.add_heading("账户信息", level=2)
        info_table = [
            ["账户名称或者存款人姓名", data.get("account_name", "_______________")],
            ["开户金融机构名称", data.get("bank_name", "_______________")],
            ["账号或者存款人身份证件号码", data.get("account_number", "_______________")],
            ["查询内容", data.get("query_content", "_______________")],
            ["查询人", data.get("query_person", "_______________")],
        ]
        self.add_table(info_table, ["项目", "内容"])

        self.add_paragraph("")
        self.add_paragraph(
            "执行查询任务时，应当由两名以上审计人员参加，并同时出示协助查询通知书、审计人员的工作证件和审计通知书复印件。三件缺一，此件无效。"
        )

        self.add_paragraph(
            "以上协助查询事项，请你单位及有关工作人员依法严格保密。否则，将依法提请相关部门追究法律责任。"
        )

        self.add_paragraph("")
        self.add_paragraph("金融机构盖章或者主管人员签名确认：", indent=False)
        self.add_paragraph("                                     *年*月*日", indent=False)

        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计机关署名及印章')}", indent=False)
        self.add_paragraph(f"{data.get('date', '*年*月*日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_seal_notice(self, data: Dict[str, Any], output_path: str):
        self.add_title("封存通知书")

        if "document_number" in data:
            self.add_paragraph(f"*审*封〔****〕*号", indent=False)

        self.add_paragraph(f"签发人：", indent=False)
        self.add_paragraph("")
        self.add_paragraph("_______________：")

        self.add_paragraph(
            f"根据《中华人民共和国审计法》第三十八条的规定，我署（厅、局、办）决定自{data.get('start_date', '20**年**月**日')}至{data.get('end_date', '20**年**月**日')}，对你单位的***（详见封存清单）予以封存。"
        )

        self.add_paragraph("")
        self.add_paragraph(
            "本通知自送达之日起生效。如果对本通知不服，可以在本通知送达之日起60日内，向******申请行政复议；或者在本通知送达之日起6个月内，向******提起行政诉讼。"
        )

        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计机关署名及印章')}", indent=False)
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_economic_responsibility_report(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计报告")

        if "committee_office" in data:
            self.add_paragraph(data["committee_office"], indent=False)

        if "document_number" in data:
            self.add_paragraph(f"*审（委）办经责报〔20**〕**号", indent=False)

        info_table = [
            ["被审计单位", data.get("audit_unit_name", "_______________")],
            ["被审计领导干部（人员）", data.get("leader_name", "_______________")],
            ["审计项目", data.get("project_name", "_______________")],
        ]
        self.add_table(info_table, ["项目", "内容"])

        self.add_paragraph(
            "根据《中华人民共和国审计法》第五十八条和中共中央办公厅、国务院办公厅《党政主要领导干部和国有企事业单位主要领导人员经济责任审计规定》，经***审计委员会批准，***审计委员会办公室、***（审计机关全称）派出审计组于****年**月至**月，对***同志担任***（被审计单位）***（职务）期间经济责任履行情况进行了审计，重点审计了***（被审计单位）本级（总部/总行）、****等**个***（所辖地区或所属部门、下级单位或企业等），对重要事项进行了必要的延伸和追溯。***同志和***（被审计单位）对其提供资料的及时性、真实性、完整性负责，并对此作出书面承诺。***审计委员会办公室、***（审计机关全称）的责任是依法独立实施审计并出具审计报告。"
        )

        self.add_heading("一、被审计单位基本情况", level=2)
        self.add_paragraph(
            "*******************************************************************************************************"
        )

        self.add_heading("二、履行经济责任所做的主要工作和总体评价", level=2)
        self.add_paragraph(
            "***同志自****年**月以来担任***（职务），负责***工作，具体分管****工作。***同志任职期间，在履行经济责任方面主要做了以下工作："
        )
        self.add_paragraph("（一）********************************。")
        self.add_paragraph("（二）********************************。")
        self.add_paragraph("（三）********************************。")

        self.add_paragraph(
            "从审计情况看，***同志任职期间，******，******，******，较好地履行了经济责任。在本次审计范围内，未发现***同志本人在公共资金、国有资产和国有资源管理分配使用中存在违反廉洁从政（业）规定的问题。本次审计也发现，***同志在履行经济责任中存在一些不足和问题，需进一步改进。"
        )

        self.add_heading("三、审计发现的主要问题和责任认定", level=2)

        self.add_heading("（一）贯彻执行党和国家重大经济方针政策和决策部署方面。", level=3)
        self.add_paragraph(
            "***同志任职期间，****（被审计单位）********。审计发现，在***、***等方面存在***个政策执行不够到位的问题。具体如下："
        )
        self.add_paragraph("1．************************************。")
        self.add_paragraph("2．************************************。")
        self.add_paragraph("3．************************************。")

        self.add_heading("（二）***********************方面。", level=3)
        self.add_paragraph("************************************。")

        self.add_heading("（三）***********************方面。", level=3)
        self.add_paragraph("************************************。")

        self.add_heading("（四）***********************方面。", level=3)
        self.add_paragraph("************************************。")

        self.add_heading("（五）落实党风廉政建设责任和遵守廉洁从政（业）规定方面。", level=3)
        self.add_paragraph("************************************。")

        self.add_heading("（六）以往审计发现问题的整改方面。", level=3)
        self.add_paragraph("************************************。")

        self.add_heading("四、审计建议", level=2)
        self.add_paragraph("（一）************************************。")
        self.add_paragraph("（二）************************************。")
        self.add_paragraph("（三）************************************。")

        self.add_paragraph(
            "本次审计发现问题的具体情况、整改要求，详见《审计发现问题情况表》（附件）。****（被审计单位）和***同志应组织有关单位，切实抓好审计发现问题的整改，建章立制、堵塞漏洞。请在收到本报告之日起**日内将整改结果、整改工作安排及相关材料函告****审计委员会办公室、***（审计机关全称）。"
        )

        self.add_paragraph("")
        self.add_paragraph(
            "***同志如果对本报告有异议，可以自收到本报告之日起30日内，向****审计委员会办公室申诉。"
        )

        self.add_paragraph("")
        self.add_paragraph("附件：审计发现问题情况表")
        self.add_paragraph("")
        self.add_paragraph(f"（**审计委员会办公室署名及印章）  （审计机关署名及印章）")
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_economic_responsibility_result_report(
        self, data: Dict[str, Any], output_path: str
    ):
        self.add_title("经济责任审计结果报告")

        if "committee_office" in data:
            self.add_paragraph(data["committee_office"], indent=False)

        if "document_number" in data:
            self.add_paragraph(f"*审（委）办经责结报〔20**〕**号", indent=False)

        info_table = [
            ["被审计单位", data.get("audit_unit_name", "_______________")],
            ["被审计领导干部（人员）", data.get("leader_name", "_______________")],
            ["审计项目", data.get("project_name", "_______________")],
        ]
        self.add_table(info_table, ["项目", "内容"])

        self.add_paragraph(
            "经****审计委员会批准，****审计委员会办公室、****（审计机关全称）派出审计组，自****年**月至**月对***同志****年**月至****年**月任****（被审计单位）****（职务）期间经济责任履行情况进行了审计。***同志任职期间负责***工作，具体分管****工作。现将审计结果报告如下："
        )

        self.add_heading("一、履行经济责任所做的主要工作和总体评价", level=2)
        self.add_paragraph("***同志任职期间，主要做了以下工作：")
        self.add_paragraph("（一）********************************。")
        self.add_paragraph("（二）********************************。")
        self.add_paragraph("（三）********************************。")

        self.add_paragraph(
            "从审计情况看，***同志任职期间，******，******，******，较好地履行了经济责任。在本次审计范围内，未发现***同志本人在公共资金、国有资产和国有资源管理分配使用中存在违反廉洁从政（业）规定的问题。本次审计也发现，***同志在履行经济责任中存在一些不足和问题，需进一步改进。"
        )

        self.add_heading("二、审计发现的主要问题和责任认定", level=2)

        self.add_heading("（一）贯彻执行党和国家重大经济方针政策和决策部署方面。", level=3)
        self.add_paragraph("1．****************************************。")
        self.add_paragraph("2．****************************************。")
        self.add_paragraph("3．****************************************。")

        self.add_paragraph("上述*至*项问题，***同志对任期内问题负有**责任。")

        self.add_heading("（二）***********************方面。", level=3)
        self.add_paragraph("***********************************。")

        self.add_heading("（三）***********************方面。", level=3)
        self.add_paragraph("************************************。")

        self.add_heading("（四）***********************方面。", level=3)
        self.add_paragraph("************************************。")

        self.add_heading("（五）落实党风廉政建设责任和遵守廉洁从政（业）规定方面。", level=3)
        self.add_paragraph("************************************。")

        self.add_heading("（六）以往审计发现问题的整改方面。", level=3)
        self.add_paragraph("***********************************。")

        self.add_paragraph("")
        self.add_paragraph(f"（**审计委员会办公室署名及印章）  （审计机关署名及印章）")
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_natural_resources_opinion(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计意见")

        if "committee_office" in data:
            self.add_paragraph(data["committee_office"], indent=False)

        if "document_number" in data:
            self.add_paragraph(f"*审（委）办资环意〔20**〕**号", indent=False)

        info_table = [
            ["被审计单位", data.get("audit_unit_name", "_______________")],
            ["被审计领导干部", data.get("leader_name", "_______________")],
            ["审计项目", data.get("project_name", "_______________")],
        ]
        self.add_table(info_table, ["项目", "内容"])

        self.add_paragraph(
            "根据《中华人民共和国审计法》第五十八条和中共中央办公厅、国务院办公厅《领导干部自然资源资产离任审计规定（试行）》《关于建立健全领导干部自然资源资产离任审计评价指标体系的意见》，经****审计委员会批准，****审计委员会办公室、****（审计机关全称）派出审计组于****年**月至**月，对***同志担任****（被审计单位）****（职务）期间自然资源资产管理和生态环境保护责任履行情况进行了审计，重点审计了土地、森林、水、矿产等自然资源和大气、水、土壤等生态环境保护有关事项，重点抽查了**、**等**个单位（地区），对重要事项进行了必要的延伸和追溯。***同志和****（被审计单位）对其提供资料的及时性、真实性、完整性负责，并作出书面承诺。****审计委员会办公室、****（审计机关全称）的责任是依法独立实施审计并出具审计意见。"
        )

        self.add_heading("一、基本情况", level=2)
        self.add_paragraph(
            "*******************************************************************************************************"
        )

        self.add_heading("二、审计评价", level=2)
        self.add_paragraph("审计结果表明，***********************************")

        self.add_heading("三、审计发现的主要问题和整改要求", level=2)
        self.add_heading("（一）*************************。", level=3)
        self.add_paragraph("1．************************************。")
        self.add_paragraph("2．************************************。")

        self.add_heading("（二）*************************。", level=3)
        self.add_paragraph("************************************。")

        self.add_heading("四、审计建议", level=2)
        self.add_paragraph(
            "*************************************************************************************************。"
        )

        self.add_paragraph("")
        self.add_paragraph(f"（**审计委员会办公室署名及印章）  （审计机关署名及印章）")
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_special_survey_report(self, data: Dict[str, Any], output_path: str):
        self.add_title("专项审计调查报告")

        if "document_number" in data:
            self.add_paragraph(f"*审**报〔20**〕**号", indent=False)

        info_table = [
            ["被调查单位", data.get("unit_name", "_______________")],
            ["审计项目", data.get("project_name", "_______________")],
            ["调查范围", data.get("survey_scope", "_______________")],
        ]
        self.add_table(info_table, ["项目", "内容"])

        self.add_paragraph(
            "根据《中华人民共和国审计法》第**条的规定，****（审计机关全称或者规范简称）派出审计组，自****年**月**日至****年**月**日，对****（被调查单位全称或者规范简称）****（调查范围）进行了专项审计调查。****（被调查单位）对其提供的财务会计资料以及其他相关资料的及时性、真实性和完整性负责，并作出书面承诺。****（审计机关全称或者规范简称）的责任是依法独立实施审计并出具审计调查报告。"
        )

        self.add_heading("一、被调查单位基本情况", level=2)
        self.add_paragraph(
            "***********************************************************************************************。"
        )

        self.add_heading("二、审计评价意见", level=2)
        self.add_paragraph("审计结果表明，***********************************")

        self.add_heading("三、审计发现的主要问题和整改要求", level=2)
        self.add_heading("（一）*************************。", level=3)
        self.add_paragraph("1．************************************。")
        self.add_paragraph("2．************************************。")

        self.add_heading("四、审计建议", level=2)
        self.add_paragraph(
            "*************************************************************************************************。"
        )

        self.add_paragraph("本报告有关内容，****（审计机关全称或规范简称）将依法向社会公告。")

        self.add_paragraph("")
        self.add_paragraph("附件：*********")
        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计机关署名及印章')}", indent=False)
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_report_opinion_request(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计报告征求意见书")

        if "document_number" in data:
            self.add_paragraph(f"*审**意〔20**〕**号", indent=False)

        self.add_paragraph(f"{data.get('unit_name', '_______________')}：")

        self.add_paragraph(
            f"根据《中华人民共和国审计法》第**条的规定，我署（厅、局、办）派出审计组，自****年**月**日至****年**月**日，对你单位****进行了审计。现将审计组的审计报告（征求意见稿）印送你单位征求意见。请在{data.get('deadline', '****年**月**日')}前将书面意见反馈审计组，逾期未反馈的视为无异议。"
        )

        self.add_paragraph("")
        self.add_paragraph("附件：审计报告（征求意见稿）")
        self.add_paragraph("")

        self.add_footer()
        return self.save(output_path)


def create_document_generator():
    """创建文档生成器实例"""
    return AuditDocumentGenerator()

    def generate_economic_opinion_request(self, data: Dict[str, Any], output_path: str):
        self.add_title("经济责任审计报告（意见）征求意见书")

        if "committee_office" in data:
            self.add_paragraph(data["committee_office"], indent=False)

        if "document_number" in data:
            self.add_paragraph(f"*审（委）办经责意〔20**〕**号", indent=False)

        self.add_paragraph(
            f"{data.get('leader_name', '_______________')}同志并{data.get('unit_name', '_______________')}："
        )

        self.add_paragraph(
            f"根据《中华人民共和国审计法》第五十八条和中共中央办公厅、国务院办公厅《党政主要领导干部和国有企事业单位主要领导人员经济责任审计规定》，我办（局）派出审计组，对你同志任职期间经济责任履行情况进行了审计。现将审计组的经济责任审计报告（征求意见稿）印送你们征求意见。请在{data.get('deadline', '****年**月**日')}前将书面意见反馈审计组，逾期未反馈的视为无异议。"
        )

        self.add_paragraph("")
        self.add_paragraph("附件：经济责任审计报告（征求意见稿）")
        self.add_paragraph("")
        self.add_paragraph(f"（**审计委员会办公室署名及印章）", indent=False)
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_punishment_decision(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计处罚决定书")

        if "document_number" in data:
            self.add_paragraph(f"*审**罚〔20**〕**号", indent=False)

        self.add_paragraph(f"{data.get('unit_name', '_______________')}：")

        self.add_paragraph(
            f"根据《中华人民共和国审计法》第**条的规定，我署（厅、局、办）对你单位****进行了审计。现查明你单位存在以下违法（违规）行为："
        )

        self.add_heading("违法（违规）事实", level=2)
        self.add_paragraph("1．************************************。")
        self.add_paragraph("2．************************************。")

        self.add_heading("处罚依据及决定", level=2)
        self.add_paragraph(
            "根据《中华人民共和国审计法》第**条的规定，我署（厅、局、办）决定对你单位作出如下处罚："
        )
        self.add_paragraph("1．************************************。")
        self.add_paragraph("2．************************************。")

        self.add_heading("执行期限", level=2)
        self.add_paragraph(
            "你单位应当自收到本决定之日起**日内将罚款缴入****（指定银行账户），并将缴款凭证复印件送交我署（厅、局、办）。"
        )

        self.add_heading("权利告知", level=2)
        self.add_paragraph(
            "如对本决定不服，可以在收到本决定之日起60日内，向******申请行政复议；或者在本决定送达之日起6个月内，向******提起行政诉讼。逾期不申请复议或不提起诉讼又不履行本决定的，我署（厅、局、办）将依法申请人民法院强制执行。"
        )

        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计机关署名及印章')}", indent=False)
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_hearing_notice(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计听证告知书")

        if "document_number" in data:
            self.add_paragraph(f"*审**听告〔20**〕**号", indent=False)

        self.add_paragraph(f"{data.get('unit_name', '_______________')}（或者***同志）：")

        self.add_paragraph(
            f"我署（厅、局、办）拟对{data.get('reason', '你单位（或者你）存在的违法行为')}作出审计处罚决定。根据《中华人民共和国行政处罚法》第六十三条规定，你（单位）有要求听证的权利。现将拟作出的审计处罚决定事项告知如下："
        )

        self.add_heading("拟作出的审计处罚决定", level=2)
        self.add_paragraph("1．************************************。")
        self.add_paragraph("2．************************************。")

        self.add_heading("听证告知", level=2)
        self.add_paragraph(
            f"根据《中华人民共和国行政处罚法》第六十四条规定，你（单位）可以在收到本告知书之日起5个工作日内，向我署（厅、局、办）提出书面听证申请。逾期不提出的，视为放弃听证权利。"
        )

        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计机关署名及印章')}", indent=False)
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_hearing_letter(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计听证会通知书")

        if "document_number" in data:
            self.add_paragraph(f"*审**听通〔20**〕**号", indent=False)

        self.add_paragraph(f"{data.get('party_name', '_______________')}：")

        self.add_paragraph(
            f"我署（厅、局、办）定于{data.get('hearing_date', '****年**月**日**时')}在{data.get('hearing_location', '_______________')}举行审计听证会。现将有关事宜通知如下："
        )

        self.add_heading("一、听证会内容", level=2)
        self.add_paragraph("关于***（案件名称）的审计听证会")

        self.add_heading("二、听证主持人", level=2)
        self.add_paragraph(f"***（姓名），工作单位及职务：***")

        self.add_heading("三、书记员", level=2)
        self.add_paragraph(f"***（姓名），工作单位及职务：***")

        self.add_heading("四、注意事项", level=2)
        self.add_paragraph("1．请准时出席听证会。")
        self.add_paragraph("2．如你（单位）委托代理人出席听证会，需提供委托代理书。")
        self.add_paragraph("3．请携带本人身份证件及有关证据材料。")
        self.add_paragraph("4．你有申请听证主持人、书记员回避的权利。")

        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计机关署名及印章')}", indent=False)
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_task_list(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计任务清单")

        self.add_paragraph(f"项目名称：{data.get('project_name', '_______________')}")
        self.add_paragraph(f"审计组：{data.get('audit_team', '_______________')}")

        self.add_paragraph("")
        self.add_paragraph(
            "说明：审计人员应当对相关审计事项的完成情况进行确认，对未按要求完成的审计事项作出书面说明。"
        )

        headers = ["序号", "审计事项", "完成情况", "未完成原因", "备注"]
        task_data = [["1", "", "", "", ""], ["2", "", "", "", ""], ["3", "", "", "", ""]]
        self.add_table(task_data, headers)

        self.add_paragraph("")
        self.add_paragraph(f"审计组组长（签字）：", indent=False)
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_external_investigation_log(self, data: Dict[str, Any], output_path: str):
        self.add_title("外部调查台账")

        self.add_paragraph(f"项目名称：{data.get('project_name', '_______________')}")
        self.add_paragraph(f"审计组：{data.get('audit_team', '_______________')}")

        self.add_paragraph("")

        headers = ["序号", "调查事项", "调查对象", "调查时间", "调查方式", "调查结果", "备注"]
        log_data = [
            ["1", "", "", "", "", "", ""],
            ["2", "", "", "", "", "", ""],
            ["3", "", "", "", "", "", ""],
        ]
        self.add_table(log_data, headers)

        self.add_paragraph("")
        self.add_paragraph(f"审计组组长（签字）：", indent=False)
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_issue_list(self, data: Dict[str, Any], output_path: str):
        self.add_title("未在审计报告中反映的问题清单")

        self.add_paragraph(f"项目名称：{data.get('project_name', '_______________')}")
        self.add_paragraph(f"审计组：{data.get('audit_team', '_______________')}")

        self.add_paragraph("")

        headers = ["序号", "问题描述", "涉及金额", "定性依据", "未反映原因", "备注"]
        issue_data = [
            ["1", "", "", "", "", ""],
            ["2", "", "", "", "", ""],
            ["3", "", "", "", "", ""],
        ]
        self.add_table(issue_data, headers)

        self.add_footer()
        return self.save(output_path)

    def generate_audit_issue_list(self, data: Dict[str, Any], output_path: str):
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

    def generate_economic_issue_list(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计发现问题情况表（经济责任审计）")

        self.add_paragraph(f"被审计单位：{data.get('audit_object', '_______________')}")
        self.add_paragraph(f"被审计领导干部：{data.get('leader_name', '_______________')}")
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

            if issue.get("regulation"):
                self.add_paragraph(f"定性依据：{issue.get('regulation', '')}")

            if issue.get("responsibility"):
                self.add_paragraph(f"责任界定：{issue.get('responsibility', '')}")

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

            self.add_paragraph("")

        self.add_footer()
        return self.save(output_path)

    def generate_commitment_letter(self, data: Dict[str, Any], output_path: str):
        self.add_title("被审计单位承诺书")

        self.add_paragraph(
            f"根据《中华人民共和国审计法》第三十四条和《中华人民共和国审计法实施条例》第二十八条的规定，在审计期间，我单位愿意给予积极配合，按照审计组的要求，及时提供审计所需财务、会计资料以及与财政收支、财务收支有关的业务、管理等资料，包括电子数据和有关文档，并保证提供资料的及时性、真实性和完整性。"
        )

        self.add_paragraph("")
        self.add_paragraph("")
        self.add_paragraph("单位负责人（签字）：", indent=False)
        self.add_paragraph("")
        self.add_paragraph("单位（盖章）：", indent=False)
        self.add_paragraph(f"{data.get('date', '****年**月**日')}", indent=False)

        self.add_footer()
        return self.save(output_path)

    def generate_hearing_record(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计听证笔录")

        self.add_heading("案由", level=2)
        self.add_paragraph(f"{data.get('case_reason', '_______________')}")

        self.add_heading("听证时间", level=2)
        self.add_paragraph(f"{data.get('hearing_date', '****年**月**日')}")

        self.add_heading("听证地点", level=2)
        self.add_paragraph(f"{data.get('hearing_location', '_______________')}")

        self.add_heading("听证主持人", level=2)
        self.add_paragraph(
            f"{data.get('host_name', '_______________')}，工作单位及职务：{data.get('host_unit', '_______________')}"
        )

        self.add_heading("书记员", level=2)
        self.add_paragraph(
            f"{data.get('clerk_name', '_______________')}，工作单位及职务：{data.get('clerk_unit', '_______________')}"
        )

        self.add_heading("当事人", level=2)
        self.add_paragraph(
            f"{data.get('party_name', '_______________')}，工作单位及职务：{data.get('party_unit', '_______________')}"
        )

        self.add_heading("本案审计人员", level=2)
        self.add_paragraph(
            f"{data.get('auditor_name', '_______________')}，工作单位及职务：{data.get('auditor_unit', '_______________')}"
        )

        self.add_heading("听证记录", level=2)
        self.add_paragraph("（听证过程记录）")

        self.add_paragraph("")
        self.add_paragraph("当事人签名：***（以上笔录我看过，和我说的相符。）")

        self.add_footer()
        return self.save(output_path)

    def generate_interview_record(self, data: Dict[str, Any], output_path: str):
        self.add_title("调查谈话笔录")

        self.add_paragraph(f"{data.get('audit_unit', '审计机关全称')}")

        self.add_heading("谈话地点", level=2)
        self.add_paragraph(f"{data.get('interview_location', '_______________')}")

        self.add_heading("谈话时间", level=2)
        self.add_paragraph(f"{data.get('interview_time', '_______________')}")

        info_table = [
            ["谈 话 人（签名）", ""],
            ["记 录 人（签名）", ""],
            ["被谈话人（签名）", ""],
            ["身份证号", ""],
            ["性别", ""],
            ["政治面貌", ""],
            ["文化程度", ""],
            ["民族", ""],
            ["联系方式", ""],
            ["工作单位", ""],
            ["职务", ""],
        ]
        self.add_table(info_table, ["项目", "内容"])

        self.add_paragraph("")
        self.add_paragraph(
            f"根据《中华人民共和国审计法》第三十七条相关规定，现就****事项向你进行调查核实，请支持和配合审计机关工作，真实完整反映有关情况，并提供有关证明材料。故意隐瞒或者提供虚假情况和资料的，需依法承担相应法律责任。"
        )

        self.add_paragraph("")
        self.add_paragraph("问：")
        self.add_paragraph("")
        self.add_paragraph("答：")
        self.add_paragraph("")
        self.add_paragraph("……")

        self.add_paragraph("")
        self.add_paragraph("被谈话人签名：***（以上笔录我看过，和我说的相符。）")

        self.add_footer()
        return self.save(output_path)

    def generate_delivery_receipt(self, data: Dict[str, Any], output_path: str):
        self.add_title("审计文书送达回证")

        self.add_paragraph(f"（{data.get('committee_office', '****审计委员会办公室')}）")
        self.add_paragraph(f"{data.get('audit_unit', '****审计机关全称')}")

        self.add_heading("送达文书名称和文号", level=2)
        self.add_paragraph(f"{data.get('document_name', '_______________')}")

        self.add_heading("送达机关", level=2)
        self.add_paragraph(f"{data.get('sending_unit', '_______________')}（盖章）")

        self.add_heading("送件人及送件时间", level=2)
        self.add_paragraph("（签名） ****年 **月 **日")

        self.add_heading("送达方式", level=2)
        self.add_paragraph(f"{data.get('delivery_method', '_______________')}")

        self.add_heading("受送达机关或者个人", level=2)
        self.add_paragraph("（签章） ****年 **月 **日")

        self.add_heading("收件人及收件时间", level=2)
        self.add_paragraph("（签名） ****年 **月 **日")

        self.add_heading("备注", level=2)
        self.add_paragraph(
            "直接送达或者委托送达的，请将本送达回证填写后交还送件人；邮寄送达的，请将本送达回证寄交***（写明送达机关名称），地址：***，邮编：***。"
        )

        self.add_footer()
        return self.save(output_path)


class DocumentManager:
    def __init__(self):
        pass

    def create_audit_report(self, report_data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_audit_report(report_data, output_path)

    def create_audit_notification(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_audit_notification(data, output_path)

    def create_audit_implementation_plan(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_audit_implementation_plan(data, output_path)

    def create_audit_evidence(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_audit_evidence(data, output_path)

    def create_audit_working_paper(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_audit_working_paper(data, output_path)

    def create_audit_decision(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_audit_decision(data, output_path)

    def create_audit_transfer(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_audit_transfer(data, output_path)

    def create_audit_work_plan(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_audit_work_plan(data, output_path)

    def create_audit_summary_report(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_audit_summary_report(data, output_path)

    def create_audit_rectification_plan(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_audit整改方案(data, output_path)

    def create_custom_template(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_custom_template(data, output_path)

    def create_economic_responsibility_notification(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_economic_responsibility_notification(data, output_path)

    def create_natural_resources_notification(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_natural_resources_notification(data, output_path)

    def create_special_survey_notification(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_special_survey_notification(data, output_path)

    def create_account_query_notice(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_account_query_notice(data, output_path)

    def create_deposit_query_notice(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_deposit_query_notice(data, output_path)

    def create_seal_notice(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_seal_notice(data, output_path)

    def create_economic_responsibility_report(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_economic_responsibility_report(data, output_path)

    def create_economic_responsibility_result_report(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_economic_responsibility_result_report(data, output_path)

    def create_natural_resources_opinion(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_natural_resources_opinion(data, output_path)

    def create_special_survey_report(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_special_survey_report(data, output_path)

    def create_report_opinion_request(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_report_opinion_request(data, output_path)

    def create_economic_opinion_request(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_economic_opinion_request(data, output_path)

    def create_punishment_decision(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_punishment_decision(data, output_path)

    def create_hearing_notice(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_hearing_notice(data, output_path)

    def create_hearing_letter(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_hearing_letter(data, output_path)

    def create_task_list(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_task_list(data, output_path)

    def create_external_investigation_log(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_external_investigation_log(data, output_path)

    def create_issue_list(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_issue_list(data, output_path)

    def create_audit_issue_list(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_audit_issue_list(data, output_path)

    def create_economic_issue_list(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_economic_issue_list(data, output_path)

    def create_issue_list_excel(self, data: Dict[str, Any], output_path: str):
        from app.services.excel_template_generator import excel_template_generator

        return excel_template_generator.generate_issue_list_template(data, output_path)

    def create_economic_issue_list_excel(self, data: Dict[str, Any], output_path: str):
        from app.services.excel_template_generator import excel_template_generator

        return excel_template_generator.generate_economic_issue_list_template(data, output_path)

    def create_commitment_letter(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_commitment_letter(data, output_path)

    def create_hearing_record(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_hearing_record(data, output_path)

    def create_interview_record(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_interview_record(data, output_path)

    def create_delivery_receipt(self, data: Dict[str, Any], output_path: str):
        generator = AuditDocumentGenerator()
        return generator.generate_delivery_receipt(data, output_path)

    def create_custom_document(self, template: str = "default"):
        return DocumentGenerator()


document_manager = DocumentManager()

document_generator = DocumentManager()
