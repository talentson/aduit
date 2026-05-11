"""
报告导出引擎
支持PDF和Word格式的审计报告生成
"""

import os
import asyncio
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from dataclasses import dataclass
from app.core.logger import logger


@dataclass
class ReportConfig:
    """报告配置"""
    title: str = "审计报告"
    author: str = "审计系统"
    company: str = ""
    logo_path: Optional[str] = None
    page_size: str = "A4"
    font_family: str = "SimSun"
    font_size: int = 11
    heading_font_size: int = 16
    margin_top: float = 2.5
    margin_bottom: float = 2.5
    margin_left: float = 3.0
    margin_right: float = 2.0


@dataclass
class AuditFinding:
    """审计发现"""
    id: str
    title: str
    severity: str
    category: str
    description: str
    evidence: List[str]
    recommendation: str
    regulations: List[str]
    risk_level: str = "中"


@dataclass
class AuditReportData:
    """审计报告数据"""
    report_id: str
    report_title: str
    audit_period: str
    audit_scope: str
    audit_object: str
    findings: List[AuditFinding]
    summary: Dict[str, Any]
    conclusions: List[str]
    attachments: List[str]


class BaseReportExporter:
    """报告导出基类"""

    def __init__(self, config: ReportConfig):
        self.config = config

    def _build_styles(self) -> Dict[str, Any]:
        """构建样式"""
        return {
            "title": {
                "font_name": self.config.font_family,
                "font_size": self.config.heading_font_size,
                "bold": True,
                "alignment": "center",
                "space_after": 20
            },
            "heading1": {
                "font_name": self.config.font_family,
                "font_size": 14,
                "bold": True,
                "space_before": 15,
                "space_after": 10
            },
            "heading2": {
                "font_name": self.config.font_family,
                "font_size": 12,
                "bold": True,
                "space_before": 12,
                "space_after": 8
            },
            "body": {
                "font_name": self.config.font_family,
                "font_size": self.config.font_size,
                "alignment": "justify",
                "space_after": 6
            },
            "table_header": {
                "font_name": self.config.font_family,
                "font_size": 10,
                "bold": True,
                "background": "#4472C4",
                "text_color": "#FFFFFF"
            },
            "table_cell": {
                "font_name": self.config.font_family,
                "font_size": 10
            }
        }

    async def generate(self, report_data: AuditReportData, output_path: str) -> str:
        """生成报告"""
        raise NotImplementedError


class PDFReportExporter(BaseReportExporter):
    """PDF报告导出器"""

    async def generate(self, report_data: AuditReportData, output_path: str) -> str:
        """生成PDF报告"""
        try:
            from reportlab.lib.pagesizes import A4, letter
            from reportlab.lib.styles import ParagraphStyle
            from reportlab.lib.units import cm
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
            from reportlab.lib import colors
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont

            page_size = A4 if self.config.page_size == "A4" else letter

            pdfmetrics.registerFont(TTFont('SimSun', 'simsun.ttc'))
            pdfmetrics.registerFont(TTFont('SimHei', 'simhei.ttc'))

            doc = SimpleDocTemplate(
                output_path,
                pagesize=page_size,
                topMargin=self.config.margin_top * cm,
                bottomMargin=self.config.margin_bottom * cm,
                leftMargin=self.config.margin_left * cm,
                rightMargin=self.config.margin_right * cm
            )

            styles = self._build_styles()
            story = []

            title_style = ParagraphStyle(
                'CustomTitle',
                parent=styles["title"],
                fontName='SimHei',
                fontSize=self.config.heading_font_size,
                textColor=colors.HexColor("#1F4E79")
            )

            story.append(Paragraph(self.config.title, title_style))
            story.append(Spacer(1, 20))

            meta_info = [
                ["报告编号:", report_data.report_id],
                ["报告标题:", report_data.report_title],
                ["审计期间:", report_data.audit_period],
                ["审计范围:", report_data.audit_scope],
                ["被审计单位:", report_data.audit_object],
                ["生成时间:", datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
                ["生成人:", self.config.author]
            ]

            meta_table = Table(meta_info, colWidths=[80, 400])
            meta_table.setStyle(TableStyle([
                ('FONTNAME', (0, 0), (0, -1), 'SimHei'),
                ('FONTNAME', (1, 0), (1, -1), 'SimSun'),
                ('FONTSIZE', (0, 0), (-1, -1), 10),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('TEXTCOLOR', (0, 0), (0, -1), colors.HexColor("#1F4E79")),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ]))
            story.append(meta_table)
            story.append(Spacer(1, 30))

            story.append(Paragraph("一、审计概要", styles["heading1"]))
            summary_data = [
                ["发现问题总数", str(len(report_data.findings))],
                ["重大问题", str(sum(1 for f in report_data.findings if f.severity == "重大"))],
                ["重要问题", str(sum(1 for f in report_data.findings if f.severity == "重要"))],
                ["一般问题", str(sum(1 for f in report_data.findings if f.severity == "一般"))]
            ]
            summary_table = Table(summary_data, colWidths=[150, 100])
            summary_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (0, -1), colors.HexColor("#E7E6E6")),
                ('FONTNAME', (0, 0), (-1, -1), 'SimSun'),
                ('FONTSIZE', (0, 0), (-1, -1), 10),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('TOPPADDING', (0, 0), (-1, -1), 8),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ]))
            story.append(summary_table)
            story.append(Spacer(1, 20))

            if report_data.summary:
                story.append(Paragraph("总体评价:", styles["heading2"]))
                story.append(Paragraph(
                    report_data.summary.get("overall_assessment", "无"),
                    styles["body"]
                ))

            if report_data.findings:
                story.append(PageBreak())
                story.append(Paragraph("二、审计发现", styles["heading1"]))

                for i, finding in enumerate(report_data.findings, 1):
                    story.append(Paragraph(
                        f"{i}. [{finding.severity}] {finding.title}",
                        styles["heading2"]
                    ))

                    severity_colors = {
                        "重大": colors.HexColor("#C00000"),
                        "重要": colors.HexColor("#FF6B00"),
                        "一般": colors.HexColor("#FFC000")
                    }

                    finding_info = [
                        ["问题编号:", finding.id],
                        ["风险等级:", finding.risk_level],
                        ["问题类别:", finding.category],
                    ]
                    finding_table = Table(finding_info, colWidths=[80, 400])
                    finding_table.setStyle(TableStyle([
                        ('FONTNAME', (0, 0), (0, -1), 'SimHei'),
                        ('FONTNAME', (1, 0), (1, -1), 'SimSun'),
                        ('FONTSIZE', (0, 0), (-1, -1), 10),
                        ('TEXTCOLOR', (0, 0), (0, -1), colors.HexColor("#1F4E79")),
                        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
                    ]))
                    story.append(finding_table)
                    story.append(Spacer(1, 8))

                    story.append(Paragraph("<b>问题描述:</b>", styles["body"]))
                    story.append(Paragraph(finding.description, styles["body"]))
                    story.append(Spacer(1, 8))

                    if finding.evidence:
                        story.append(Paragraph("<b>证据材料:</b>", styles["body"]))
                        for evidence in finding.evidence:
                            story.append(Paragraph(f"• {evidence}", styles["body"]))
                        story.append(Spacer(1, 8))

                    if finding.regulations:
                        story.append(Paragraph("<b>依据法规:</b>", styles["body"]))
                        for reg in finding.regulations:
                            story.append(Paragraph(f"• {reg}", styles["body"]))
                        story.append(Spacer(1, 8))

                    story.append(Paragraph("<b>整改建议:</b>", styles["body"]))
                    story.append(Paragraph(finding.recommendation, styles["body"]))
                    story.append(Spacer(1, 15))

            if report_data.conclusions:
                story.append(PageBreak())
                story.append(Paragraph("三、审计结论", styles["heading1"]))
                for conclusion in report_data.conclusions:
                    story.append(Paragraph(f"• {conclusion}", styles["body"]))

            doc.build(story)

            logger.info(f"PDF report generated: {output_path}")
            return output_path

        except ImportError as e:
            logger.error(f"ReportLab not installed: {e}")
            raise Exception("PDF generation requires reportlab. Run: pip install reportlab")

        except Exception as e:
            logger.error(f"PDF generation failed: {e}")
            raise


class WordReportExporter(BaseReportExporter):
    """Word报告导出器"""

    async def generate(self, report_data: AuditReportData, output_path: str) -> str:
        """生成Word报告"""
        try:
            from docx import Document
            from docx.shared import Pt, Cm, RGBColor
            from docx.enum.text import WD_ALIGN_PARAGRAPH
            from docx.enum.table import WD_TABLE_ALIGNMENT
            from docx.oxml.ns import qn

            doc = Document()

            doc.styles['Normal'].font.name = self.config.font_family
            doc.styles['Normal']._element.rPr.rFonts.set(qn('w:eastAsia'), self.config.font_family)

            title = doc.add_heading(self.config.title, 0)
            title.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for run in title.runs:
                run.font.color.rgb = RGBColor(31, 78, 121)

            doc.add_paragraph()

            meta_table = doc.add_table(rows=7, cols=2)
            meta_table.style = 'Table Grid'
            meta_data = [
                ("报告编号:", report_data.report_id),
                ("报告标题:", report_data.report_title),
                ("审计期间:", report_data.audit_period),
                ("审计范围:", report_data.audit_scope),
                ("被审计单位:", report_data.audit_object),
                ("生成时间:", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
                ("生成人:", self.config.author)
            ]
            for i, (label, value) in enumerate(meta_data):
                meta_table.rows[i].cells[0].text = label
                meta_table.rows[i].cells[1].text = value
                meta_table.rows[i].cells[0].paragraphs[0].runs[0].bold = True

            doc.add_paragraph()

            doc.add_heading("一、审计概要", level=1)
            summary_table = doc.add_table(rows=4, cols=2)
            summary_table.style = 'Table Grid'
            summary_data = [
                ("发现问题总数", str(len(report_data.findings))),
                ("重大问题", str(sum(1 for f in report_data.findings if f.severity == "重大"))),
                ("重要问题", str(sum(1 for f in report_data.findings if f.severity == "重要"))),
                ("一般问题", str(sum(1 for f in report_data.findings if f.severity == "一般")))
            ]
            for i, (label, value) in enumerate(summary_data):
                summary_table.rows[i].cells[0].text = label
                summary_table.rows[i].cells[1].text = value

            doc.add_paragraph()

            if report_data.summary:
                doc.add_heading("总体评价", level=2)
                doc.add_paragraph(report_data.summary.get("overall_assessment", "无"))

            if report_data.findings:
                doc.add_heading("二、审计发现", level=1)

                for i, finding in enumerate(report_data.findings, 1):
                    severity_emoji = {"重大": "🔴", "重要": "🟠", "一般": "🟡"}.get(finding.severity, "⚪")
                    doc.add_heading(
                        f"{i}. {severity_emoji} [{finding.severity}] {finding.title}",
                        level=2
                    )

                    info_table = doc.add_table(rows=3, cols=2)
                    info_table.style = 'Table Grid'
                    info_table.rows[0].cells[0].text = "问题编号:"
                    info_table.rows[0].cells[1].text = finding.id
                    info_table.rows[1].cells[0].text = "风险等级:"
                    info_table.rows[1].cells[1].text = finding.risk_level
                    info_table.rows[2].cells[0].text = "问题类别:"
                    info_table.rows[2].cells[1].text = finding.category

                    doc.add_paragraph()

                    p = doc.add_paragraph()
                    p.add_run("问题描述:").bold = True
                    doc.add_paragraph(finding.description)

                    if finding.evidence:
                        p = doc.add_paragraph()
                        p.add_run("证据材料:").bold = True
                        for evidence in finding.evidence:
                            doc.add_paragraph(f"• {evidence}")

                    if finding.regulations:
                        p = doc.add_paragraph()
                        p.add_run("依据法规:").bold = True
                        for reg in finding.regulations:
                            doc.add_paragraph(f"• {reg}")

                    p = doc.add_paragraph()
                    p.add_run("整改建议:").bold = True
                    doc.add_paragraph(finding.recommendation)

                    doc.add_paragraph()

            if report_data.conclusions:
                doc.add_heading("三、审计结论", level=1)
                for conclusion in report_data.conclusions:
                    doc.add_paragraph(f"• {conclusion}")

            doc.save(output_path)

            logger.info(f"Word report generated: {output_path}")
            return output_path

        except ImportError as e:
            logger.error(f"python-docx not installed: {e}")
            raise Exception("Word generation requires python-docx. Run: pip install python-docx")

        except Exception as e:
            logger.error(f"Word generation failed: {e}")
            raise


class ReportExporterFactory:
    """报告导出工厂"""

    _exporters = {
        "pdf": PDFReportExporter,
        "docx": WordReportExporter,
        "word": WordReportExporter
    }

    @classmethod
    def create(cls, format_type: str, config: Optional[ReportConfig] = None) -> BaseReportExporter:
        """创建导出器"""
        exporter_class = cls._exporters.get(format_type.lower())
        if not exporter_class:
            raise ValueError(f"Unsupported format: {format_type}")

        return exporter_class(config or ReportConfig())

    @classmethod
    def supported_formats(cls) -> List[str]:
        """支持的格式"""
        return list(cls._exporters.keys())


async def export_report(
    report_data: AuditReportData,
    format_type: str,
    output_path: str,
    config: Optional[ReportConfig] = None
) -> str:
    """导出报告"""
    exporter = ReportExporterFactory.create(format_type, config)

    output_dir = Path(output_path).parent
    output_dir.mkdir(parents=True, exist_ok=True)

    return await exporter.generate(report_data, output_path)


def create_sample_report_data() -> AuditReportData:
    """创建示例报告数据"""
    findings = [
        AuditFinding(
            id="F-001",
            title="预算管理不规范",
            severity="重要",
            category="财务管理",
            description="部分项目预算编制粗糙，缺乏详细测算依据，导致预算执行偏差较大。",
            evidence=[
                "2025年Q3预算调整幅度超过原预算30%",
                "部分项目预算无详细分解方案"
            ],
            recommendation="建议完善预算编制流程，建立预算编制标准，加强预算审核力度。",
            regulations=["《预算法》第三十二条", "《行政事业单位内部控制规范》"]
        ),
        AuditFinding(
            id="F-002",
            title="采购流程存在风险",
            severity="一般",
            category="采购管理",
            description="部分采购项目未按规定进行公开招标，存在指定供应商的情况。",
            evidence=[
                "2025年采购项目中，有3项未进行招标",
                "单一来源采购审批手续不完整"
            ],
            recommendation="建议严格执行采购管理制度，规范招标流程，加强采购监督。",
            regulations=["《政府采购法》", "《招标投标法》"]
        )
    ]

    return AuditReportData(
        report_id="AR-2026-001",
        report_title="2025年度内部控制审计报告",
        audit_period="2025年1月1日至2025年12月31日",
        audit_scope="财务收支、采购管理、预算管理",
        audit_object="XX市财政局",
        findings=findings,
        summary={
            "overall_assessment": "本次审计发现各类问题共2项，其中重要问题1项，一般问题1项。建议被审计单位加强内部控制建设，完善相关管理制度。",
            "risk_rating": "中等"
        },
        conclusions=[
            "被审计单位内部控制体系基本健全，但执行层面存在不足",
            "部分管理流程需要进一步规范和优化",
            "建议建立问题整改跟踪机制"
        ],
        attachments=["附件1:详细审计底稿", "附件2:访谈记录"]
    )
