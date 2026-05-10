import io
from typing import List, Optional
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from app.services.export.base import BaseExporter, ExportData, ExportOptions, ExportResult
from app.core.logger import logger


class WordExporter(BaseExporter):
    def supported_formats(self) -> List[str]:
        return ["docx", "doc"]

    async def export(self, data: ExportData, options=None) -> ExportResult:
        try:
            doc = Document()
            style = doc.styles['Normal']
            font = style.font
            font.name = 'SimSun'
            font.size = Pt(12)
            heading = doc.add_heading(data.title, level=1)
            heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
            if data.content:
                for para in data.content.split('\n'):
                    if para.strip():
                        doc.add_paragraph(para.strip())
            if data.findings:
                doc.add_heading("审计发现", level=2)
                for i, finding in enumerate(data.findings, 1):
                    desc = finding.get("description", str(finding))
                    doc.add_paragraph(f"{i}. {desc}", style='List Number')
                    if finding.get("amount"):
                        doc.add_paragraph(f"   涉及金额: {finding['amount']}")
            if data.tables:
                doc.add_heading("数据表格", level=2)
                for table_data in data.tables:
                    rows = table_data.get("data", [])
                    if rows:
                        cols = len(rows[0]) if rows else 1
                        table = doc.add_table(rows=len(rows), cols=cols)
                        table.style = 'Table Grid'
                        for r, row in enumerate(rows):
                            for c, val in enumerate(row):
                                if c < cols:
                                    table.cell(r, c).text = str(val) if val is not None else ""
                        doc.add_paragraph()
            output = io.BytesIO()
            doc.save(output)
            return ExportResult(success=True, data=output.getvalue(), format="docx")
        except Exception as e:
            logger.error(f"Word export failed: {e}")
            return ExportResult(success=False, error=str(e), format="docx")