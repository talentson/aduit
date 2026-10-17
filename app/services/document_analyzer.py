"""文档智能分析模块 - 提取关键数据、识别审计问题、关联法规。

功能:
  - 结构化解析 DOCX/PDF/Excel 文档（标题、段落、表格）
  - 提取嵌入附件（DOCX中的图片和嵌入对象）
  - 自动识别关键信息：金额、日期、单位名称、法规引用、合同条款
  - 基于规则引擎自动关联审计发现问题
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from app.core.logging import get_logger

logger = get_logger("audit.doc_analyzer")


@dataclass
class KeyFact:
    """文档中提取的关键事实。"""
    fact_type: str
    value: str
    context: str = ""
    position: str = ""
    confidence: float = 1.0


@dataclass
class DetectedIssue:
    """文档中识别出的潜在审计问题。"""
    issue_type: str
    description: str
    severity: str
    evidence_text: str
    related_regulation: str = ""
    related_regulation_article: str = ""
    amount: float | None = None
    confidence: float = 0.0


@dataclass
class DocumentStructure:
    """文档结构化解析结果。"""
    title: str = ""
    headings: list[dict] = field(default_factory=list)
    paragraphs: list[str] = field(default_factory=list)
    tables: list[list[list[str]]] = field(default_factory=list)
    attachments: list[dict] = field(default_factory=list)
    key_facts: list[KeyFact] = field(default_factory=list)
    detected_issues: list[DetectedIssue] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


# ─── 正则表达式模式 ───

_AMOUNT_PATTERNS = [
    re.compile(r"(?:人民币|金额|合计|共计|总价|价款|造价|投资|拨款|支付|支出|收入|费用)?([￥¥]?\s*[\d,]+\.?\d*)\s*(万元|元|亿元|万)"),
    re.compile(r"([￥¥])\s*([\d,]+\.?\d*)"),
    re.compile(r"(\d[\d,]*\.?\d*)\s*(万元|亿元)"),
]

_DATE_PATTERNS = [
    re.compile(r"(\d{4})\s*[年/-]\s*(\d{1,2})\s*[月/-]\s*(\d{1,2})\s*日?"),
    re.compile(r"(\d{4})\.(\d{1,2})\.(\d{1,2})"),
]

_REGULATION_REF_PATTERNS = [
    re.compile(r"《([^》]+)》(?:第([一二三四五六七八九十百千\d]+)条)?"),
    re.compile(r"依据\s*《?([^》，。；,;]+法|条例|规定|办法|准则|规范)》?"),
    re.compile(r"根据\s*《?([^》，。；,;]+法|条例|规定|办法|准则|规范)》?"),
    re.compile(r"按照\s*《?([^》，。；,;]+法|条例|规定|办法|准则|规范)》?"),
]

_COMPANY_PATTERNS = [
    re.compile(r"(?:被审计单位|建设单位|甲方|乙方|采购单位|供货单位|中标单位|承包单位|施工单位)[:：]\s*([^\n，。；,;]{3,40})"),
    re.compile(r"([\u4e00-\u9fa5]{2,}(?:有限公司|有限责任公司|集团|股份公司|事务所|管理局|委员会|办事处|人民政府|财政局|审计局|住建局|交通局|教育局|卫生局))"),
]

_CONTRACT_PATTERNS = [
    re.compile(r"合同(?:编号|号)?[:：\s]*([A-Za-z0-9\-—_/（）()中文]{3,30})"),
    re.compile(r"(?:签订|签署|订立)(?:了)?(.{0,10}合同)"),
]

_PROJECT_PATTERNS = [
    re.compile(r"(?:项目名称|项目|工程名称|工程)[:：]\s*([^\n，。；,;]{4,50})"),
]

_BANK_ACCOUNT_PATTERNS = [
    re.compile(r"(?:银行账号|账号|账户|bank\s*account)[:：\s]*(\d{12,25})"),
    re.compile(r"(?:开户行|开户银行)[:：]\s*([^\n，。；,;]{4,30})"),
]

_ID_NUMBER_PATTERNS = [
    re.compile(r"(?:身份证(?:号|号码)?|id\s*card|id\s*number|统一社会信用代码|社会信用代码)[:：\s]*([0-9A-Z]{15,20})"),
    re.compile(r"\b(\d{17}[\dXx])\b"),
    re.compile(r"\b(\d{15})\b"),
]

_PHONE_PATTERNS = [
    re.compile(r"(?:电话|手机|联系方式|联系电话|Tel|Phone)[:：\s]*([0-9\-—\s]{7,20})"),
    re.compile(r"(?<!\d)(1[3-9]\d{9})(?!\d)"),
]

_PROJECT_CODE_PATTERNS = [
    re.compile(r"(?:项目编号|项目代码|工程编号|招标编号|采购编号)[:：\s]*([A-Za-z0-9\-—_/（）()]{3,30})"),
]

_VOUCHER_PATTERNS = [
    re.compile(r"(?:凭证号|凭证字号|记账凭证)[:：\s]*([记收付转字第0-9\-—号]+号?|\d+)"),
    re.compile(r"(?:发票号码|发票号|invoice)[:：\s]*(\d{8,20})"),
]

# ─── 审计问题检测规则 ───

AUDIT_ISSUE_RULES: list[dict] = [
    {
        "id": "no_bidding",
        "name": "未招标先行施工/采购",
        "severity": "重大",
        "patterns": [
            re.compile(r"(?:未(?:按规定)?(?:进行)?(?:公开)?(?:组织)?招标|应招未招|直接发包|直接委托|直接指定|未经招标)"),
            re.compile(r"(?:先施工|先建设|先行(?:进场)?(?:施工)?|边设计边施工|未招(?:标)?先(?:建|干|施工))"),
            re.compile(r"(?:先行(?:进场)?施工|进场施工).{0,20}(?:未(?:进行|公开)?招标|未办理招标)"),
        ],
        "regulation": "中华人民共和国招标投标法",
        "keywords": ["未招标", "直接发包", "直接委托", "先施工"],
    },
    {
        "id": "over_budget",
        "name": "超概算/超预算",
        "severity": "重要",
        "patterns": [
            re.compile(r"(?:超(?:概算|预算|估算|标准|批复)|概算外|预算外|超支|投资超)"),
            re.compile(r"(?:超出|超过|突破).{0,15}(?:概算|预算|计划|批复|控制价|投资额)"),
        ],
        "regulation": "基本建设财务规则",
        "keywords": ["超概算", "超预算", "超支"],
    },
    {
        "id": "false_invoice",
        "name": "虚开发票/虚假发票",
        "severity": "重大",
        "patterns": [
            re.compile(r"(?:虚开(?:发票|增值税发票)|虚假发票|假发票|发票真伪|大头小尾|阴阳发票|套开发票)"),
            re.compile(r"(?:无真实交易|无实际业务|发票(?:金额|内容).{0,10}(?:与实际不符|不一致|不符))"),
        ],
        "regulation": "中华人民共和国税收征收管理法",
        "keywords": ["虚开发票", "虚假发票"],
    },
    {
        "id": "misappropriation",
        "name": "截留挪用专项资金",
        "severity": "重大",
        "patterns": [
            re.compile(r"(?:截留|挪用|挤占|套取|骗取|骗取套取|虚报冒领).{0,15}(?:专项资金|财政资金|项目资金|补助资金|保障金|扶贫资金|救灾资金)"),
            re.compile(r"(?:专项资金|财政资金).{0,15}(?:被挪用|被截留|被挤占|挪作他用)"),
        ],
        "regulation": "财政违法行为处罚处分条例",
        "keywords": ["截留", "挪用", "套取"],
    },
    {
        "id": "illegal_subcontract",
        "name": "违法分包/转包",
        "severity": "重大",
        "patterns": [
            re.compile(r"(?:违法分包|违规分包|非法转包|违法转包|层层转包|转包工程|分包给无资质)"),
            re.compile(r"(?:借用资质|挂靠资质|以他人名义投标|允许他人以本单位名义)"),
        ],
        "regulation": "中华人民共和国建筑法",
        "keywords": ["违法分包", "转包", "挂靠"],
    },
    {
        "id": "overpayment",
        "name": "多付/超付工程款",
        "severity": "重要",
        "patterns": [
            re.compile(r"(?:多计|多付|超付|重复计算|虚增|高套定额|高套单价).{0,15}(?:工程款|价款|造价|费用)"),
            re.compile(r"(?:工程量(?:虚增|多计|不实)|材料价差|虚假签证)"),
        ],
        "regulation": "建设工程价款结算暂行办法",
        "keywords": ["多计工程款", "虚增", "超付"],
    },
    {
        "id": "hidden_funds",
        "name": "私设小金库/账外账",
        "severity": "重大",
        "patterns": [
            re.compile(r"(?:小金库|账外账|账外资金|账外经营|公款私存|私存私放|坐收坐支|收入不入账)"),
            re.compile(r"(?:隐瞒收入|截留收入|转移资金|设置账外)"),
        ],
        "regulation": "财政违法行为处罚处分条例",
        "keywords": ["小金库", "账外账", "公款私存"],
    },
    {
        "id": "collusive_bidding",
        "name": "围标串标",
        "severity": "重大",
        "patterns": [
            re.compile(r"(?:围标|串标|串通投标|串通招标|陪标|轮流中标|约定中标)"),
            re.compile(r"(?:投标文件(?:异常一致|相同|雷同)|报价呈规律性差异)"),
        ],
        "regulation": "中华人民共和国招标投标法",
        "keywords": ["围标", "串标", "串通投标"],
    },
    {
        "id": "irregular_allowance",
        "name": "违规发放津补贴",
        "severity": "重要",
        "patterns": [
            re.compile(r"(?:违规发放|超标准发放|滥发|变相发放).{0,15}(?:津补贴|津贴|补贴|奖金|福利|过节费|慰问费)"),
            re.compile(r"(?:自行设立项目|自定标准).{0,15}(?:发放|补贴|奖金)"),
        ],
        "regulation": "财政违法行为处罚处分条例",
        "keywords": ["违规发放", "津补贴"],
    },
    {
        "id": "change_no_approval",
        "name": "工程变更未经审批",
        "severity": "重要",
        "patterns": [
            re.compile(r"(?:工程变更|设计变更|变更签证).{0,20}(?:未(?:按规定)?审批|未报批|未经批准|先实施后审批)"),
            re.compile(r"(?:签证不实|虚假签证|事后补签|签证手续不全)"),
        ],
        "regulation": "政府投资项目审计规定",
        "keywords": ["变更未审批", "虚假签证"],
    },
    {
        "id": "assets_idle",
        "name": "资产闲置/资金沉淀",
        "severity": "一般",
        "patterns": [
            re.compile(r"(?:资产闲置|资金闲置|资金沉淀|闲置资金|长期挂账|存量资金|资金未使用|工程停工)"),
            re.compile(r"(?:财政资金).{0,15}(?:闲置|沉淀|未发挥效益|使用效益低)"),
        ],
        "regulation": "中华人民共和国预算法",
        "keywords": ["闲置", "沉淀", "挂账"],
    },
    {
        "id": "split_project",
        "name": "拆分项目规避招标",
        "severity": "重要",
        "patterns": [
            re.compile(r"(?:拆分项目|化整为零|拆分工程|分段招标|分批采购).{0,15}(?:规避招标|规避公开招标)"),
            re.compile(r"(?:将项目).{0,15}(?:拆分|分割|化整为零)"),
        ],
        "regulation": "中华人民共和国招标投标法",
        "keywords": ["拆分", "化整为零", "规避招标"],
    },
    {
        "id": "contract_irregular",
        "name": "合同签订不规范",
        "severity": "一般",
        "patterns": [
            re.compile(r"(?:合同条款|合同约定).{0,15}(?:不明确|不严谨|不完善|不规范|模糊|缺项|漏洞)"),
            re.compile(r"(?:未签订合同|合同签订滞后|先施工后签合同|与中标合同不一致|黑白合同)"),
        ],
        "regulation": "中华人民共和国民法典(合同编)",
        "keywords": ["合同不规范", "未签合同"],
    },
    {
        "id": "high_price_procurement",
        "name": "采购价格偏高",
        "severity": "一般",
        "patterns": [
            re.compile(r"(?:采购价格|采购价|中标价|合同价).{0,15}(?:高于|明显高于|超过|偏离).{0,15}(?:市场价|预算价|控制价|平均价)"),
            re.compile(r"(?:价格虚高|溢价|高价采购)"),
        ],
        "regulation": "中华人民共和国政府采购法",
        "keywords": ["价格偏高", "虚高"],
    },
    {
        "id": "unauthorized_agent",
        "name": "无资质/超资质承接工程",
        "severity": "重大",
        "patterns": [
            re.compile(r"(?:无资质|超越资质|资质不符|不具备(?:相应)?资质|超资质(?:等级)?(?:承接|承揽))"),
            re.compile(r"(?:借用资质|挂靠).{0,10}(?:承接|承揽|承包)"),
        ],
        "regulation": "中华人民共和国建筑法",
        "keywords": ["无资质", "超越资质", "挂靠"],
    },
    {
        "id": "accounting_violation",
        "name": "会计核算不规范",
        "severity": "一般",
        "patterns": [
            re.compile(r"(?:会计核算|账务处理|记账).{0,15}(?:不规范|不合规|不正确|错误|混乱)"),
            re.compile(r"(?:白条(?:入账|抵库)|坐支现金|公款私存|账实不符)"),
        ],
        "regulation": "中华人民共和国会计法",
        "keywords": ["会计核算", "白条入账", "账实不符"],
    },
]


class DocumentAnalyzer:
    """文档智能分析器。"""

    def __init__(self):
        self.issue_rules = AUDIT_ISSUE_RULES

    def analyze_text(self, text: str, doc_type: str = "") -> DocumentStructure:
        """对纯文本进行智能分析。"""
        result = DocumentStructure()

        if not text or not text.strip():
            return result

        lines = text.split("\n")
        for line in lines:
            line = line.strip()
            if not line:
                continue
            if len(line) < 100 and (
                line.startswith(("一、", "二、", "三、", "四、", "五、", "六、", "七、", "八、", "九、", "十、"))
                or re.match(r"^第[一二三四五六七八九十]+[章节篇部分]", line)
                or re.match(r"^\d+[\.、)\s]", line)
            ):
                result.headings.append({"level": 1, "text": line})
            else:
                result.paragraphs.append(line)

        if result.paragraphs:
            result.title = result.paragraphs[0][:100]

        result.key_facts = self._extract_key_facts(text)
        result.detected_issues = self._detect_issues(text)
        result.metadata = self._extract_metadata(text)

        return result

    def _extract_docx_metadata(self, core) -> dict:
        return {
            "author": core.author or "",
            "created": str(core.created) if core.created else "",
            "modified": str(core.modified) if core.modified else "",
            "title": core.title or "",
            "subject": core.subject or "",
        }

    def _process_docx_paragraph(self, para, result: DocumentStructure) -> None:
        text = para.text.strip()
        if not text:
            return
        style_name = (para.style.name if para.style else "") or ""
        is_bold = any(run.bold for run in para.runs if run.text.strip())
        is_centered = False
        try:
            from docx.enum.text import WD_ALIGN_PARAGRAPH
            is_centered = para.alignment == WD_ALIGN_PARAGRAPH.CENTER
        except Exception:
            pass
        if style_name.startswith("Heading") or style_name.startswith("标题"):
            try:
                level = int(re.search(r"\d+", style_name).group()) if re.search(r"\d+", style_name) else 1
            except Exception:
                level = 1
            result.headings.append({"level": level, "text": text})
            if level == 1 and not result.title:
                result.title = text
        elif is_centered and is_bold and len(text) <= 60 and not result.title:
            result.title = text
            result.headings.append({"level": 1, "text": text})
        else:
            result.paragraphs.append(text)
            if not result.title and is_bold and len(text) <= 80 and len(result.paragraphs) <= 3:
                result.title = text

    def _extract_docx_tables(self, doc) -> list[list[list[str]]]:
        tables: list[list[list[str]]] = []
        for table in doc.tables:
            tbl: list[list[str]] = []
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]
                tbl.append(cells)
            if tbl:
                tables.append(tbl)
        return tables

    def _append_docx_attachment(self, attachments: list[dict], part, att_type: str) -> None:
        try:
            attachments.append({
                "type": att_type,
                "filename": part.partname.split("/")[-1] if part.partname else att_type,
                "content_type": part.content_type,
                "size": len(part.blob) if hasattr(part, "blob") else 0,
            })
        except Exception:
            pass

    def _extract_docx_attachments(self, doc) -> list[dict]:
        attachments: list[dict] = []
        for rel in doc.part.rels.values():
            if "image" in rel.reltype:
                self._append_docx_attachment(attachments, rel.target_part, "image")
            elif "package" in rel.reltype or "oleObject" in rel.reltype or "embedded" in rel.reltype.lower():
                self._append_docx_attachment(attachments, rel.target_part, "embedded")
        return attachments

    def _build_docx_full_text(self, result: DocumentStructure) -> str:
        full_text = "\n".join(result.paragraphs + [h["text"] for h in result.headings])
        for tbl in result.tables:
            for row in tbl:
                full_text += "\n" + " | ".join(row)
        return full_text

    def parse_docx(self, file_path: str | Path) -> DocumentStructure:
        """结构化解析 DOCX 文档。"""
        result = DocumentStructure()
        path = Path(file_path)
        if not path.exists():
            return result

        try:
            from docx import Document

            doc = Document(str(file_path))

            core = doc.core_properties
            result.metadata = self._extract_docx_metadata(core)
            if core.title:
                result.title = core.title

            for para in doc.paragraphs:
                self._process_docx_paragraph(para, result)

            result.tables = self._extract_docx_tables(doc)
            result.attachments = self._extract_docx_attachments(doc)

            full_text = self._build_docx_full_text(result)
            result.key_facts = self._extract_key_facts(full_text)
            result.detected_issues = self._detect_issues(full_text)

            logger.info(
                "DOCX 解析完成: %d 段落, %d 标题, %d 表格, %d 附件, %d 关键事实, %d 潜在问题",
                len(result.paragraphs), len(result.headings), len(result.tables),
                len(result.attachments), len(result.key_facts), len(result.detected_issues),
            )

        except ImportError:
            logger.warning("python-docx 未安装，无法解析 DOCX")
        except Exception as e:
            logger.error("DOCX 解析失败: %s", e, exc_info=True)

        return result

    def parse_pdf(self, file_path: str | Path) -> DocumentStructure:
        """结构化解析 PDF 文档。"""
        result = DocumentStructure()
        path = Path(file_path)
        if not path.exists():
            return result

        try:
            import fitz
            doc = fitz.open(str(path))

            result.metadata = {
                "pages": len(doc),
                "title": doc.metadata.get("title", ""),
                "author": doc.metadata.get("author", ""),
                "format": "pdf",
            }

            full_text_parts: list[str] = []
            for page_num, page in enumerate(doc):
                text = page.get_text()
                if text.strip():
                    full_text_parts.append(text)
                blocks = page.get_text("dict").get("blocks", [])
                for block in blocks:
                    if block.get("type") == 0:
                        for line in block.get("lines", []):
                            line_text = "".join(span["text"] for span in line.get("spans", []))
                            line_text = line_text.strip()
                            if not line_text:
                                continue
                            font_size = max((span.get("size", 0) for span in line.get("spans", [])), default=0)
                            if font_size > 14:
                                result.headings.append({"level": 1, "text": line_text, "page": page_num + 1})
                            else:
                                result.paragraphs.append(line_text)
                    elif block.get("type") == 1:
                        try:
                            result.attachments.append({
                                "type": "image",
                                "filename": f"page{page_num + 1}_image.png",
                                "content_type": "image/png",
                                "size": len(block.get("image", b"")),
                            })
                        except Exception:
                            pass

                tabs = page.find_tables()
                for tab in tabs:
                    try:
                        rows = tab.extract()
                        if rows:
                            result.tables.append([[str(c) if c else "" for c in row] for row in rows])
                    except Exception:
                        pass

            doc.close()

            full_text = "\n".join(full_text_parts)
            if result.paragraphs and not result.title:
                result.title = result.paragraphs[0][:100]

            result.key_facts = self._extract_key_facts(full_text)
            result.detected_issues = self._detect_issues(full_text)

            logger.info(
                "PDF 解析完成: %d 页, %d 段落, %d 表格, %d 图片, %d 关键事实, %d 潜在问题",
                result.metadata.get("pages", 0), len(result.paragraphs), len(result.tables),
                len(result.attachments), len(result.key_facts), len(result.detected_issues),
            )

        except ImportError:
            logger.warning("PyMuPDF 未安装，无法解析 PDF")
        except Exception as e:
            logger.error("PDF 解析失败: %s", e, exc_info=True)

        return result

    def parse_excel(self, file_path: str | Path) -> DocumentStructure:
        """结构化解析 Excel 文档。"""
        result = DocumentStructure()
        path = Path(file_path)
        if not path.exists():
            return result

        try:
            import pandas as pd

            xls = pd.ExcelFile(str(path))
            result.metadata = {
                "sheets": xls.sheet_names,
                "sheet_count": len(xls.sheet_names),
            }
            result.title = path.stem

            full_text_parts: list[str] = []
            for sheet_name in xls.sheet_names:
                df = pd.read_excel(xls, sheet_name=sheet_name, dtype=str)
                result.headings.append({"level": 1, "text": f"工作表: {sheet_name}"})
                tbl: list[list[str]] = [list(df.columns.astype(str))]
                for _, row in df.iterrows():
                    tbl.append([str(v) if pd.notna(v) else "" for v in row])
                result.tables.append(tbl)
                full_text_parts.append(df.to_string(index=False))

            full_text = "\n".join(full_text_parts)
            result.key_facts = self._extract_key_facts(full_text)
            result.detected_issues = self._detect_issues(full_text)

            logger.info(
                "Excel 解析完成: %d 工作表, %d 表格, %d 关键事实, %d 潜在问题",
                len(xls.sheet_names), len(result.tables),
                len(result.key_facts), len(result.detected_issues),
            )

        except ImportError:
            logger.warning("pandas/openpyxl 未安装，无法解析 Excel")
        except Exception as e:
            logger.error("Excel 解析失败: %s", e, exc_info=True)

        return result

    def _add_fact(
        self,
        facts: list[KeyFact],
        seen: set[tuple],
        text: str,
        pos: int,
        fact_type: str,
        key_value: str,
        fact_value: str,
        confidence: float,
        window: int,
    ) -> None:
        key = (fact_type, key_value)
        if key not in seen:
            seen.add(key)
            ctx = self._get_context(text, pos, window)
            facts.append(KeyFact(
                fact_type=fact_type,
                value=fact_value,
                context=ctx,
                confidence=confidence,
            ))

    def _extract_amount_facts(self, text: str, facts: list[KeyFact], seen: set[tuple]) -> None:
        for pat in _AMOUNT_PATTERNS:
            for m in pat.finditer(text):
                val = m.group(0)[:100]
                self._add_fact(facts, seen, text, m.start(), "amount", val, val, 0.8, 50)

    def _extract_date_facts(self, text: str, facts: list[KeyFact], seen: set[tuple]) -> None:
        for pat in _DATE_PATTERNS:
            for m in pat.finditer(text):
                val = m.group(0)
                self._add_fact(facts, seen, text, m.start(), "date", val, val, 0.9, 40)

    def _extract_regulation_facts(self, text: str, facts: list[KeyFact], seen: set[tuple]) -> None:
        for pat in _REGULATION_REF_PATTERNS:
            for m in pat.finditer(text):
                name = m.group(1).strip()
                if len(name) < 3 or len(name) > 50:
                    continue
                article = m.group(2) if m.lastindex and m.lastindex >= 2 else ""
                val = f"《{name}》" + (f"第{article}条" if article else "")
                self._add_fact(facts, seen, text, m.start(), "regulation", name, val, 0.85, 60)

    def _extract_entity_facts(self, text: str, facts: list[KeyFact], seen: set[tuple]) -> None:
        for pat in _COMPANY_PATTERNS:
            for m in pat.finditer(text):
                name = m.group(1).strip() if m.lastindex else m.group(0).strip()
                if len(name) < 4 or len(name) > 50:
                    continue
                self._add_fact(facts, seen, text, m.start(), "entity", name, name, 0.7, 40)

    def _extract_contract_facts(self, text: str, facts: list[KeyFact], seen: set[tuple]) -> None:
        for pat in _CONTRACT_PATTERNS:
            for m in pat.finditer(text):
                val = m.group(0)[:80]
                self._add_fact(facts, seen, text, m.start(), "contract", val, val, 0.75, 40)

    def _extract_project_facts(self, text: str, facts: list[KeyFact], seen: set[tuple]) -> None:
        for pat in _PROJECT_PATTERNS:
            for m in pat.finditer(text):
                name = m.group(1).strip()
                if len(name) < 4 or len(name) > 60:
                    continue
                self._add_fact(facts, seen, text, m.start(), "project", name, name, 0.75, 40)

    def _extract_bank_facts(self, text: str, facts: list[KeyFact], seen: set[tuple]) -> None:
        for pat in _BANK_ACCOUNT_PATTERNS:
            for m in pat.finditer(text):
                val = m.group(1).strip()
                if len(val) < 4:
                    continue
                match_text = m.group(0)[:10]
                ftype = "bank_name" if "银行" in match_text or "开户行" in match_text else "bank_account"
                self._add_fact(facts, seen, text, m.start(), ftype, val, val, 0.80, 40)

    def _extract_project_code_facts(self, text: str, facts: list[KeyFact], seen: set[tuple]) -> None:
        for pat in _PROJECT_CODE_PATTERNS:
            for m in pat.finditer(text):
                val = m.group(1).strip()
                if len(val) < 3:
                    continue
                self._add_fact(facts, seen, text, m.start(), "project_code", val, val, 0.80, 40)

    def _extract_voucher_facts(self, text: str, facts: list[KeyFact], seen: set[tuple]) -> None:
        for pat in _VOUCHER_PATTERNS:
            for m in pat.finditer(text):
                val = m.group(1).strip()
                ftype = "invoice_no" if "发票" in m.group(0) else "voucher_no"
                if len(val) < 3:
                    continue
                self._add_fact(facts, seen, text, m.start(), ftype, val, val, 0.75, 40)

    def _extract_phone_facts(self, text: str, facts: list[KeyFact], seen: set[tuple]) -> None:
        for pat in _PHONE_PATTERNS:
            for m in pat.finditer(text):
                val = m.group(1).strip() if m.lastindex else m.group(0).strip()
                val = re.sub(r"\s+", "", val)
                if len(re.sub(r"\D", "", val)) < 7:
                    continue
                self._add_fact(facts, seen, text, m.start(), "phone", val, val, 0.70, 30)

    def _extract_key_facts(self, text: str) -> list[KeyFact]:
        """提取关键事实：金额、日期、单位、法规引用、合同编号。"""
        facts: list[KeyFact] = []
        seen: set[tuple] = set()

        self._extract_amount_facts(text, facts, seen)
        self._extract_date_facts(text, facts, seen)
        self._extract_regulation_facts(text, facts, seen)
        self._extract_entity_facts(text, facts, seen)
        self._extract_contract_facts(text, facts, seen)
        self._extract_project_facts(text, facts, seen)
        self._extract_bank_facts(text, facts, seen)
        self._extract_project_code_facts(text, facts, seen)
        self._extract_voucher_facts(text, facts, seen)
        self._extract_phone_facts(text, facts, seen)

        return facts

    def _detect_issues(self, text: str) -> list[DetectedIssue]:
        """基于规则检测潜在审计问题。"""
        issues: list[DetectedIssue] = []
        seen: set[str] = set()

        for rule in self.issue_rules:
            for pat in rule["patterns"]:
                for m in pat.finditer(text):
                    issue_key = rule["id"]
                    if issue_key in seen:
                        break
                    seen.add(issue_key)
                    ctx = self._get_context(text, m.start(), 100)
                    amount = self._extract_amount_from_context(ctx)
                    issues.append(DetectedIssue(
                        issue_type=rule["id"],
                        description=rule["name"],
                        severity=rule["severity"],
                        evidence_text=ctx,
                        related_regulation=rule.get("regulation", ""),
                        amount=amount,
                        confidence=0.6 + min(0.3, 0.1 * sum(1 for kw in rule.get("keywords", []) if kw in ctx)),
                    ))
                    break

        return issues

    def _extract_amount_from_context(self, ctx: str) -> float | None:
        """从上下文中提取金额数值（万元）。"""
        for pat in _AMOUNT_PATTERNS:
            m = pat.search(ctx)
            if m:
                try:
                    if m.lastindex and m.lastindex >= 2:
                        num_str = m.group(1) if m.group(1) not in ("￥", "¥") else m.group(2)
                        unit = m.group(m.lastindex)
                    else:
                        num_str = m.group(1)
                        unit = ""
                    num = float(num_str.replace(",", "").replace("￥", "").replace("¥", ""))
                    if unit in ("万元", "万"):
                        return num
                    elif unit == "亿元":
                        return num * 10000
                    elif unit == "元" or not unit:
                        return num / 10000
                except Exception:
                    pass
        return None

    @staticmethod
    def _get_context(text: str, pos: int, window: int = 50) -> str:
        start = max(0, pos - window)
        end = min(len(text), pos + window)
        return text[start:end].replace("\n", " ").strip()

    def _extract_metadata(self, text: str) -> dict:
        return {
            "char_count": len(text),
            "paragraph_count": text.count("\n") + 1,
            "has_tables": "|" in text or "\t" in text,
            "analyzed_at": datetime.now().isoformat(),
        }

    def to_dict(self, result: DocumentStructure) -> dict:
        return {
            "title": result.title,
            "metadata": result.metadata,
            "headings": result.headings,
            "paragraphs_count": len(result.paragraphs),
            "tables_count": len(result.tables),
            "tables": result.tables[:20],
            "attachments": result.attachments,
            "key_facts": [
                {
                    "type": f.fact_type,
                    "value": f.value,
                    "context": f.context,
                    "confidence": round(f.confidence, 2),
                }
                for f in result.key_facts
            ],
            "detected_issues": [
                {
                    "type": i.issue_type,
                    "name": i.description,
                    "severity": i.severity,
                    "evidence": i.evidence_text,
                    "regulation": i.related_regulation,
                    "amount_wan": i.amount,
                    "confidence": round(i.confidence, 2),
                }
                for i in result.detected_issues
            ],
        }


_analyzer: DocumentAnalyzer | None = None


def get_analyzer() -> DocumentAnalyzer:
    global _analyzer
    if _analyzer is None:
        _analyzer = DocumentAnalyzer()
    return _analyzer
