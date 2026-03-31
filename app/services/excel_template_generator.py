import os
from typing import Any, Dict, List

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


class ExcelTemplateGenerator:
    def __init__(self):
        self.template_dir = os.path.dirname(os.path.abspath(__file__)).replace("app\\services", "")
        self.base_font = Font(name="宋体", size=11)
        self.header_font = Font(name="宋体", size=11, bold=True)
        self.center_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
        self.left_align = Alignment(horizontal="left", vertical="center", wrap_text=True)

        thin_border = Side(style="thin", color="000000")
        self.border = Border(
            left=thin_border, right=thin_border, top=thin_border, bottom=thin_border
        )

        self.header_fill = PatternFill(start_color="D9D9D9", end_color="D9D9D9", fill_type="solid")

    def _set_column_widths(self, ws, widths: List[float]):
        for i, width in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = width

    def _apply_header_style(self, cell):
        cell.font = self.header_font
        cell.alignment = self.center_align
        cell.border = self.border
        cell.fill = self.header_fill

    def _apply_cell_style(self, cell, center: bool = False):
        cell.font = self.base_font
        cell.alignment = self.center_align if center else self.left_align
        cell.border = self.border

    def generate_issue_list_template(self, data: Dict[str, Any], output_path: str):
        wb = Workbook()
        ws = wb.active
        ws.title = "审计发现问题情况表"

        ws.merge_cells("A1:M1")
        ws["A1"] = "附件"
        ws["A1"].font = Font(name="宋体", size=15, bold=True)
        ws["A1"].alignment = self.center_align

        ws.merge_cells("A2:M2")
        ws["A2"] = "审计发现问题情况表"
        ws["A2"].font = Font(name="宋体", size=15, bold=True)
        ws["A2"].alignment = self.center_align

        headers_row3 = ["序号", "报告序号", "问题标题", "", "", "", "", "", "", "", "", "", ""]
        headers_row4 = [
            "",
            "",
            "",
            "主体责任单位",
            "",
            "",
            "",
            '整改类型  （"√"选）',
            "",
            "",
            "整改要求",
            "整改完成时限",
            "",
            "",
        ]
        headers_row5 = [
            "",
            "",
            "",
            "具体责任单位",
            "问题具体表述",
            "问题金额（万元）",
            "定性依据",
            "立行立改",
            "分阶段整改",
            "持续整改",
            "",
            "",
            "",
            "",
        ]

        for col, val in enumerate(headers_row3, 1):
            cell = ws.cell(3, col, val)
            self._apply_header_style(cell)

        for col, val in enumerate(headers_row4, 1):
            cell = ws.cell(4, col, val)
            self._apply_header_style(cell)

        for col, val in enumerate(headers_row5, 1):
            cell = ws.cell(5, col, val)
            self._apply_header_style(cell)

        if "issues" in data:
            for row_idx, issue in enumerate(data["issues"], 6):
                ws.cell(row_idx, 1, row_idx - 5)
                ws.cell(row_idx, 2, issue.get("report_no", ""))
                ws.cell(row_idx, 3, issue.get("title", ""))
                ws.cell(row_idx, 4, issue.get("main_unit", ""))
                ws.cell(row_idx, 5, issue.get("detail", ""))
                ws.cell(row_idx, 6, issue.get("amount", ""))
                ws.cell(row_idx, 7, issue.get("basis", ""))

                rectification_type = issue.get("rectification_type", "")
                if "立行立改" in rectification_type:
                    ws.cell(row_idx, 8, "√")
                if "分阶段" in rectification_type:
                    ws.cell(row_idx, 9, "√")
                if "持续" in rectification_type:
                    ws.cell(row_idx, 10, "√")

                ws.cell(row_idx, 11, issue.get("requirement", ""))
                ws.cell(row_idx, 12, issue.get("deadline", ""))

                for col in range(1, 14):
                    self._apply_cell_style(ws.cell(row_idx, col), col <= 3)

        self._set_column_widths(ws, [8, 12, 20, 20, 30, 15, 25, 12, 12, 12, 30, 15, 15])

        for row in ws.iter_rows(min_row=3, max_row=5, min_col=1, max_col=13):
            for cell in row:
                cell.alignment = self.center_align

        wb.save(output_path)
        return output_path

    def generate_economic_issue_list_template(self, data: Dict[str, Any], output_path: str):
        wb = Workbook()
        ws = wb.active
        ws.title = "审计发现问题情况表"

        ws.merge_cells("A1:L1")
        ws["A1"] = "附件"
        ws["A1"].font = Font(name="宋体", size=15, bold=True)
        ws["A1"].alignment = self.center_align

        ws.merge_cells("A2:L2")
        ws["A2"] = "审计发现问题情况表"
        ws["A2"].font = Font(name="宋体", size=15, bold=True)
        ws["A2"].alignment = self.center_align

        headers_row3 = ["序号", "报告序号", "问题标题", "", "", "", "", "", "", "", "", ""]
        headers_row4 = [
            "",
            "",
            "",
            "主体责任单位",
            "",
            "",
            "",
            "",
            "整改要求",
            "整改完成时限",
            "",
            "",
        ]
        headers_row5 = [
            "",
            "",
            "",
            "具体责任单位",
            "问题具体表述",
            "问题金额（万元）",
            "定性依据",
            "责任界定",
            "",
            "",
            "",
            "",
        ]

        for col, val in enumerate(headers_row3, 1):
            cell = ws.cell(3, col, val)
            self._apply_header_style(cell)

        for col, val in enumerate(headers_row4, 1):
            cell = ws.cell(4, col, val)
            self._apply_header_style(cell)

        for col, val in enumerate(headers_row5, 1):
            cell = ws.cell(5, col, val)
            self._apply_header_style(cell)

        if "issues" in data:
            for row_idx, issue in enumerate(data["issues"], 6):
                ws.cell(row_idx, 1, row_idx - 5)
                ws.cell(row_idx, 2, issue.get("report_no", ""))
                ws.cell(row_idx, 3, issue.get("title", ""))
                ws.cell(row_idx, 4, issue.get("main_unit", ""))
                ws.cell(row_idx, 5, issue.get("detail", ""))
                ws.cell(row_idx, 6, issue.get("amount", ""))
                ws.cell(row_idx, 7, issue.get("basis", ""))
                ws.cell(row_idx, 8, issue.get("responsibility", ""))
                ws.cell(row_idx, 9, issue.get("requirement", ""))
                ws.cell(row_idx, 10, issue.get("deadline", ""))

                for col in range(1, 12):
                    self._apply_cell_style(ws.cell(row_idx, col), col <= 3)

        self._set_column_widths(ws, [8, 12, 20, 20, 30, 15, 25, 20, 30, 15, 15])

        for row in ws.iter_rows(min_row=3, max_row=5, min_col=1, max_col=11):
            for cell in row:
                cell.alignment = self.center_align

        wb.save(output_path)
        return output_path

    def load_template(self, template_type: str = "default"):
        template_path = os.path.join(self.template_dir, "审计发现问题情况表.xlsx")
        if template_type == "economic":
            template_path = os.path.join(self.template_dir, "审计发现问题情况表(经责).xlsx")

        if os.path.exists(template_path):
            return load_workbook(template_path)
        return None

    def fill_template(self, template_type: str, data: Dict[str, Any], output_path: str):
        if template_type == "economic":
            return self.generate_economic_issue_list_template(data, output_path)
        else:
            return self.generate_issue_list_template(data, output_path)


excel_template_generator = ExcelTemplateGenerator()
