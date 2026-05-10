import io
from typing import List, Optional
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from app.services.export.base import BaseExporter, ExportData, ExportOptions, ExportResult
from app.core.logger import logger


class ExcelExporter(BaseExporter):
    def supported_formats(self) -> List[str]:
        return ["xlsx", "xls"]

    async def export(self, data: ExportData, options=None) -> ExportResult:
        try:
            wb = Workbook()
            ws = wb.active
            ws.title = "审计报告摘要"
            ws.merge_cells('A1:F1')
            ws['A1'] = data.title
            ws['A1'].font = Font(size=16, bold=True)
            ws['A1'].alignment = Alignment(horizontal='center')
            if data.content:
                ws['A3'] = data.content[:1000]
            if data.findings:
                ws2 = wb.create_sheet("审计发现")
                headers = ["序号", "问题描述", "严重程度", "相关法规", "金额", "状态"]
                header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
                header_font = Font(color="FFFFFF", bold=True, size=11)
                for col, header in enumerate(headers, 1):
                    cell = ws2.cell(row=1, column=col, value=header)
                    cell.fill = header_fill
                    cell.font = header_font
                thin_border = Border(left=Side(style='thin'), right=Side(style='thin'), top=Side(style='thin'), bottom=Side(style='thin'))
                for row_idx, finding in enumerate(data.findings, 2):
                    ws2.cell(row=row_idx, column=1, value=row_idx - 1).border = thin_border
                    ws2.cell(row=row_idx, column=2, value=str(finding.get("description", ""))).border = thin_border
                    ws2.cell(row=row_idx, column=3, value=str(finding.get("severity", ""))).border = thin_border
                    ws2.cell(row=row_idx, column=4, value=str(finding.get("regulation", ""))).border = thin_border
                    ws2.cell(row=row_idx, column=5, value=str(finding.get("amount", ""))).border = thin_border
                    ws2.cell(row=row_idx, column=6, value=str(finding.get("status", ""))).border = thin_border
            if data.tables:
                for i, table in enumerate(data.tables):
                    ws3 = wb.create_sheet(f"数据表{i+1}")
                    for r, row in enumerate(table.get("data", []), 1):
                        for c, val in enumerate(row, 1):
                            ws3.cell(row=r, column=c, value=str(val) if val is not None else "")
            if "Sheet" in [s.title for s in wb.worksheets]:
                del wb["Sheet"]
            output = io.BytesIO()
            wb.save(output)
            return ExportResult(success=True, data=output.getvalue(), format="xlsx")
        except Exception as e:
            logger.error(f"Excel export failed: {e}")
            return ExportResult(success=False, error=str(e), format="xlsx")