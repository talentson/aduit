from datetime import datetime
from typing import Any, Dict, List

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Inches, Pt


class DocumentGenerator:
    """文档生成器基础类"""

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

    def add_quote(self, text: str):
        """添加引用"""
        paragraph = self.document.add_paragraph()
        paragraph.paragraph_format.left_indent = Inches(1.0)
        paragraph.paragraph_format.right_indent = Inches(1.0)

        run = paragraph.add_run(text)
        run.font.name = "仿宋"
        run.font.size = Pt(12)
        run.font._element.rPr.rFonts.set(qn("w:eastAsia"), "仿宋")
        run.font.italic = True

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
