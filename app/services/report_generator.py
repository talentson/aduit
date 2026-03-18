from docx import Document
from docx.shared import Pt, Inches, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from pathlib import Path
from datetime import datetime
import uuid
import json

class ReportGenerator:
    """审计文书生成器 - 生成各类审计文书（标准模板版）"""
    
    TEMPLATES = {
        "evidence": {
            "title": "审计取证单",
            "doc_number": "审取〔{year}〕{code}",
            "sections": ["基本信息", "取证内容", "审计人员签名"],
            "template_file": "审计文书模板.docx"
        },
        "working_paper": {
            "title": "审计工作底稿",
            "doc_number": "审底〔{year}〕{code}",
            "sections": ["审计项目", "问题详情", "审计依据", "审计结论"],
            "template_file": "审计文书模板.docx"
        },
        "decision": {
            "title": "审计决定书",
            "doc_number": "审决〔{year}〕{code}",
            "sections": ["当事人信息", "审计查出问题", "处理处罚决定", "执行要求", "救济途径"],
            "template_file": "审计文书模板.docx"
        },
        "transfer": {
            "title": "审计移送处理书",
            "doc_number": "审移〔{year}〕{code}",
            "sections": ["移送原因", "移送事项", "移送依据", "处理要求"],
            "template_file": "审计文书模板.docx"
        },
        "draft_report": {
            "title": "审计报告征求意见稿",
            "doc_number": "审报征〔{year}〕{code}",
            "sections": ["审计基本情况", "审计评价", "审计查出问题", "审计建议", "征求意见说明"],
            "template_file": "审计文书2模板.docx"
        },
        "final_report": {
            "title": "审计报告",
            "doc_number": "审报〔{year}〕{code}",
            "sections": ["审计基本情况", "审计评价意见", "审计查出问题及处理意见", "审计建议", "附件"],
            "template_file": "审计文书2模板.docx"
        },
        "notification": {
            "title": "审计通知书",
            "doc_number": "审通〔{year}〕{code}",
            "sections": ["被审计单位", "审计项目", "审计范围和内容", "审计时间", "需要提供的资料", "审计组名单"],
            "template_file": "审计文书模板.docx"
        },
        "implementation_plan": {
            "title": "审计实施方案",
            "doc_number": "审方〔{year}〕{code}",
            "sections": ["审计目标", "审计范围和对象", "审计内容和重点", "审计方式和方法", "审计进度安排", "人员分工", "质量控制"],
            "template_file": "审计文书模板.docx"
        },
        "work_plan": {
            "title": "审计工作方案",
            "doc_number": "审工〔{year}〕{code}",
            "sections": ["工作目标", "工作范围", "工作内容", "工作步骤", "人员安排", "时间安排", "工作要求"],
            "template_file": "审计文书模板.docx"
        }
    }
    
    STANDARD_TEXT = {
        "authority_placeholder": "XX审计局",
        "legal_basis": "根据《中华人民共和国审计法》及其实施条例的规定",
        "time_limit": "自收到本决定之日起30日内",
        "appeal_right": "如对本决定不服，可在收到本决定之日起60日内，向上一级审计机关申请复议。",
        "transfer_notice": "以上涉嫌违纪违法事项移送纪检监察机关处理"
    }
    
    def __init__(self):
        self.output_dir = Path(__file__).resolve().parent.parent.parent / "outputs"
        self.output_dir.mkdir(exist_ok=True)
        self.template_dir = Path(__file__).resolve().parent.parent.parent
        self._template_cache = {}
    
    def _load_template(self, template_file: str) -> Document:
        """加载模板文件"""
        if template_file in self._template_cache:
            return self._template_cache[template_file]
        
        template_path = self.template_dir / template_file
        if template_path.exists():
            doc = Document(str(template_path))
            self._template_cache[template_file] = doc
            return doc
        return None
    
    def _replace_placeholders(self, doc: Document, data: dict):
        """替换模板中的占位符"""
        placeholders = {
            "{{project_name}}": data.get("project_name", ""),
            "{{audit_target}}": data.get("audit_target", ""),
            "{{audit_period}}": data.get("audit_period", ""),
            "{{project_name}}": data.get("project_name", ""),
            "{{audit_authority}}": data.get("audit_authority", "XX审计局"),
            "{{team_leader}}": data.get("team_leader", ""),
            "{{main_auditor}}": data.get("main_auditor", ""),
            "{{date}}": datetime.now().strftime("%Y年%m月%d日"),
        }
        
        for paragraph in doc.paragraphs:
            for placeholder, value in placeholders.items():
                if placeholder in paragraph.text:
                    paragraph.text = paragraph.text.replace(placeholder, value)
        
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    for paragraph in cell.paragraphs:
                        for placeholder, value in placeholders.items():
                            if placeholder in paragraph.text:
                                paragraph.text = paragraph.text.replace(placeholder, value)
    
    def _use_template(self, doc_type: str, data: dict) -> Document:
        """尝试使用模板，如果模板不存在则创建新文档"""
        template_info = self.TEMPLATES.get(doc_type, {})
        template_file = template_info.get("template_file")
        
        if template_file:
            template_doc = self._load_template(template_file)
            if template_doc:
                self._replace_placeholders(template_doc, data)
                return template_doc
        
        doc = Document()
        self._set_document_style(doc)
        return doc
    
    def generate(self, doc_type: str, data: dict) -> str:
        generators = {
            "evidence": self._generate_evidence,
            "working_paper": self._generate_working_paper,
            "decision": self._generate_decision,
            "transfer": self._generate_transfer,
            "draft_report": self._generate_draft_report,
            "final_report": self._generate_final_report,
            "notification": self._generate_notification,
            "implementation_plan": self._generate_implementation_plan,
            "work_plan": self._generate_work_plan
        }
        if doc_type not in generators:
            raise ValueError(f"不支持的文书类型: {doc_type}")
        return generators[doc_type](data)
    
    def _format_doc_number(self, doc_type: str) -> str:
        template = self.TEMPLATES.get(doc_type, {}).get("doc_number", "审〔{year}〕{code}")
        year = datetime.now().year
        code = uuid.uuid4().hex[:6].upper()
        return template.format(year=year, code=code)
    
    def _set_document_style(self, doc: Document):
        style = doc.styles['Normal']
        style.font.name = '宋体'
        style.font.size = Pt(12)
        style._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
        for paragraph in doc.paragraphs:
            paragraph.paragraph_format.line_spacing = 1.5
    
    def _add_header(self, doc: Document, title: str, center: bool = True):
        heading = doc.add_heading(title, level=1)
        heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in heading.runs:
            run.font.name = '黑体'
            run.font.size = Pt(22)
            run._element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')
    
    def _add_title(self, doc: Document, text: str, level: int = 2):
        heading = doc.add_heading(text, level=level)
        for run in heading.runs:
            run.font.name = '宋体'
            run.font.size = Pt(15)
            run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    
    def _add_paragraph(self, doc: Document, text: str, indent: float = 0):
        p = doc.add_paragraph(text)
        p.paragraph_format.first_line_indent = Cm(indent)
        p.paragraph_format.line_spacing = 1.5
        return p
    
    def _generate_evidence(self, data: dict) -> str:
        doc = self._use_template("evidence", data)
        
        doc_num = self._format_doc_number("evidence")
        
        self._add_header(doc, "审计取证单")
        doc.alignment = WD_ALIGN_PARAGRAPH.CENTER
        doc.add_paragraph(f"〔{doc_num}号〕")
        doc.add_paragraph("")
        
        table = doc.add_table(rows=8, cols=2)
        table.style = 'Table Grid'
        
        rows_data = [
            ("审计项目名称", data.get("project_name", "")),
            ("被审计单位", data.get("audit_target", "")),
            ("审计期间", data.get("audit_period", "")),
            ("取证地点", ""),
            ("取证日期", datetime.now().strftime("%Y年%m月%d日")),
            ("取证人（签名）", ""),
            ("被审计单位签收人", ""),
            ("取证编号", doc_num),
        ]
        
        for i, (label, value) in enumerate(rows_data):
            table.rows[i].cells[0].text = label
            table.rows[i].cells[1].text = value
        
        self._add_title(doc, "取证内容", 2)
        
        issues = data.get("issues", [])
        for idx, issue in enumerate(issues, 1):
            self._add_paragraph(doc, f"问题{idx}：{issue.get('category', '')}", 0.74)
            self._add_paragraph(doc, f"（1）问题描述：{issue.get('description', '')}", 0.74)
            self._add_paragraph(doc, f"（2）严重程度：{issue.get('severity', '')}", 0.74)
            self._add_paragraph(doc, f"（3）涉及金额：", 0.74)
            self._add_paragraph(doc, f"（4）审计建议：{issue.get('suggestion', '')}", 0.74)
            
            self._add_paragraph(doc, "证据清单：", 0.74)
            for ev_idx, ev in enumerate(issue.get("evidence", []), 1):
                self._add_paragraph(doc, f"   {ev_idx}. {ev}", 0.74)
            
            self._add_paragraph(doc, "")
        
        self._add_title(doc, "审计人员签名", 2)
        doc.add_paragraph("")
        doc.add_paragraph("")
        doc.add_paragraph(f"                           审计人员：___________________")
        doc.add_paragraph(f"                           日期：{datetime.now().strftime('%Y年%m月%d日')}")
        
        filename = f"审计取证单_{data.get('project_name', '未命名')}.docx"
        filepath = self.output_dir / filename
        doc.save(str(filepath))
        return str(filepath)
    
    def _generate_working_paper(self, data: dict) -> str:
        doc = self._use_template("working_paper", data)
        
        doc_num = self._format_doc_number("working_paper")
        
        self._add_header(doc, "审计工作底稿")
        doc.add_paragraph(f"审计项目：{data.get('project_name', '')}")
        doc.add_paragraph(f"被审计单位：{data.get('audit_target', '')}")
        doc.add_paragraph(f"审计期间：{data.get('audit_period', '')}")
        doc.add_paragraph(f"底稿编号：{doc_num}")
        doc.add_paragraph(f"编制日期：{datetime.now().strftime('%Y年%m月%d日')}")
        doc.add_paragraph(f"审计人员：")
        
        self._add_title(doc, "一、审计事项", 2)
        self._add_paragraph(doc, f"本次审计对{data.get('audit_target', '')}在{data.get('audit_period', '')}期间的财政财务收支情况进行了审计。")
        
        self._add_title(doc, "二、审计查出问题", 2)
        
        issues = data.get("issues", [])
        for idx, issue in enumerate(issues, 1):
            self._add_title(doc, f"（一）问题{idx}：{issue.get('category', '')}", 3)
            
            table = doc.add_table(rows=6, cols=2)
            table.style = 'Table Grid'
            
            table.rows[0].cells[0].text = "问题编号"
            table.rows[0].cells[1].text = issue.get("issue_id", "")
            table.rows[1].cells[0].text = "问题类别"
            table.rows[1].cells[1].text = issue.get("category", "")
            table.rows[2].cells[0].text = "问题描述"
            table.rows[2].cells[1].text = issue.get("description", "")
            table.rows[3].cells[0].text = "严重程度"
            table.rows[3].cells[1].text = issue.get("severity", "")
            table.rows[4].cells[0].text = "涉及金额"
            table.rows[4].cells[1].text = ""
            table.rows[5].cells[0].text = "审计建议"
            table.rows[5].cells[1].text = issue.get("suggestion", "")
            
            self._add_paragraph(doc, "")
            self._add_title(doc, "1. 法规依据", 3)
            for reg in issue.get("regulations", []):
                self._add_paragraph(doc, f"（{issue.get('regulations', []).index(reg)+1}）{reg}", 0.74)
            
            self._add_title(doc, "2. 审计取证", 3)
            for ev_idx, ev in enumerate(issue.get("evidence", []), 1):
                self._add_paragraph(doc, f"证据{ev_idx}：{ev}", 0.74)
            
            self._add_title(doc, "3. 审计结论", 3)
            self._add_paragraph(doc, f"经审计，该问题事实清楚，定性准确，建议{issue.get('suggestion', '')}。", 0.74)
            
            doc.add_paragraph("")
        
        self._add_title(doc, "三、审计人员意见", 2)
        self._add_paragraph(doc, "")
        doc.add_paragraph("审计组长：___________________    日期：")
        doc.add_paragraph("审计成员：___________________    日期：")
        
        filename = f"审计工作底稿_{data.get('project_name', '未命名')}.docx"
        filepath = self.output_dir / filename
        doc.save(str(filepath))
        return str(filepath)
    
    def _generate_decision(self, data: dict) -> str:
        doc = self._use_template("decision", data)
        
        doc_num = self._format_doc_number("decision")
        
        self._add_header(doc, "审计决定书")
        doc.add_paragraph("")
        doc.alignment = WD_ALIGN_PARAGRAPH.CENTER
        doc.add_paragraph(f"审决〔{datetime.now().year}〕{uuid.uuid4().hex[:6].upper()}")
        
        self._add_paragraph(doc, f"\n被审计单位：{data.get('audit_target', '')}")
        self._add_paragraph(doc, f"审计项目：{data.get('project_name', '')}")
        self._add_paragraph(doc, f"审计期间：{data.get('audit_period', '')}")
        
        self._add_title(doc, "一、审计查出主要问题", 2)
        
        issues = data.get("issues", [])
        major_issues = [i for i in issues if i.get("severity") == "重大"]
        important_issues = [i for i in issues if i.get("severity") == "重要"]
        
        if major_issues:
            self._add_title(doc, "（一）重大问题", 3)
            for idx, issue in enumerate(major_issues, 1):
                self._add_paragraph(doc, f"{idx}、{issue.get('category', '')}", 0.74)
                self._add_paragraph(doc, f"   事实：{issue.get('description', '')}", 0.74)
                self._add_paragraph(doc, f"   定性：{issue.get('category', '')}", 0.74)
                self._add_paragraph(doc, f"   依据：{issue.get('regulations', [])}", 0.74)
        
        if important_issues:
            self._add_title(doc, "（二）重要问题", 3)
            for idx, issue in enumerate(important_issues, 1):
                self._add_paragraph(doc, f"{idx}、{issue.get('category', '')}：{issue.get('description', '')}", 0.74)
        
        self._add_title(doc, "二、处理处罚决定", 2)
        
        for idx, issue in enumerate(issues, 1):
            self._add_paragraph(doc, f"问题{idx}：{issue.get('category', '')}", 0.74)
            self._add_paragraph(doc, f"   处理决定：{issue.get('suggestion', '')}", 0.74)
        
        self._add_title(doc, "三、执行要求", 2)
        self._add_paragraph(doc, f"1. 被审计单位应自收到本决定之日起30日内，将整改落实情况书面报告我局。")
        self._add_paragraph(doc, f"2. 被审计单位应在收到本决定后60日内执行完毕。")
        self._add_paragraph(doc, f"3. 如逾期不执行，我局将依法申请人民法院强制执行。")
        
        self._add_title(doc, "四、救济途径", 2)
        self._add_paragraph(doc, "被审计单位对本决定不服，可在收到本决定之日起60日内，向上一级审计机关申请复议，或者在收到本决定之日起6个月内，向有管辖权的人民法院提起诉讼。")
        
        doc.add_paragraph("")
        doc.add_paragraph("")
        doc.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        doc.add_paragraph(f"{data.get('audit_authority', 'XX审计局')}")
        doc.add_paragraph("")
        doc.add_paragraph(f"（印章）")
        doc.add_paragraph("")
        doc.add_paragraph(f"{datetime.now().strftime('%Y年%m月%d日')}")
        
        filename = f"审计决定书_{data.get('project_name', '未命名')}.docx"
        filepath = self.output_dir / filename
        doc.save(str(filepath))
        return str(filepath)
    
    def _generate_transfer(self, data: dict) -> str:
        doc = self._use_template("transfer", data)
        
        self._add_header(doc, "审计移送处理书")
        doc.add_paragraph("")
        doc.alignment = WD_ALIGN_PARAGRAPH.CENTER
        doc.add_paragraph(f"审移〔{datetime.now().year}〕{uuid.uuid4().hex[:6].upper()}")
        
        self._add_paragraph(doc, f"\n被审计（调查）单位：{data.get('audit_target', '')}")
        self._add_paragraph(doc, f"审计项目：{data.get('project_name', '')}")
        
        self._add_title(doc, "一、移送原因", 2)
        self._add_paragraph(doc, f"在审计过程中，发现被审计单位及相关人员涉嫌违纪违法，按照《中华人民共和国审计法》及相关规定，移送有关部门处理。")
        
        self._add_title(doc, "二、移送事项", 2)
        
        transfer_cases = data.get("transfer_cases", [])
        if not transfer_cases:
            transfer_cases = [
                {
                    "category": issue.get("category", "涉嫌违纪违法"),
                    "description": issue.get("description", ""),
                    "amount": "",
                    "basis": "《中国共产党纪律处分条例》《中华人民共和国监察法》等"
                }
                for issue in data.get("issues", [])
                if issue.get("severity") == "重大"
            ]
        
        for idx, case in enumerate(transfer_cases, 1):
            self._add_title(doc, f"（一）移送事项{idx}：{case.get('category', '')}", 3)
            
            table = doc.add_table(rows=4, cols=2)
            table.style = 'Table Grid'
            
            table.rows[0].cells[0].text = "移送类别"
            table.rows[0].cells[1].text = case.get("category", "")
            table.rows[1].cells[0].text = "主要事实"
            table.rows[1].cells[1].text = case.get("description", "")
            table.rows[2].cells[0].text = "涉及金额"
            table.rows[2].cells[1].text = case.get("amount", "")
            table.rows[3].cells[0].text = "移送依据"
            table.rows[3].cells[1].text = case.get("basis", "")
        
        self._add_title(doc, "三、移送依据", 2)
        self._add_paragraph(doc, "1. 《中华人民共和国审计法》第四十七条")
        self._add_paragraph(doc, "2. 《中华人民共和国审计法实施条例》第五十二条")
        self._add_paragraph(doc, "3. 《审计机关审计结果公告办理规定》")
        
        self._add_title(doc, "四、处理要求", 2)
        self._add_paragraph(doc, "请根据职责权限，依法依规处理，并将处理结果书面告知我局。")
        
        doc.add_paragraph("")
        doc.add_paragraph("")
        doc.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        doc.add_paragraph(f"{data.get('audit_authority', 'XX审计局')}")
        doc.add_paragraph(f"\n{datetime.now().strftime('%Y年%m月%d日')}")
        
        filename = f"审计移送处理书_{data.get('project_name', '未命名')}.docx"
        filepath = self.output_dir / filename
        doc.save(str(filepath))
        return str(filepath)
    
    def _generate_draft_report(self, data: dict) -> str:
        doc = self._use_template("draft_report", data)
        
        self._add_header(doc, f"关于{data.get('project_name', '')}的审计报告\n（征求意见稿）")
        
        doc.add_paragraph(f"\n被审计单位：{data.get('audit_target', '')}")
        doc.add_paragraph(f"审计项目：{data.get('project_name', '')}")
        doc.add_paragraph(f"审计时间：{data.get('audit_period', '')}")
        doc.add_paragraph(f"审计机关：{data.get('audit_authority', 'XX审计局')}")
        
        self._add_title(doc, "一、审计基本情况", 2)
        self._add_paragraph(doc, f"根据《中华人民共和国审计法》的规定，{data.get('audit_authority', 'XX审计局')}对{data.get('audit_target', '')}进行了审计。")
        self._add_paragraph(doc, f"审计期间为{data.get('audit_period', '')}。")
        self._add_paragraph(doc, "审计内容包括：财政预算执行情况、决算草案编制情况、财政财务管理情况、内部控制制度执行情况等。")
        
        self._add_title(doc, "二、审计评价意见", 2)
        self._add_paragraph(doc, f"总体来看，{data.get('audit_target', '')}能够认真贯彻执行党和国家方针政策，")
        self._add_paragraph(doc, "能够按照财政财务管理的规定进行会计核算，内部管理制度逐步健全，")
        self._add_paragraph(doc, "财政财务管理工作取得了一定成效。但在审计中也发现了一些需要纠正和改进的问题。")
        
        self._add_title(doc, "三、审计发现的主要问题", 2)
        
        issues = data.get("issues", [])
        for idx, issue in enumerate(issues, 1):
            self._add_title(doc, f"（一）问题{idx}：{issue.get('category', '')}", 3)
            
            self._add_paragraph(doc, f"1. 基本情况：{issue.get('description', '')}")
            self._add_paragraph(doc, f"2. 定性及依据：该问题违反了{issue.get('regulations', [])}的规定。")
            self._add_paragraph(doc, f"3. 审计建议：{issue.get('suggestion', '')}")
            
            self._add_paragraph(doc, "")
        
        self._add_title(doc, "四、审计建议", 2)
        self._add_paragraph(doc, f"（一）{data.get('audit_target', '')}应进一步加强财务管理，建立健全内部控制制度。")
        self._add_paragraph(doc, "（二）严格执行财经法规，规范财政资金使用，确保资金安全有效。")
        self._add_paragraph(doc, "（三）对审计发现的问题，要认真整改，落实责任追究制度。")
        
        self._add_title(doc, "五、征求意见说明", 2)
        self._add_paragraph(doc, "被审计单位对审计报告如有异议，请在收到报告之日起10日内提出书面意见。逾期未提出书面意见，视为无异议。")
        
        doc.add_paragraph("")
        doc.add_paragraph("")
        doc.add_paragraph(f"{data.get('audit_authority', 'XX审计局')}")
        doc.add_paragraph(f"\n{datetime.now().strftime('%Y年%m月%d日')}")
        
        filename = f"审计报告征求意见稿_{data.get('project_name', '未命名')}.docx"
        filepath = self.output_dir / filename
        doc.save(str(filepath))
        return str(filepath)
    
    def _generate_final_report(self, data: dict) -> str:
        doc = self._use_template("final_report", data)
        
        self._add_header(doc, f"关于{data.get('project_name', '')}的审计报告")
        
        doc.add_paragraph("")
        doc.alignment = WD_ALIGN_PARAGRAPH.CENTER
        doc.add_paragraph(f"审报〔{datetime.now().year}〕{uuid.uuid4().hex[:6].upper()}")
        
        self._add_paragraph(doc, f"\n被审计单位：{data.get('audit_target', '')}")
        doc.add_paragraph(f"审计项目：{data.get('project_name', '')}")
        doc.add_paragraph(f"审计期间：{data.get('audit_period', '')}")
        doc.add_paragraph(f"审计机关：{data.get('audit_authority', 'XX审计局')}")
        doc.add_paragraph(f"报告日期：{datetime.now().strftime('%Y年%m月%d日')}")
        
        self._add_title(doc, "一、审计基本情况", 2)
        self._add_paragraph(doc, f"根据《中华人民共和国审计法》及其实施条例的规定，{data.get('audit_authority', 'XX审计局')}对{data.get('audit_target', '')}进行了审计。")
        self._add_paragraph(doc, f"审计重点：财政预算执行情况、决算草案编制情况、财政财务管理情况、国有资产管理情况、内部控制制度执行情况等。")
        self._add_paragraph(doc, "审计方法：采取就地审计与送达审计相结合的方法，主要通过查阅账簿凭证、核对数据、延伸调查等方式进行。")
        
        self._add_title(doc, "二、审计评价意见", 2)
        self._add_paragraph(doc, f"审计结果表明，{data.get('audit_target', '')}能够认真贯彻执行党和国家方针政策，")
        self._add_paragraph(doc, "认真落实党委政府的决策部署，在财务管理方面做了大量工作。")
        self._add_paragraph(doc, "单位内部管理制度逐步健全，会计核算基本规范，财政资金使用总体规范。")
        self._add_paragraph(doc, "但审计也发现了一些违规违纪问题，需要引起重视并加以整改。")
        
        self._add_title(doc, "三、审计发现的主要问题及处理意见", 2)
        
        issues = data.get("issues", [])
        for idx, issue in enumerate(issues, 1):
            self._add_title(doc, f"（一）问题{idx}：{issue.get('category', '')}", 3)
            
            self._add_paragraph(doc, f"1. 问题描述：{issue.get('description', '')}")
            self._add_paragraph(doc, f"2. 法规依据：{', '.join(issue.get('regulations', []))}")
            self._add_paragraph(doc, f"3. 审计处理意见：{issue.get('suggestion', '')}")
            
            self._add_paragraph(doc, "")
        
        self._add_title(doc, "四、审计建议", 2)
        
        recommendations = data.get("recommendations", [])
        if recommendations:
            for idx, rec in enumerate(recommendations, 1):
                self._add_paragraph(doc, f"（{idx}）{rec}")
        else:
            self._add_paragraph(doc, "（一）进一步完善内部控制制度，建立健全财务监督机制。")
            self._add_paragraph(doc, "（二）加强财务管理和会计核算，规范财政资金使用程序。")
            self._add_paragraph(doc, "（三）严格执行财经法规，杜绝违规违纪问题的发生。")
            self._add_paragraph(doc, "（四）加强资产管理，确保国有资产安全完整。")
            self._add_paragraph(doc, "（五）对审计发现的问题，认真进行整改，落实责任追究制度。")
        
        self._add_title(doc, "五、附件", 2)
        self._add_paragraph(doc, "1. 审计取证单")
        self._add_paragraph(doc, "2. 审计工作底稿")
        self._add_paragraph(doc, "3. 审计决定书")
        
        doc.add_paragraph("")
        doc.add_paragraph("")
        doc.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        doc.add_paragraph(f"{data.get('audit_authority', 'XX审计局')}")
        doc.add_paragraph("")
        doc.add_paragraph(f"{datetime.now().strftime('%Y年%m月%d日')}")
        
        filename = f"审计报告_{data.get('project_name', '未命名')}.docx"
        filepath = self.output_dir / filename
        doc.save(str(filepath))
        return str(filepath)
    
    def _generate_notification(self, data: dict) -> str:
        doc = self._use_template("notification", data)
        
        doc_num = self._format_doc_number("notification")
        
        self._add_header(doc, "审计通知书")
        doc.add_paragraph("")
        doc.alignment = WD_ALIGN_PARAGRAPH.CENTER
        doc.add_paragraph(f"审通〔{datetime.now().year}〕{uuid.uuid4().hex[:6].upper()}")
        doc.add_paragraph("")
        
        p = doc.add_paragraph(f"被审计单位：{data.get('audit_target', '')}")
        
        doc.add_heading("一、审计项目", level=2)
        doc.add_paragraph(data.get('project_name', ''))
        
        doc.add_heading("二、审计依据", level=2)
        doc.add_paragraph("根据《中华人民共和国审计法》及其实施条例的规定")
        
        doc.add_heading("三、审计范围和内容", level=2)
        doc.add_paragraph(f"审计范围：{data.get('audit_target', '')}在{data.get('audit_period', '')}期间")
        
        doc.add_heading("四、审计时间", level=2)
        doc.add_paragraph(f"审计时间：{data.get('audit_period', '')}")
        
        doc.add_heading("五、需要提供的资料", level=2)
        doc.add_paragraph("1. 会计凭证、账簿、报表")
        doc.add_paragraph("2. 预算编制、执行相关资料")
        doc.add_paragraph("3. 内部控制制度文件")
        
        doc.add_heading("六、审计组名单", level=2)
        doc.add_paragraph(f"审计组长：{data.get('team_leader', 'XXX')}")
        doc.add_paragraph(f"审计主审：{data.get('main_auditor', 'XXX')}")
        
        doc.add_paragraph("")
        doc.add_paragraph("特此通知。")
        doc.add_paragraph("")
        doc.add_paragraph("")
        doc.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        doc.add_paragraph(f"{data.get('audit_authority', 'XX审计局')}")
        doc.add_paragraph(f"{datetime.now().strftime('%Y年%m月%d日')}")
        
        filename = f"审计通知书_{data.get('project_name', '未命名')}.docx"
        filepath = self.output_dir / filename
        doc.save(str(filepath))
        return str(filepath)
    
    def _generate_implementation_plan(self, data: dict) -> str:
        doc = self._use_template("implementation_plan", data)
        
        doc_num = self._format_doc_number("implementation_plan")
        
        self._add_header(doc, "审计实施方案")
        doc.add_paragraph("")
        doc.add_paragraph(f"项目名称：{data.get('project_name', '')}")
        doc.add_paragraph(f"被审计单位：{data.get('audit_target', '')}")
        doc.add_paragraph(f"审计期间：{data.get('audit_period', '')}")
        
        doc.add_heading("一、审计目标", level=2)
        doc.add_paragraph("总体目标：揭露和反映财政财务收支的真实、合法和效益情况")
        
        doc.add_heading("二、审计范围和对象", level=2)
        doc.add_paragraph(f"审计范围：{data.get('audit_target', '')}")
        
        doc.add_heading("三、审计内容和重点", level=2)
        doc.add_paragraph("1. 预算编制和执行情况")
        doc.add_paragraph("2. 财政收入管理情况")
        doc.add_paragraph("3. 财政支出管理情况")
        doc.add_paragraph("4. 国有资产管理情况")
        
        doc.add_heading("四、审计方式和方法", level=2)
        doc.add_paragraph("采取就地审计与送达审计相结合的方式")
        
        doc.add_heading("五、审计进度安排", level=2)
        table = doc.add_table(rows=4, cols=3)
        table.style = 'Table Grid'
        table.rows[0].cells[0].text = "阶段"
        table.rows[0].cells[1].text = "工作内容"
        table.rows[0].cells[2].text = "时间安排"
        table.rows[1].cells[0].text = "准备阶段"
        table.rows[1].cells[1].text = "制定方案、下发通知"
        table.rows[1].cells[2].text = "第1-5天"
        table.rows[2].cells[0].text = "实施阶段"
        table.rows[2].cells[1].text = "现场审计"
        table.rows[2].cells[2].text = "第6-25天"
        table.rows[3].cells[0].text = "报告阶段"
        table.rows[3].cells[1].text = "起草报告"
        table.rows[3].cells[2].text = "第26-35天"
        
        doc.add_heading("六、人员分工", level=2)
        doc.add_paragraph(f"审计组长：{data.get('team_leader', 'XXX')}")
        doc.add_paragraph(f"审计主审：{data.get('main_auditor', 'XXX')}")
        
        doc.add_heading("七、质量控制", level=2)
        doc.add_paragraph("1. 严格执行审计质量控制制度")
        doc.add_paragraph("2. 审计证据要真实、充分")
        doc.add_paragraph("3. 审计报告要事实清楚、定性准确")
        
        doc.add_paragraph("")
        doc.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        doc.add_paragraph("审计组长：___________________")
        doc.add_paragraph(f"{datetime.now().strftime('%Y年%m月%d日')}")
        
        filename = f"审计实施方案_{data.get('project_name', '未命名')}.docx"
        filepath = self.output_dir / filename
        doc.save(str(filepath))
        return str(filepath)
    
    def _generate_work_plan(self, data: dict) -> str:
        doc = self._use_template("work_plan")
        if not doc:
            doc = Document()
            self._set_document_style(doc)
        
        self._add_header(doc, "审计工作方案")
        doc.add_paragraph("")
        doc.add_paragraph(f"项目名称：{data.get('project_name', '')}")
        doc.add_paragraph(f"被审计单位：{data.get('audit_target', '')}")
        doc.add_paragraph(f"编制日期：{datetime.now().strftime('%Y年%m月%d日')}")
        
        doc.add_heading("一、工作目标", level=2)
        doc.add_paragraph("全面审计财政财务收支情况，揭露问题、规范管理、促进整改")
        
        doc.add_heading("二、工作范围", level=2)
        doc.add_paragraph(f"审计范围：{data.get('audit_target', '')}")
        
        doc.add_heading("三、工作内容", level=2)
        doc.add_paragraph("1. 预算管理情况审计")
        doc.add_paragraph("2. 收入管理情况审计")
        doc.add_paragraph("3. 支出管理情况审计")
        doc.add_paragraph("4. 资产管理情况审计")
        
        doc.add_heading("四、工作步骤", level=2)
        doc.add_paragraph("第一步：审前准备")
        doc.add_paragraph("第二步：现场实施")
        doc.add_paragraph("第三步：汇总分析")
        doc.add_paragraph("第四步：报告阶段")
        doc.add_paragraph("第五步：整改跟踪")
        
        doc.add_heading("五、人员安排", level=2)
        doc.add_paragraph(f"组长：{data.get('team_leader', 'XXX')}")
        doc.add_paragraph(f"主审：{data.get('main_auditor', 'XXX')}")
        
        doc.add_heading("六、工作要求", level=2)
        doc.add_paragraph("1. 严格执行审计实施方案")
        doc.add_paragraph("2. 依法审计、文明审计")
        doc.add_paragraph("3. 实事求是、客观公正")
        
        filename = f"审计工作方案_{data.get('project_name', '未命名')}.docx"
        filepath = self.output_dir / filename
        doc.save(str(filepath))
        return str(filepath)
