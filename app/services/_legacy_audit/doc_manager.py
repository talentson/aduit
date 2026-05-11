import os
from typing import Any, Dict, List

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.services._legacy_audit.doc_parser_engine import OptimizedDocumentParser
from app.services._legacy_audit.audit_doc_generator import AuditDocumentGenerator


class ExcelTemplateGenerator:
    """Excel模板生成器"""

    def __init__(self):
        self.template_dir = os.path.dirname(os.path.abspath(__file__)).replace("app\\audit", "")
        self.base_font = Font(name="宋体", size=11)
        self.header_font = Font(name="宋体", size=11, bold=True)
        self.center_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
        self.left_align = Alignment(horizontal="left", vertical="center", wrap_text=True)

        thin_border = Side(style="thin", color="000000")
        self.border = Border(
            left=thin_border, right=thin_border, top=thin_border, bottom=thin_border
        )

    def generate_audit_issue_template(self, output_path: str) -> str:
        """生成审计问题整改情况表模板"""
        wb = Workbook()
        ws = wb.active
        ws.title = "审计问题整改情况表"

        # 设置表头
        headers = [
            "序号",
            "问题编号",
            "问题类别",
            "问题描述",
            "严重程度",
            "涉及金额（万元）",
            "整改类型",
            "整改措施",
            "整改责任部门",
            "整改期限",
            "整改状态",
            "整改完成时间",
            "备注",
        ]

        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col)
            cell.value = header
            cell.font = self.header_font
            cell.alignment = self.center_align
            cell.border = self.border
            ws.column_dimensions[get_column_letter(col)].width = 15

        # 设置列宽
        ws.column_dimensions["D"].width = 40
        ws.column_dimensions["H"].width = 30

        # 添加示例数据
        sample_data = [
            [
                1,
                "ISSUE-001",
                "财务违规",
                "虚列支出",
                "重大",
                100,
                "立行立改",
                "追回违规资金",
                "财务部门",
                "2024-12-31",
                "未整改",
                "",
                "",
            ]
        ]

        for row, data in enumerate(sample_data, 2):
            for col, value in enumerate(data, 1):
                cell = ws.cell(row=row, column=col)
                cell.value = value
                cell.font = self.base_font
                cell.alignment = self.left_align
                cell.border = self.border

        wb.save(output_path)
        return output_path

    def generate_audit_evidence_template(self, output_path: str) -> str:
        """生成审计取证单模板"""
        wb = Workbook()
        ws = wb.active
        ws.title = "审计取证单"

        # 设置标题
        ws.merge_cells("A1:E1")
        title_cell = ws.cell(row=1, column=1)
        title_cell.value = "审计取证单"
        title_cell.font = Font(name="宋体", size=14, bold=True)
        title_cell.alignment = self.center_align

        # 基本信息
        info_items = [
            ["审计项目", ""],
            ["被审计单位", ""],
            ["取证事项", ""],
            ["取证时间", ""],
            ["取证地点", ""],
            ["取证方法", ""],
        ]

        for row, item in enumerate(info_items, 3):
            ws.cell(row=row, column=1).value = item[0]
            ws.cell(row=row, column=1).font = self.header_font
            ws.cell(row=row, column=1).alignment = self.left_align

            cell = ws.cell(row=row, column=2)
            cell.value = item[1]
            cell.font = self.base_font
            cell.alignment = self.left_align
            cell.border = self.border
            ws.merge_cells(f"B{row}:E{row}")

        # 取证内容
        ws.cell(row=10, column=1).value = "取证内容"
        ws.cell(row=10, column=1).font = self.header_font
        ws.merge_cells("A10:E10")

        content_cell = ws.cell(row=11, column=1)
        content_cell.value = ""
        content_cell.font = self.base_font
        content_cell.alignment = self.left_align
        content_cell.border = self.border
        ws.merge_cells("A11:E20")

        # 附件
        ws.cell(row=22, column=1).value = "附件"
        ws.cell(row=22, column=1).font = self.header_font
        ws.merge_cells("A22:E22")

        attachment_cell = ws.cell(row=23, column=1)
        attachment_cell.value = ""
        attachment_cell.font = self.base_font
        attachment_cell.alignment = self.left_align
        attachment_cell.border = self.border
        ws.merge_cells("A23:E25")

        # 签字部分
        ws.cell(row=27, column=1).value = "审计人员（签字）："
        ws.cell(row=27, column=1).font = self.base_font
        ws.merge_cells("B27:E27")

        ws.cell(row=28, column=1).value = "日期："
        ws.cell(row=28, column=1).font = self.base_font
        ws.merge_cells("B28:E28")

        ws.cell(row=30, column=1).value = "被审计单位意见："
        ws.cell(row=30, column=1).font = self.base_font
        ws.merge_cells("B30:E30")

        ws.cell(row=31, column=1).value = "负责人（签字）："
        ws.cell(row=31, column=1).font = self.base_font
        ws.merge_cells("B31:E31")

        ws.cell(row=32, column=1).value = "日期："
        ws.cell(row=32, column=1).font = self.base_font
        ws.merge_cells("B32:E32")

        wb.save(output_path)
        return output_path

    def generate_audit_working_paper_template(self, output_path: str) -> str:
        """生成审计工作底稿模板"""
        wb = Workbook()
        ws = wb.active
        ws.title = "审计工作底稿"

        # 设置标题
        ws.merge_cells("A1:E1")
        title_cell = ws.cell(row=1, column=1)
        title_cell.value = "审计工作底稿"
        title_cell.font = Font(name="宋体", size=14, bold=True)
        title_cell.alignment = self.center_align

        # 基本信息
        info_items = [
            ["审计项目", ""],
            ["被审计单位", ""],
            ["审计事项", ""],
            ["审计人员", ""],
            ["审计时间", ""],
            ["复核人员", ""],
            ["复核时间", ""],
        ]

        for row, item in enumerate(info_items, 3):
            ws.cell(row=row, column=1).value = item[0]
            ws.cell(row=row, column=1).font = self.header_font
            ws.cell(row=row, column=1).alignment = self.left_align

            cell = ws.cell(row=row, column=2)
            cell.value = item[1]
            cell.font = self.base_font
            cell.alignment = self.left_align
            cell.border = self.border
            ws.merge_cells(f"B{row}:E{row}")

        # 审计过程
        ws.cell(row=12, column=1).value = "审计过程"
        ws.cell(row=12, column=1).font = self.header_font
        ws.merge_cells("A12:E12")

        process_cell = ws.cell(row=13, column=1)
        process_cell.value = ""
        process_cell.font = self.base_font
        process_cell.alignment = self.left_align
        process_cell.border = self.border
        ws.merge_cells("A13:E18")

        # 审计发现
        ws.cell(row=20, column=1).value = "审计发现"
        ws.cell(row=20, column=1).font = self.header_font
        ws.merge_cells("A20:E20")

        findings_cell = ws.cell(row=21, column=1)
        findings_cell.value = ""
        findings_cell.font = self.base_font
        findings_cell.alignment = self.left_align
        findings_cell.border = self.border
        ws.merge_cells("A21:E26")

        # 审计结论
        ws.cell(row=28, column=1).value = "审计结论"
        ws.cell(row=28, column=1).font = self.header_font
        ws.merge_cells("A28:E28")

        conclusion_cell = ws.cell(row=29, column=1)
        conclusion_cell.value = ""
        conclusion_cell.font = self.base_font
        conclusion_cell.alignment = self.left_align
        conclusion_cell.border = self.border
        ws.merge_cells("A29:E34")

        # 附件
        ws.cell(row=36, column=1).value = "附件"
        ws.cell(row=36, column=1).font = self.header_font
        ws.merge_cells("A36:E36")

        attachment_cell = ws.cell(row=37, column=1)
        attachment_cell.value = ""
        attachment_cell.font = self.base_font
        attachment_cell.alignment = self.left_align
        attachment_cell.border = self.border
        ws.merge_cells("A37:E40")

        wb.save(output_path)
        return output_path

    def generate_financial_audit_template(self, output_path: str) -> str:
        """生成财务审计模板"""
        wb = Workbook()

        # 资产负债表
        ws1 = wb.active
        ws1.title = "资产负债表"

        asset_headers = ["资产", "行次", "期末余额", "年初余额"]
        liability_headers = ["负债和所有者权益", "行次", "期末余额", "年初余额"]

        for col, header in enumerate(asset_headers, 1):
            cell = ws1.cell(row=1, column=col)
            cell.value = header
            cell.font = self.header_font
            cell.alignment = self.center_align
            cell.border = self.border

        # 资产项目
        asset_items = [
            ["流动资产：", "", "", ""],
            ["货币资金", 1, "", ""],
            ["应收账款", 2, "", ""],
            ["存货", 3, "", ""],
            ["流动资产合计", 4, "", ""],
            ["非流动资产：", "", "", ""],
            ["固定资产", 5, "", ""],
            ["无形资产", 6, "", ""],
            ["非流动资产合计", 7, "", ""],
            ["资产总计", 8, "", ""],
        ]

        for row, item in enumerate(asset_items, 2):
            for col, value in enumerate(item, 1):
                cell = ws1.cell(row=row, column=col)
                cell.value = value
                cell.font = self.base_font
                cell.alignment = self.left_align if col == 1 else self.center_align
                cell.border = self.border

        # 负债和所有者权益
        liability_items = [
            ["流动负债：", "", "", ""],
            ["应付账款", 9, "", ""],
            ["应付职工薪酬", 10, "", ""],
            ["流动负债合计", 11, "", ""],
            ["非流动负债：", "", "", ""],
            ["长期借款", 12, "", ""],
            ["非流动负债合计", 13, "", ""],
            ["负债合计", 14, "", ""],
            ["所有者权益：", "", "", ""],
            ["实收资本", 15, "", ""],
            ["未分配利润", 16, "", ""],
            ["所有者权益合计", 17, "", ""],
            ["负债和所有者权益总计", 18, "", ""],
        ]

        start_row = len(asset_items) + 3
        for row, item in enumerate(liability_items, start_row):
            for col, value in enumerate(item, 1):
                cell = ws1.cell(row=row, column=col)
                cell.value = value
                cell.font = self.base_font
                cell.alignment = self.left_align if col == 1 else self.center_align
                cell.border = self.border

        # 利润表
        ws2 = wb.create_sheet("利润表")
        profit_headers = ["项目", "行次", "本期金额", "上期金额"]

        for col, header in enumerate(profit_headers, 1):
            cell = ws2.cell(row=1, column=col)
            cell.value = header
            cell.font = self.header_font
            cell.alignment = self.center_align
            cell.border = self.border

        profit_items = [
            ["一、营业收入", 1, "", ""],
            ["减：营业成本", 2, "", ""],
            ["税金及附加", 3, "", ""],
            ["销售费用", 4, "", ""],
            ["管理费用", 5, "", ""],
            ["财务费用", 6, "", ""],
            ["二、营业利润", 7, "", ""],
            ["加：营业外收入", 8, "", ""],
            ["减：营业外支出", 9, "", ""],
            ["三、利润总额", 10, "", ""],
            ["减：所得税费用", 11, "", ""],
            ["四、净利润", 12, "", ""],
        ]

        for row, item in enumerate(profit_items, 2):
            for col, value in enumerate(item, 1):
                cell = ws2.cell(row=row, column=col)
                cell.value = value
                cell.font = self.base_font
                cell.alignment = self.left_align if col == 1 else self.center_align
                cell.border = self.border

        wb.save(output_path)
        return output_path


class DocumentManager:
    """文档管理器 - 统一管理文档处理和生成"""

    def __init__(self):
        self.parser = OptimizedDocumentParser(enable_ocr=True)
        self.audit_generator = AuditDocumentGenerator()
        self.excel_generator = ExcelTemplateGenerator()

    def parse_documents(self, file_paths: List[str], progress_callback=None) -> Dict[str, Any]:
        """解析文档"""
        if progress_callback:
            self.parser.set_progress_callback(progress_callback)
        return self.parser.parse_files(file_paths)

    def generate_audit_report(self, report_data: Dict[str, Any], output_path: str) -> str:
        """生成审计报告"""
        return self.audit_generator.generate_audit_report(report_data, output_path)

    def generate_audit_summary(self, data: Dict[str, Any], output_path: str) -> str:
        """生成审计摘要报告"""
        return self.audit_generator.generate_audit_summary_report(data, output_path)

    def generate_audit_evidence(self, data: Dict[str, Any], output_path: str) -> str:
        """生成审计取证单"""
        return self.audit_generator.generate_audit_evidence(data, output_path)

    def generate_audit_working_paper(self, data: Dict[str, Any], output_path: str) -> str:
        """生成审计工作底稿"""
        return self.audit_generator.generate_audit_working_paper(data, output_path)

    def generate_excel_template(self, template_type: str, output_path: str) -> str:
        """生成Excel模板"""
        if template_type == "issue":
            return self.excel_generator.generate_audit_issue_template(output_path)
        elif template_type == "evidence":
            return self.excel_generator.generate_audit_evidence_template(output_path)
        elif template_type == "working_paper":
            return self.excel_generator.generate_audit_working_paper_template(output_path)
        elif template_type == "financial":
            return self.excel_generator.generate_financial_audit_template(output_path)
        else:
            raise ValueError(f"未知的模板类型: {template_type}")

    def clear_cache(self):
        """清空缓存"""
        self.parser.clear_cache()
