"""投标文档批量解析服务。

支持的格式:
  - PDF (.pdf): 提取文本、元数据、内嵌图片、每页渲染图
  - Word (.docx/.doc): 提取文本、属性、内嵌图片
  - 图片 (.png/.jpg/.jpeg/.bmp/.tiff): OCR识别 + 图片指纹
  - Excel (.xlsx/.xls): 提取投标报价数据
  - 文本 (.txt/.csv): 直接提取文本

核心功能:
  1. 批量上传多家投标单位文档
  2. 自动关联文档→投标人
  3. 提取文档元数据（创建者/创建时间/修改时间/软件版本）
  4. 提取所有内嵌图片并计算指纹
  5. OCR扫描件识别
  6. 文本相似度检测（雷同段落/格式）
"""
from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import BinaryIO

from app.core.config import get_settings
from app.core.logging import get_logger
from app.services.image_similarity import ImageFingerprint, get_image_similarity_detector

logger = get_logger("audit.bid_doc_parser")

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".doc", ".xlsx", ".xls", ".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".txt", ".csv"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif"}


@dataclass
class ExtractedImage:
    """从文档中提取的图片。"""
    image_id: str
    source_filename: str
    page_num: int = 0
    data: bytes = b""
    width: int = 0
    height: int = 0
    format: str = ""
    fingerprint: ImageFingerprint | None = None


@dataclass
class ParsedBidDocument:
    """解析后的投标文档。"""
    doc_id: str
    filename: str
    file_path: str
    bidder_name: str = ""
    file_type: str = ""
    file_size: int = 0
    md5: str = ""
    text_content: str = ""
    metadata: dict = field(default_factory=dict)
    extracted_images: list[ExtractedImage] = field(default_factory=list)
    ocr_used: bool = False
    parse_success: bool = True
    error: str = ""
    price_data: dict = field(default_factory=dict)


class BidDocumentParser:
    """投标文档解析器。"""

    def __init__(self, work_dir: str | None = None):
        settings = get_settings()
        self.work_dir = Path(work_dir or settings.upload_dir) / "bid_review"
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self.img_dir = self.work_dir / "images"
        self.img_dir.mkdir(parents=True, exist_ok=True)
        self._img_detector = get_image_similarity_detector()

    async def save_upload(self, file: BinaryIO, filename: str, bidder_name: str = "") -> ParsedBidDocument:
        """保存上传文件并解析。"""
        doc_id = str(uuid.uuid4())
        safe_suffix = Path(filename).suffix.lower()
        save_path = self.work_dir / f"{doc_id}_{filename}"

        chunks = []
        total = 0
        max_bytes = 100 * 1024 * 1024
        while True:
            chunk = file.read(64 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise ValueError(f"文件超过100MB限制: {filename}")
            chunks.append(chunk)
        content = b"".join(chunks)
        save_path.write_bytes(content)

        doc = ParsedBidDocument(
            doc_id=doc_id,
            filename=filename,
            file_path=str(save_path),
            bidder_name=bidder_name,
            file_type=safe_suffix.lstrip("."),
            file_size=total,
            md5=hashlib.md5(content, usedforsecurity=False).hexdigest(),
        )

        try:
            if safe_suffix == ".pdf":
                await self._parse_pdf(doc, content)
            elif safe_suffix in (".docx", ".doc"):
                await self._parse_docx(doc, content)
            elif safe_suffix in IMAGE_EXTENSIONS:
                await self._parse_image(doc, content)
            elif safe_suffix in (".xlsx", ".xls"):
                await self._parse_excel(doc, content)
            elif safe_suffix in (".txt", ".csv"):
                self._parse_text(doc, content)
            else:
                doc.parse_success = False
                doc.error = f"不支持的文件格式: {safe_suffix}"
        except Exception as e:
            logger.error("文档解析失败 %s: %s", filename, e, exc_info=True)
            doc.parse_success = False
            doc.error = str(e)

        self._extract_bidder_name(doc)

        for ei in doc.extracted_images:
            if ei.fingerprint:
                ei.fingerprint.bidder_name = doc.bidder_name

        return doc

    _BIDDER_PATTERNS = [
        re.compile(r"(?:投标人|投标单位|供应商|申请人|报价人|单位名称|公司名称)[：:\s]*([^\n\r,，;；|]{2,40}?(?:公司|集团|有限|厂|中心|事务所|研究院|设计院|工程局|建设局))"),
        re.compile(r"([\u4e00-\u9fa5]{2,30}(?:有限公司|有限责任公司|股份有限公司|集团有限公司|建设集团|建筑工程公司|市政工程公司|工程有限公司))"),
    ]

    def _extract_bidder_name(self, doc: ParsedBidDocument):
        """从文件名或文本内容提取投标人名称。"""
        stem = Path(doc.filename).stem
        name_from_file = ""
        if "_" in stem:
            part = stem.split("_", 1)[0].strip()
            if len(part) >= 2 and not part.lower().startswith(("bidder", "test", "doc", "file", "投标")):
                name_from_file = part
        elif "-" in stem and len(stem.split("-")[0]) >= 2:
            part = stem.split("-", 1)[0].strip()
            if len(part) >= 2 and not part.lower().startswith(("bidder", "test", "doc", "file")):
                name_from_file = part

        if name_from_file:
            doc.bidder_name = name_from_file
            return

        text = doc.text_content or ""
        if not text:
            if not doc.bidder_name:
                doc.bidder_name = stem
            return

        for pat in self._BIDDER_PATTERNS:
            m = pat.search(text)
            if m:
                doc.bidder_name = m.group(1).strip()
                return

        if not doc.bidder_name:
            doc.bidder_name = stem

    async def _parse_pdf(self, doc: ParsedBidDocument, content: bytes):
        """解析PDF文档。"""
        import fitz

        pdf_doc = None
        try:
            pdf_doc = fitz.open(stream=content, filetype="pdf")
            metadata = pdf_doc.metadata or {}
            doc.metadata = {
                "title": metadata.get("title", ""),
                "author": metadata.get("author", ""),
                "creator": metadata.get("creator", ""),
                "producer": metadata.get("producer", ""),
                "creation_date": self._normalize_pdf_date(metadata.get("creationDate", "")),
                "mod_date": self._normalize_pdf_date(metadata.get("modDate", "")),
                "pages": len(pdf_doc),
            }

            text_parts = []
            img_index = 0
            for page_num in range(len(pdf_doc)):
                page = pdf_doc[page_num]
                text_parts.append(page.get_text())

                for img_info in page.get_images(full=True):
                    try:
                        xref = img_info[0]
                        base_image = pdf_doc.extract_image(xref)
                        if not base_image:
                            continue
                        img_bytes = base_image["image"]
                        ext = base_image.get("ext", "png")
                        img_id = f"{doc.doc_id}_p{page_num+1}_img{img_index+1}"
                        img_save = self.img_dir / f"{img_id}.{ext}"
                        img_save.write_bytes(img_bytes)

                        fp = self._img_detector.fingerprint_bytes(
                            img_bytes,
                            filename=f"p{page_num+1}_img{img_index+1}.{ext}",
                            file_id=img_id,
                            bidder_name=doc.bidder_name,
                            file_path=str(img_save),
                        )
                        ei = ExtractedImage(
                            image_id=img_id,
                            source_filename=doc.filename,
                            page_num=page_num + 1,
                            data=img_bytes,
                            width=fp.width,
                            height=fp.height,
                            format=fp.format or ext.upper(),
                            fingerprint=fp,
                        )
                        doc.extracted_images.append(ei)
                        img_index += 1
                    except Exception as e:
                        logger.debug("PDF图片提取失败 page=%d: %s", page_num + 1, e)

            doc.text_content = "\n".join(text_parts)

            if not doc.text_content.strip() and len(pdf_doc) > 0:
                await self._ocr_pdf_pages(doc, pdf_doc)
                doc.ocr_used = True
        finally:
            if pdf_doc is not None:
                pdf_doc.close()

    async def _ocr_pdf_pages(self, doc: ParsedBidDocument, pdf_doc):
        """对扫描版PDF进行OCR。"""
        try:
            from app.services.ocr import get_ocr_registry
            registry = await get_ocr_registry()
            page_texts = []
            for page_num in range(min(len(pdf_doc), 20)):
                try:
                    page = pdf_doc[page_num]
                    pix = page.get_pixmap(dpi=200)
                    img_bytes = pix.tobytes("png")
                    result = await registry.recognize(img_bytes)
                    if result.is_success:
                        page_texts.append(result.text)
                except Exception:
                    continue
            if page_texts:
                doc.text_content = "\n--- Page Break ---\n".join(page_texts)
        except Exception as e:
            logger.warning("PDF OCR失败: %s", e)

    async def _parse_docx(self, doc: ParsedBidDocument, content: bytes):
        """解析Word文档。"""
        import io as _io
        import zipfile

        from defusedxml import ElementTree as ET

        try:
            from docx import Document as DocxDocument
            docx_file = DocxDocument(_io.BytesIO(content))
            core_props = docx_file.core_properties
            doc.metadata = {
                "author": core_props.author or "",
                "last_modified_by": core_props.last_modified_by or "",
                "created": str(core_props.created) if core_props.created else "",
                "modified": str(core_props.modified) if core_props.modified else "",
                "title": core_props.title or "",
                "revision": core_props.revision or 0,
            }
            text_parts = []
            for para in docx_file.paragraphs:
                if para.text.strip():
                    text_parts.append(para.text)
            for table in docx_file.tables:
                for row in table.rows:
                    cells = [cell.text.strip() for cell in row.cells]
                    text_parts.append(" | ".join(cells))
            doc.text_content = "\n".join(text_parts)
        except Exception as e:
            logger.warning("python-docx解析失败，尝试直接解压: %s", e)
            try:
                zf = zipfile.ZipFile(_io.BytesIO(content))
                xml_files = [n for n in zf.namelist() if n.endswith(".xml") and "document" in n]
                texts = []
                for name in xml_files:
                    try:
                        tree = ET.fromstring(zf.read(name))
                        for t in tree.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"):
                            if t.text:
                                texts.append(t.text)
                    except Exception:
                        pass
                doc.text_content = "\n".join(texts)
                doc.metadata["author"] = ""
            except Exception:
                doc.text_content = ""

        try:
            zf = zipfile.ZipFile(_io.BytesIO(content))
            img_names = [n for n in zf.namelist() if n.startswith("word/media/")]
            img_index = 0
            for name in img_names:
                try:
                    img_bytes = zf.read(name)
                    ext = name.rsplit(".", 1)[-1].lower() if "." in name else "png"
                    img_id = f"{doc.doc_id}_img{img_index+1}"
                    img_save = self.img_dir / f"{img_id}.{ext}"
                    img_save.write_bytes(img_bytes)
                    fp = self._img_detector.fingerprint_bytes(
                        img_bytes,
                        filename=name.rsplit("/", 1)[-1],
                        file_id=img_id,
                        bidder_name=doc.bidder_name,
                        file_path=str(img_save),
                    )
                    doc.extracted_images.append(ExtractedImage(
                        image_id=img_id,
                        source_filename=doc.filename,
                        data=img_bytes,
                        width=fp.width,
                        height=fp.height,
                        format=fp.format or ext.upper(),
                        fingerprint=fp,
                    ))
                    img_index += 1
                except Exception as e:
                    logger.debug("Word图片提取失败 %s: %s", name, e)
        except Exception as e:
            logger.debug("Word文件非zip格式: %s", e)

    async def _parse_image(self, doc: ParsedBidDocument, content: bytes):
        """解析图片文件（直接OCR+指纹）。"""
        import io as _io

        from PIL import Image

        try:
            img = Image.open(_io.BytesIO(content))
            doc.metadata = {
                "width": img.width,
                "height": img.height,
                "format": img.format,
                "mode": img.mode,
            }
        except Exception:
            pass

        fp = self._img_detector.fingerprint_bytes(
            content,
            filename=doc.filename,
            file_id=doc.doc_id,
            bidder_name=doc.bidder_name,
        )
        doc.extracted_images.append(ExtractedImage(
            image_id=doc.doc_id,
            source_filename=doc.filename,
            data=content,
            width=fp.width,
            height=fp.height,
            format=fp.format,
            fingerprint=fp,
        ))

        try:
            from app.services.ocr import get_ocr_registry
            registry = await get_ocr_registry()
            result = await registry.recognize(content)
            if result.is_success:
                doc.text_content = result.text
                doc.ocr_used = True
        except Exception as e:
            logger.warning("图片OCR失败: %s", e)

    @staticmethod
    def _excel_find_bidder(cell_values) -> str:
        name = ""
        for cv in cell_values:
            if cv and isinstance(cv, str):
                if any(kw in cv for kw in ("投标人", "报价单位", "投标单位", "投标供应商")):
                    for other in cell_values:
                        if isinstance(other, str) and len(other) > 2 and ("公司" in other or "集团" in other or "工程局" in other):
                            name = other.strip()
                            break
        return name

    @staticmethod
    def _excel_scan_for_total(cell_values) -> float:
        max_found = 0.0
        for idx, cv in enumerate(cell_values):
            if cv and isinstance(cv, str):
                if any(kw in cv for kw in ("投标总价", "报价合计", "总报价", "投标总报价", "合计金额", "总价")):
                    for v2 in cell_values[idx+1:]:
                        try:
                            n = float(str(v2).replace(",", "").replace("元", "").strip())
                            if n > 1000:
                                max_found = max(max_found, n)
                        except (ValueError, TypeError):
                            pass
        return max_found

    @staticmethod
    def _excel_extract_numbers(row) -> list[float]:
        nums = []
        for c in row:
            if isinstance(c, (int, float)) and c > 0:
                nums.append(float(c))
            elif isinstance(c, str):
                try:
                    n = float(c.replace(",", "").replace("元", "").strip())
                    if n > 0:
                        nums.append(n)
                except (ValueError, TypeError):
                    pass
        return nums

    def _parse_excel_openpyxl(self, content: bytes, text_parts: list, price_items: list,
                               total_amount_ref: list, bidder_name_ref: list,
                               all_prices: list, sheet_names: list):
        import io as _io

        from openpyxl import load_workbook
        wb = load_workbook(_io.BytesIO(content), data_only=True, read_only=True)
        sheet_names[:] = wb.sheetnames[:5]
        for sheet_name in sheet_names:
            ws = wb[sheet_name]
            text_parts.append(f"=== {sheet_name} ===")
            row_count = 0
            for row in ws.iter_rows(values_only=True):
                row_count += 1
                if row_count > 300:
                    break
                cell_values = [str(c).strip() if c is not None else "" for c in row]
                row_text = " | ".join(v for v in cell_values if v)
                if row_text:
                    text_parts.append(row_text)

                found_name = self._excel_find_bidder(cell_values)
                if found_name:
                    bidder_name_ref[0] = found_name

                row_total = self._excel_scan_for_total(cell_values)
                if row_total > total_amount_ref[0]:
                    total_amount_ref[0] = row_total

                nums = self._excel_extract_numbers(row)
                if nums:
                    max_num = max(nums)
                    all_prices.extend(nums)
                    if max_num > total_amount_ref[0] and max_num > 1000:
                        total_amount_ref[0] = max_num
                    if 1000 < max_num < 100_000_000:
                        price_items.append({"row": row_count, "amount": max_num, "desc": row_text[:100]})
        wb.close()

    def _parse_excel_pandas(self, content: bytes, text_parts: list, total_amount_ref: list,
                             all_prices: list, sheet_names: list):
        import io as _io

        import pandas as pd
        dfs = pd.read_excel(_io.BytesIO(content), sheet_name=None, header=None)
        for sheet_name, df in dfs.items():
            sheet_names.append(str(sheet_name))
            text_parts.append(f"=== {sheet_name} ===")
            for _, row in df.iterrows():
                cells = [str(v).strip() for v in row if pd.notna(v) and str(v).strip()]
                if cells:
                    text_parts.append(" | ".join(cells))
                for v in row:
                    if pd.notna(v):
                        try:
                            num = float(v)
                            if 1000 <= num <= 10_000_000_000:
                                all_prices.append(num)
                                if num > total_amount_ref[0]:
                                    total_amount_ref[0] = num
                        except (ValueError, TypeError):
                            pass

    async def _parse_excel(self, doc: ParsedBidDocument, content: bytes):
        """解析Excel文件提取报价数据。"""
        text_parts: list[str] = []
        price_items: list[dict] = []
        total_amount = [0.0]
        bidder_name_from_excel = [""]
        all_prices: list[float] = []
        sheet_names: list[str] = []

        try:
            self._parse_excel_openpyxl(content, text_parts, price_items, total_amount,
                                        bidder_name_from_excel, all_prices, sheet_names)
        except Exception as e:
            logger.debug("openpyxl解析失败，尝试pandas: %s", e)
            try:
                self._parse_excel_pandas(content, text_parts, total_amount, all_prices, sheet_names)
            except Exception as e2:
                logger.warning("Excel解析完全失败: %s", e2)

        doc.text_content = "\n".join(text_parts)
        doc.metadata = {
            "sheets": sheet_names,
            "total_amount": total_amount[0],
            "price_items_count": len(price_items),
        }
        doc.price_data = {
            "total_amount": total_amount[0],
            "detected_prices": all_prices[:50],
            "max_price": max(all_prices) if all_prices else 0,
            "min_price": min(all_prices) if all_prices else 0,
            "items": price_items[:50],
            "bidder_name_hint": bidder_name_from_excel[0],
        }
        if bidder_name_from_excel[0] and not doc.bidder_name:
            doc.bidder_name = bidder_name_from_excel[0]

    def _parse_text(self, doc: ParsedBidDocument, content: bytes):
        """解析文本文件。"""
        used_enc = "utf-8"
        for enc in ("utf-8", "gbk", "gb2312", "latin-1"):
            try:
                doc.text_content = content.decode(enc)
                used_enc = enc
                break
            except UnicodeDecodeError:
                continue
        doc.metadata = {"encoding": used_enc}

    @staticmethod
    def _normalize_pdf_date(date_str: str) -> str:
        if not date_str:
            return ""
        m = re.match(r"D:(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})", date_str)
        if m:
            y, mo, d, h, mi, s = m.groups()
            return f"{y}-{mo}-{d} {h}:{mi}:{s}"
        return date_str


@dataclass
class BidBatchAnalysis:
    """批量投标文档分析结果。"""
    batch_id: str
    project_name: str
    documents: list[ParsedBidDocument] = field(default_factory=list)
    image_matches: list[dict] = field(default_factory=list)
    metadata_matches: list[dict] = field(default_factory=list)
    text_similarity_groups: list[dict] = field(default_factory=list)
    price_findings: list[dict] = field(default_factory=list)
    risk_summary: dict = field(default_factory=dict)
    analyzed_at: str = ""


class BidBatchAnalyzer:
    """批量投标文档分析器。"""

    def __init__(self):
        self.parser = BidDocumentParser()
        self.img_detector = get_image_similarity_detector()

    async def analyze_batch(self, project_name: str, documents: list[ParsedBidDocument]) -> BidBatchAnalysis:
        """对一批投标文档执行完整分析。"""
        batch = BidBatchAnalysis(
            batch_id=str(uuid.uuid4()),
            project_name=project_name,
            documents=documents,
            analyzed_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )

        all_fingerprints: list[ImageFingerprint] = []
        for doc in documents:
            for ei in doc.extracted_images:
                if ei.fingerprint:
                    ei.fingerprint.bidder_name = doc.bidder_name
                    all_fingerprints.append(ei.fingerprint)

        if all_fingerprints:
            batch.image_matches = self.img_detector.find_cross_bidder_matches(all_fingerprints)

        batch.metadata_matches = self._check_metadata_leakage(documents)
        batch.text_similarity_groups = self._check_text_similarity(documents)
        batch.price_findings = self._check_price_anomalies(documents)

        total_risk = 0
        for m in batch.image_matches:
            total_risk += {"重大": 20, "重要": 12, "一般": 5}.get(m["severity"], 0) * m["bidder_count"]
        for m in batch.metadata_matches:
            total_risk += {"重大": 20, "重要": 12, "一般": 5}.get(m["severity"], 0)
        for g in batch.text_similarity_groups:
            total_risk += {"重大": 20, "重要": 12, "一般": 5}.get(g["severity"], 0) * len(g["bidders"])
        for p in batch.price_findings:
            total_risk += {"重大": 20, "重要": 12, "一般": 5}.get(p["severity"], 0)

        batch.risk_summary = {
            "total_documents": len(documents),
            "total_images": len(all_fingerprints),
            "image_match_groups": len(batch.image_matches),
            "metadata_issues": len(batch.metadata_matches),
            "text_similarity_groups": len(batch.text_similarity_groups),
            "price_findings": len(batch.price_findings),
            "total_risk_score": total_risk,
            "risk_level": "高风险" if total_risk >= 40 else "中风险" if total_risk >= 20 else "低风险" if total_risk >= 5 else "正常",
        }
        return batch

    @staticmethod
    def _check_price_anomalies(documents: list[ParsedBidDocument]) -> list[dict]:
        """检测报价异常：报价完全一致、差异极小、规律性报价。"""
        findings = []
        price_docs = []
        for d in documents:
            if d.price_data and d.price_data.get("total_amount", 0) > 0:
                price_docs.append((d, d.price_data["total_amount"]))

        if len(price_docs) < 2:
            return findings

        amounts = [(d.bidder_name or d.filename, amt) for d, amt in price_docs]
        avg = sum(a for _, a in amounts) / len(amounts)

        rounded_amounts = {}
        for bidder, amt in amounts:
            key = round(amt, -2)
            rounded_amounts.setdefault(key, []).append(bidder)
        for rounded, bidders in rounded_amounts.items():
            if len(bidders) >= 2:
                findings.append({
                    "type": "price_rounded_identical",
                    "severity": "重大",
                    "bidders": bidders,
                    "amount": rounded,
                    "description": f"{'、'.join(bidders)}报价均约{rounded:.2f}元，报价凑整完全一致，涉嫌围标",
                })

        for bidder, amt in amounts:
            if avg > 0:
                deviation = abs(amt - avg) / avg
                if deviation < 0.005:
                    findings.append({
                        "type": "price_identical",
                        "severity": "重大",
                        "bidder": bidder,
                        "amount": amt,
                        "deviation": round(deviation, 4),
                        "description": f"{bidder}报价{amt:.2f}元，与平均价偏差仅{deviation:.2%}，报价高度一致",
                    })
                elif deviation < 0.02:
                    findings.append({
                        "type": "price_similar",
                        "severity": "重要",
                        "bidder": bidder,
                        "amount": amt,
                        "deviation": round(deviation, 4),
                        "description": f"{bidder}报价{amt:.2f}元，与平均价偏差{deviation:.2%}，报价异常接近",
                    })

        return findings

    def _check_metadata_leakage(self, documents: list[ParsedBidDocument]) -> list[dict]:
        """检查文档元数据泄露（相同作者/创建者/创建工具）。"""
        findings = []

        author_groups: dict[str, list[str]] = {}
        creator_groups: dict[str, list[str]] = {}
        producer_groups: dict[str, list[str]] = {}
        mod_groups: dict[str, list[str]] = {}

        for doc in documents:
            bname = doc.bidder_name or doc.filename
            meta = doc.metadata
            for key, groups in [("author", author_groups), ("creator", creator_groups),
                                ("producer", producer_groups), ("last_modified_by", creator_groups)]:
                val = str(meta.get(key, "")).strip()
                if val and val.lower() not in ("admin", "user", "administrator", "", "none"):
                    groups.setdefault(val, []).append(bname)
            for key in ("mod_date", "modified"):
                val = str(meta.get(key, "")).strip()
                if val and len(val) >= 10:
                    mod_groups.setdefault(val[:10], []).append(bname)

        def _add(groups: dict[str, list[str]], field_label: str, severity: str):
            for val, bidders in groups.items():
                filtered = list(dict.fromkeys(bidders))
                if len(filtered) >= 2:
                    findings.append({
                        "type": f"metadata_{field_label}",
                        "severity": severity,
                        "field": field_label,
                        "value": val,
                        "bidders": filtered,
                        "description": f"{len(filtered)}家投标人的文档{field_label}均为「{val}」，疑似同一人/同一设备制作",
                    })

        _add(author_groups, "作者", "重大")
        _add(creator_groups, "创建者/最后修改者", "重要")
        _add(producer_groups, "制作软件", "一般")
        _add(mod_groups, "最后修改日期", "一般")

        return findings

    def _check_text_similarity(self, documents: list[ParsedBidDocument]) -> list[dict]:
        """检查投标文档文本内容雷同 - 综合n-gram和最长公共子串。"""
        findings = []
        docs_with_text = [(d, d.text_content) for d in documents if len(d.text_content.strip()) > 50]
        for i in range(len(docs_with_text)):
            for j in range(i + 1, len(docs_with_text)):
                d1, t1 = docs_with_text[i]
                d2, t2 = docs_with_text[j]
                b1 = d1.bidder_name or d1.filename
                b2 = d2.bidder_name or d2.filename
                if b1 == b2:
                    continue

                ngram_sim = self._text_similarity(t1, t2)
                common_substrings = self._find_longest_common_substrings(t1, t2)
                max_common_len = max((s["length"] for s in common_substrings), default=0)

                has_long_match = max_common_len >= 100
                text_sim_score = ngram_sim
                if has_long_match:
                    text_sim_score = max(text_sim_score, 0.6 + min(max_common_len / 1000, 0.3))

                if text_sim_score >= 0.4 or max_common_len >= 100:
                    if text_sim_score >= 0.8 or max_common_len >= 200:
                        severity = "重大"
                    elif text_sim_score >= 0.6 or max_common_len >= 100:
                        severity = "重要"
                    else:
                        severity = "一般"

                    findings.append({
                        "type": "text_similarity",
                        "severity": severity,
                        "bidders": [b1, b2],
                        "similarity": round(text_sim_score, 4),
                        "ngram_similarity": round(ngram_sim, 4),
                        "longest_common_length": max_common_len,
                        "common_snippets": common_substrings[:3],
                        "description": f"{b1}与{b2}的投标文件文本相似度达{text_sim_score:.1%}，最长雷同段落{max_common_len}字",
                        "doc_ids": [d1.doc_id, d2.doc_id],
                    })
        return findings

    @staticmethod
    def _text_similarity(t1: str, t2: str) -> float:
        """基于n-gram的文本相似度计算。"""
        import re as _re
        def _clean(s: str) -> str:
            return _re.sub(r"\s+", "", s)[:5000]
        s1, s2 = _clean(t1), _clean(t2)
        if not s1 or not s2:
            return 0.0
        n = 5
        if len(s1) < n or len(s2) < n:
            n = min(3, len(s1), len(s2))
        g1 = {s1[k:k+n] for k in range(len(s1) - n + 1)}
        g2 = {s2[k:k+n] for k in range(len(s2) - n + 1)}
        if not g1 or not g2:
            return 0.0
        return len(g1 & g2) / len(g1 | g2)

    @staticmethod
    def _find_longest_common_substrings(t1: str, t2: str, min_len: int = 50) -> list[dict]:
        """查找两个文本中的长公共子串（段落级雷同），返回雷同片段列表。"""
        import re as _re
        def _clean(s: str) -> str:
            return _re.sub(r"\s+", "", s)

        s1, s2 = _clean(t1), _clean(t2)
        if not s1 or not s2:
            return []

        findings = []
        if len(s1) > len(s2):
            s1, s2 = s2, s1

        max_check_len = min(len(s1), 3000)
        s1_check = s1[:max_check_len]
        s2_check = s2[:5000]

        found_spans: set[str] = set()
        for length in [200, 100, 50]:
            for i in range(0, len(s1_check) - length + 1, 20):
                substr = s1_check[i:i+length]
                if len(substr) < min_len:
                    continue
                if any(substr in span for span in found_spans):
                    continue
                pos = s2_check.find(substr)
                if pos >= 0:
                    findings.append({
                        "length": len(substr),
                        "snippet": substr[:80] + "..." if len(substr) > 80 else substr,
                        "position_a": i,
                        "position_b": pos,
                    })
                    found_spans.add(substr)
                    if len(findings) >= 10:
                        break
            if len(findings) >= 10:
                break
        return findings


_parser_instance: BidDocumentParser | None = None
_analyzer_instance: BidBatchAnalyzer | None = None


def get_bid_doc_parser() -> BidDocumentParser:
    global _parser_instance
    if _parser_instance is None:
        _parser_instance = BidDocumentParser()
    return _parser_instance


def get_bid_batch_analyzer() -> BidBatchAnalyzer:
    global _analyzer_instance
    if _analyzer_instance is None:
        _analyzer_instance = BidBatchAnalyzer()
    return _analyzer_instance
