import os
from datetime import datetime
from typing import Any, Dict, List, Optional

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


class ReportGenerator:
    """报告生成器基础类"""

    def __init__(self):
        self.document = Document()
        self._setup_document_style()

    def _setup_document_style(self):
        """设置文档样式"""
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
        """添加标题"""
        title_paragraph = self.document.add_heading(title, 0)
        title_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = title_paragraph.runs[0]
        run.font.name = "华文中宋"
        run.font.size = Pt(22)
        run.font._element.rPr.rFonts.set(qn("w:eastAsia"), "华文中宋")
        run.font.bold = True
        self.document.add_paragraph()

    def add_subtitle(self, subtitle: str):
        """添加副标题"""
        subtitle_paragraph = self.document.add_heading(subtitle, level=1)
        subtitle_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = subtitle_paragraph.runs[0]
        run.font.name = "黑体"
        run.font.size = Pt(16)
        run.font._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
        run.font.bold = True
        self.document.add_paragraph()

    def add_heading(self, text: str, level: int = 2):
        """添加标题"""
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
        """添加段落"""
        paragraph = self.document.add_paragraph()
        if indent:
            paragraph.paragraph_format.first_line_indent = Inches(0.5)

        run = paragraph.add_run(text)
        run.font.name = "仿宋"
        run.font.size = Pt(12)
        run.font._element.rPr.rFonts.set(qn("w:eastAsia"), "仿宋")

    def add_table(self, data: List[List[str]], headers: List[str]):
        """添加表格"""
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

    def add_footer(self, text: str = None):
        """添加页脚"""
        for section in self.document.sections:
            footer = section.footer
            paragraph = footer.add_paragraph()
            if text:
                paragraph.text = text
            else:
                paragraph.text = f"生成日期：{datetime.now().strftime('%Y年%m月%d日')}"
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = paragraph.runs[0]
            run.font.name = "仿宋"
            run.font.size = Pt(10)
            run.font._element.rPr.rFonts.set(qn("w:eastAsia"), "仿宋")

    def save(self, filename: str):
        """保存文档"""
        self.document.save(filename)
        return filename


class AuditReportGenerator(ReportGenerator):
    """审计报告生成器"""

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


class AuditWorkingPaperGenerator(ReportGenerator):
    """审计工作底稿生成器"""

    def generate_audit_working_paper(self, data: Dict[str, Any], output_path: str):
        """生成审计工作底稿"""
        self.add_title("审计工作底稿")

        # 基本信息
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

    def generate_audit_evidence(self, data: Dict[str, Any], output_path: str):
        """生成审计取证单"""
        self.add_title("审计取证单")

        # 基本信息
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


class ReportManager:
    """报告管理器 - 统一管理报告生成"""

    def __init__(self):
        self.report_generator = AuditReportGenerator()
        self.working_paper_generator = AuditWorkingPaperGenerator()

    def generate_audit_report(self, report_data: Dict[str, Any], output_path: str) -> str:
        """生成审计报告"""
        return self.report_generator.generate_audit_report(report_data, output_path)

    def generate_audit_summary(self, data: Dict[str, Any], output_path: str) -> str:
        """生成审计摘要报告"""
        return self.report_generator.generate_audit_summary_report(data, output_path)

    def generate_audit_working_paper(self, data: Dict[str, Any], output_path: str) -> str:
        """生成审计工作底稿"""
        return self.working_paper_generator.generate_audit_working_paper(data, output_path)

    def generate_audit_evidence(self, data: Dict[str, Any], output_path: str) -> str:
        """生成审计取证单"""
        return self.working_paper_generator.generate_audit_evidence(data, output_path)
