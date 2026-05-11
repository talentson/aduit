import asyncio
import concurrent.futures
import functools
import hashlib
import os
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


class CacheManager:
    """缓存管理器 - 提升重复文件处理效率"""

    def __init__(self, max_size: int = 100):
        self._cache = {}
        self._max_size = max_size
        self._lock = threading.Lock()

    def _get_file_hash(self, file_path: str) -> str:
        """计算文件哈希值"""
        hasher = hashlib.md5()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                hasher.update(chunk)
        return hasher.hexdigest()

    def get(self, file_path: str) -> Optional[Dict]:
        """获取缓存"""
        with self._lock:
            file_hash = self._get_file_hash(file_path)
            return self._cache.get(file_hash)

    def set(self, file_path: str, data: Dict):
        """设置缓存"""
        with self._lock:
            if len(self._cache) >= self._max_size:
                self._cache.pop(next(iter(self._cache)))
            file_hash = self._get_file_hash(file_path)
            self._cache[file_hash] = data

    def clear(self):
        """清空缓存"""
        with self._lock:
            self._cache.clear()


class OCRProcessor:
    """OCR处理器 - 支持图片和PDF文字识别"""

    def __init__(self):
        self._tesseract_available = False
        self._pytesseract = None
        self._pdf_available = False
        self._check_ocr_availability()

    def _check_ocr_availability(self):
        """检查OCR库是否可用"""
        try:
            import pytesseract

            pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
            self._pytesseract = pytesseract
            self._tesseract_available = True
        except ImportError:
            self._tesseract_available = False
            logger.info("警告: pytesseract未安装，OCR功能不可用")

        try:
            from pdf2image import convert_from_path

            self._pdf_available = True
        except ImportError:
            self._pdf_available = False
            logger.info("警告: pdf2image未安装，PDF OCR功能不可用")

    def is_available(self) -> bool:
        """检查OCR是否可用"""
        return self._tesseract_available

    def process_image(self, image_path: str, lang: str = "chi_sim+eng") -> Dict[str, Any]:
        """处理图片，提取文字"""
        if not self._tesseract_available:
            return {
                "success": False,
                "error": "OCR功能不可用，请安装pytesseract和Tesseract-OCR",
                "text": "",
            }

        try:
            from PIL import Image

            img = Image.open(image_path)

            img = self._preprocess_image(img)

            text = self._pytesseract.image_to_string(img, lang=lang)

            return {
                "success": True,
                "text": text.strip(),
                "image_size": img.size,
                "image_path": image_path,
            }
        except Exception as e:
            return {"success": False, "error": str(e), "text": ""}

    def process_pdf(self, pdf_path: str, lang: str = "chi_sim+eng") -> Dict[str, Any]:
        """处理PDF文件，提取文字"""
        if not self._tesseract_available:
            return {
                "success": False,
                "error": "OCR功能不可用，请安装pytesseract和Tesseract-OCR",
                "text": "",
            }

        if not self._pdf_available:
            return {"success": False, "error": "PDF处理功能不可用，请安装pdf2image", "text": ""}

        try:
            import tempfile

            from pdf2image import convert_from_path

            # 将PDF转换为图片
            images = convert_from_path(pdf_path, dpi=300, fmt="png")

            text_content = []
            for i, img in enumerate(images):
                # 预处理图片
                img = self._preprocess_image(img)

                # 提取文字
                text = self._pytesseract.image_to_string(img, lang=lang)
                text_content.append(f"=== 第{i+1}页 ===\n{text}")

            return {
                "success": True,
                "text": "\n\n".join(text_content),
                "page_count": len(images),
                "pdf_path": pdf_path,
            }
        except Exception as e:
            return {"success": False, "error": str(e), "text": ""}

    def process_document(self, document_path: str, lang: str = "chi_sim+eng") -> Dict[str, Any]:
        """处理文档（自动识别图片或PDF）"""
        ext = Path(document_path).suffix.lower()

        if ext in [".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".gif", ".webp"]:
            return self.process_image(document_path, lang)
        elif ext == ".pdf":
            return self.process_pdf(document_path, lang)
        else:
            return {"success": False, "error": f"不支持的文件格式: {ext}", "text": ""}

    def _preprocess_image(self, img) -> "Image":
        """图片预处理 - 提升OCR识别率"""
        from PIL import Image, ImageEnhance, ImageFilter

        if img.mode != "L":
            img = img.convert("L")

        img = ImageEnhance.Contrast(img).enhance(2.0)
        img = ImageEnhance.Sharpness(img).enhance(1.5)

        img = img.filter(ImageFilter.MedianFilter(size=3))

        return img

    def batch_process_images(self, image_paths: List[str], max_workers: int = 4) -> List[Dict]:
        """批量处理图片"""
        results = []

        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {executor.submit(self.process_image, path): path for path in image_paths}

            for future in concurrent.futures.as_completed(futures):
                path = futures[future]
                try:
                    result = future.result()
                    result["image_path"] = path
                    results.append(result)
                except Exception as e:
                    results.append(
                        {"success": False, "error": str(e), "image_path": path, "text": ""}
                    )

        return results

    def batch_process_documents(
        self, document_paths: List[str], max_workers: int = 4
    ) -> List[Dict]:
        """批量处理文档"""
        results = []

        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(self.process_document, path): path for path in document_paths
            }

            for future in concurrent.futures.as_completed(futures):
                path = futures[future]
                try:
                    result = future.result()
                    result["document_path"] = path
                    # 提取财务信息
                    if result.get("success") and result.get("text"):
                        financial_info = self.extract_financial_info(result["text"])
                        result["financial_info"] = financial_info
                    results.append(result)
                except Exception as e:
                    results.append(
                        {"success": False, "error": str(e), "document_path": path, "text": ""}
                    )

        return results

    def extract_financial_info(self, text: str) -> Dict[str, Any]:
        """从文本中提取财务文档关键信息"""
        import re

        financial_info = {
            "invoices": [],
            "receipts": [],
            "bank_statements": [],
            "total_amount": 0,
            "date": None,
            "invoice_number": None,
            "vendor": None,
            "tax_number": None,
        }

        # 提取金额
        amount_patterns = [
            r"金额[:：]?\s*([\d,]+(\.\d{2})?)\s*元",
            r"总计[:：]?\s*([\d,]+(\.\d{2})?)\s*元",
            r"合计[:：]?\s*([\d,]+(\.\d{2})?)\s*元",
            r"金额[:：]?\s*¥\s*([\d,]+(\.\d{2})?)",
            r"￥\s*([\d,]+(\.\d{2})?)",
            r"([\d,]+(\.\d{2})?)\s*元",
        ]

        total_amount = 0
        for pattern in amount_patterns:
            matches = re.findall(pattern, text, re.MULTILINE)
            for match in matches:
                try:
                    amount = float(match[0].replace(",", ""))
                    if amount > total_amount:
                        total_amount = amount
                except (ValueError, AttributeError):
                    pass
        financial_info["total_amount"] = total_amount

        # 提取日期
        date_patterns = [
            r"日期[:：]?\s*(\d{4}[-/年]\d{1,2}[-/月]\d{1,2}日?)",
            r"开票日期[:：]?\s*(\d{4}[-/年]\d{1,2}[-/月]\d{1,2}日?)",
            r"\d{4}[-/年]\d{1,2}[-/月]\d{1,2}日?",
        ]

        for pattern in date_patterns:
            matches = re.findall(pattern, text, re.MULTILINE)
            if matches:
                financial_info["date"] = matches[0]
                break

        # 提取发票号码
        invoice_patterns = [
            r"发票号码[:：]?\s*(\w+)\s*",
            r"发票号[:：]?\s*(\w+)\s*",
            r"票号[:：]?\s*(\w+)\s*",
        ]

        for pattern in invoice_patterns:
            matches = re.findall(pattern, text, re.MULTILINE)
            if matches:
                financial_info["invoice_number"] = matches[0]
                break

        # 提取供应商名称
        vendor_patterns = [
            r"销售方[:：]?\s*(.+?)\s*",
            r"收款单位[:：]?\s*(.+?)\s*",
            r"单位名称[:：]?\s*(.+?)\s*",
        ]

        for pattern in vendor_patterns:
            matches = re.findall(pattern, text, re.MULTILINE)
            if matches:
                financial_info["vendor"] = matches[0]
                break

        # 提取税号
        tax_patterns = [
            r"纳税人识别号[:：]?\s*(\w+)\s*",
            r"税号[:：]?\s*(\w+)\s*",
            r"统一社会信用代码[:：]?\s*(\w+)\s*",
        ]

        for pattern in tax_patterns:
            matches = re.findall(pattern, text, re.MULTILINE)
            if matches:
                financial_info["tax_number"] = matches[0]
                break

        # 识别文档类型
        if "发票" in text:
            financial_info["invoices"].append(
                {
                    "amount": total_amount,
                    "date": financial_info["date"],
                    "invoice_number": financial_info["invoice_number"],
                    "vendor": financial_info["vendor"],
                    "tax_number": financial_info["tax_number"],
                }
            )
        elif "收据" in text:
            financial_info["receipts"].append(
                {
                    "amount": total_amount,
                    "date": financial_info["date"],
                    "vendor": financial_info["vendor"],
                }
            )
        elif "银行" in text and ("对账单" in text or "流水" in text):
            financial_info["bank_statements"].append(
                {"amount": total_amount, "date": financial_info["date"]}
            )

        return financial_info


class OptimizedDocumentParser:
    """优化版文档解析器 - 支持多种格式和OCR"""

    IMAGE_FORMATS = [".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".gif", ".webp"]
    DOCUMENT_FORMATS = [".xlsx", ".xls", ".docx", ".doc", ".pdf", ".txt", ".md", ".csv"]

    def __init__(self, enable_ocr: bool = True, max_workers: int = 8):
        self.supported_formats = self.DOCUMENT_FORMATS + self.IMAGE_FORMATS
        self.cache = CacheManager(max_size=200)
        self.ocr_processor = OCRProcessor() if enable_ocr else None
        self.max_workers = max_workers
        self._progress_callback = None
        self.memory_threshold = 800 * 1024 * 1024  # 800MB内存阈值

    def set_progress_callback(self, callback):
        """设置进度回调函数"""
        self._progress_callback = callback

    def _report_progress(self, current: int, total: int, message: str = ""):
        """报告处理进度"""
        if self._progress_callback:
            self._progress_callback(
                {
                    "current": current,
                    "total": total,
                    "percent": round(current / total * 100, 1) if total > 0 else 0,
                    "message": message,
                }
            )

    def parse_files(self, file_paths: List[str]) -> Dict[str, Any]:
        """解析所有上传的文件（优化版）"""
        start_time = time.time()

        parsed_data = {
            "documents": [],
            "tables": [],
            "texts": [],
            "images": [],
            "financial_data": {},
            "ocr_results": [],
            "errors": [],
            "stats": {
                "total_files": len(file_paths),
                "processed_files": 0,
                "failed_files": 0,
                "processing_time": 0,
                "cache_hits": 0,
                "memory_usage": 0,
            },
        }

        # 监控内存使用
        import os

        import psutil

        def get_memory_usage():
            process = psutil.Process(os.getpid())
            return process.memory_info().rss

        valid_files = [f for f in file_paths if Path(f).suffix.lower() in self.supported_formats]
        total_files = len(valid_files)

        # 按文件大小排序，优先处理小文件
        file_info = []
        for file_path in valid_files:
            try:
                file_size = os.path.getsize(file_path)
                file_info.append((file_path, file_size))
            except OSError:
                file_info.append((file_path, 0))

        # 按文件大小升序排列
        file_info.sort(key=lambda x: x[1])
        sorted_files = [f[0] for f in file_info]

        document_files = []
        image_files = []

        for file_path in sorted_files:
            ext = Path(file_path).suffix.lower()
            if ext in self.IMAGE_FORMATS:
                image_files.append(file_path)
            else:
                document_files.append(file_path)

        # 并行处理文档文件
        if document_files:
            self._report_progress(0, total_files, "并行处理文档...")

            def process_document(file_path):
                # 检查内存使用
                current_memory = get_memory_usage()
                if current_memory > self.memory_threshold:
                    # 清理缓存以释放内存
                    self.cache.clear()

                cached = self.cache.get(file_path)
                if cached:
                    return (file_path, cached, True)
                try:
                    data = self._parse_document(file_path)
                    # 只缓存小文件的结果
                    file_size = os.path.getsize(file_path)
                    if file_size < 10 * 1024 * 1024:  # 10MB以下
                        self.cache.set(file_path, data)
                    return (file_path, data, False)
                except Exception as e:
                    return (file_path, str(e), None)

            # 根据文件数量动态调整线程数
            actual_workers = min(self.max_workers, len(document_files))
            with concurrent.futures.ThreadPoolExecutor(max_workers=actual_workers) as executor:
                futures = {executor.submit(process_document, path): path for path in document_files}

                for i, future in enumerate(concurrent.futures.as_completed(futures)):
                    self._report_progress(i, total_files, f"处理文档: {Path(futures[future]).name}")

                    file_path, result, is_cache_hit = future.result()

                    if is_cache_hit:
                        self._merge_parsed_data(parsed_data, result)
                        parsed_data["stats"]["processed_files"] += 1
                        parsed_data["stats"]["cache_hits"] += 1
                    elif isinstance(result, dict):
                        self._merge_parsed_data(parsed_data, result)
                        parsed_data["stats"]["processed_files"] += 1
                    else:
                        parsed_data["errors"].append({"file": file_path, "error": result})
                        parsed_data["stats"]["failed_files"] += 1

        # 处理图片和PDF文件的OCR
        ocr_files = []
        for file_path in sorted_files:
            ext = Path(file_path).suffix.lower()
            if ext in self.IMAGE_FORMATS or ext == ".pdf":
                ocr_files.append(file_path)

        if ocr_files and self.ocr_processor and self.ocr_processor.is_available():
            self._report_progress(len(document_files), total_files, "处理文档OCR...")

            ocr_results = self.ocr_processor.batch_process_documents(
                ocr_files, max_workers=self.max_workers
            )

            for result in ocr_results:
                if result.get("success"):
                    parsed_data["ocr_results"].append(result)
                    parsed_data["texts"].append(
                        {
                            "file_path": result.get(
                                "image_path", result.get("pdf_path", result.get("document_path"))
                            ),
                            "text": result["text"],
                            "source": "ocr",
                        }
                    )
                    # 添加财务信息
                    if "financial_info" in result:
                        parsed_data["financial_data"][result.get("document_path", "ocr")] = result[
                            "financial_info"
                        ]
                    parsed_data["stats"]["processed_files"] += 1
                else:
                    parsed_data["errors"].append(
                        {
                            "file": result.get("document_path", "unknown"),
                            "error": result.get("error", "OCR处理失败"),
                        }
                    )
                    parsed_data["stats"]["failed_files"] += 1

        parsed_data["stats"]["processing_time"] = round(time.time() - start_time, 2)
        self._report_progress(total_files, total_files, "处理完成")

        return parsed_data

    def _merge_parsed_data(self, target: Dict, source: Dict):
        """合并解析数据"""
        if "tables" in source:
            target["tables"].extend(source["tables"])
        if "documents" in source:
            target["documents"].extend(source["documents"])
        if "texts" in source:
            target["texts"].extend(source["texts"])
        if "financial_data" in source:
            target["financial_data"].update(source["financial_data"])

    def _parse_document(self, file_path: str) -> Dict[str, Any]:
        """解析单个文档"""
        ext = Path(file_path).suffix.lower()

        if ext in [".xlsx", ".xls"]:
            return self._parse_excel(file_path)
        elif ext in [".docx", ".doc"]:
            return self._parse_word(file_path)
        elif ext == ".pdf":
            return self._parse_pdf(file_path)
        elif ext in [".txt", ".md"]:
            return self._parse_text(file_path)
        elif ext == ".csv":
            return self._parse_csv(file_path)
        else:
            return {"texts": [{"file_path": file_path, "text": ""}]}

    def _parse_excel(self, file_path: str) -> Dict[str, Any]:
        """解析Excel文件（优化版）"""
        result = {"tables": [], "financial_data": {}}

        try:
            import os

            import pandas as pd

            # 检查文件大小
            file_size = os.path.getsize(file_path)

            # 根据文件大小调整处理策略
            if file_size > 50 * 1024 * 1024:  # 50MB以上的大Excel
                chunk_size = 2000
                max_chunks = 5
                max_rows = 5000
            elif file_size > 20 * 1024 * 1024:  # 20-50MB
                chunk_size = 1500
                max_chunks = 8
                max_rows = 8000
            else:
                chunk_size = 1000
                max_chunks = 10
                max_rows = 10000

            xls = pd.ExcelFile(file_path)

            for sheet_name in xls.sheet_names:
                # 对于大Excel文件，使用chunksize进行分块读取
                chunks = pd.read_excel(xls, sheet_name=sheet_name, chunksize=chunk_size)

                all_records = []
                chunk_count = 0
                total_rows = 0

                for chunk in chunks:
                    chunk_records = chunk.to_dict(orient="records")
                    # 限制每个sheet的记录数
                    remaining = max_rows - len(all_records)
                    if remaining > 0:
                        all_records.extend(chunk_records[:remaining])
                    total_rows += len(chunk)
                    chunk_count += 1

                    # 限制处理的chunk数量
                    if chunk_count >= max_chunks or len(all_records) >= max_rows:
                        break

                # 计算财务数据 - 只处理前max_rows行
                try:
                    df = pd.read_excel(xls, sheet_name=sheet_name, nrows=max_rows)
                    numeric_cols = df.select_dtypes(include=["number"]).columns

                    for col in numeric_cols:
                        # 只计算非空值
                        if df[col].count() > 0:
                            result["financial_data"][f"{sheet_name}_{col}"] = {
                                "sum": float(df[col].sum()),
                                "mean": float(df[col].mean()),
                                "count": int(df[col].count()),
                            }

                    result["tables"].append(
                        {
                            "sheet_name": sheet_name,
                            "data": all_records,
                            "columns": list(df.columns),
                            "row_count": total_rows,
                            "col_count": len(df.columns),
                            "processed_rows": len(all_records),
                        }
                    )
                except Exception as sheet_error:
                    # 跳过处理失败的sheet
                    continue
        except Exception as e:
            result["error"] = str(e)

        return result

    def _parse_word(self, file_path: str) -> Dict[str, Any]:
        """解析Word文件（优化版）"""
        result = {"documents": [], "texts": []}

        try:
            from docx import Document

            doc = Document(file_path)

            text_content = []
            for para in doc.paragraphs:
                if para.text.strip():
                    text_content.append(para.text)

            result["documents"].append(
                {
                    "file_path": file_path,
                    "text": "\n".join(text_content),
                    "paragraph_count": len(text_content),
                }
            )

            tables = []
            for table in doc.tables:
                table_data = []
                for row in table.rows:
                    row_data = [cell.text for cell in row.cells]
                    table_data.append(row_data)
                tables.append(table_data)

            if tables:
                result["tables"] = tables

        except Exception as e:
            result["error"] = str(e)

        return result

    def _parse_pdf(self, file_path: str) -> Dict[str, Any]:
        """解析PDF文件（优化版）"""
        result = {"texts": []}

        try:
            import os

            from pypdf import PdfReader

            # 检查文件大小
            file_size = os.path.getsize(file_path)

            # 根据文件大小调整处理策略
            if file_size > 100 * 1024 * 1024:  # 100MB以上的大PDF
                max_pages = 50
                max_text_per_page = 30000
            elif file_size > 50 * 1024 * 1024:  # 50-100MB
                max_pages = 80
                max_text_per_page = 40000
            else:
                max_pages = 100
                max_text_per_page = 50000

            reader = PdfReader(file_path)

            text_content = []
            all_text = []
            processed_pages = 0
            total_text_size = 0
            max_total_text = 1000000  # 最大总文本量1MB

            for page_num, page in enumerate(reader.pages):
                if processed_pages >= max_pages:
                    break

                try:
                    text = page.extract_text()
                    if text:
                        # 限制每页文本长度
                        page_text = text[:max_text_per_page]

                        # 检查总文本大小
                        if total_text_size + len(page_text) > max_total_text:
                            remaining = max_total_text - total_text_size
                            if remaining > 0:
                                page_text = page_text[:remaining]
                                text_content.append(
                                    {"page": page_num + 1, "text": page_text, "truncated": True}
                                )
                                all_text.append(page_text)
                                total_text_size = max_total_text
                            break

                        text_content.append({"page": page_num + 1, "text": page_text})
                        all_text.append(page_text)
                        total_text_size += len(page_text)
                        processed_pages += 1
                except Exception as page_error:
                    # 跳过处理失败的页面
                    continue

            result["texts"].append(
                {
                    "file_path": file_path,
                    "pages": text_content,
                    "page_count": len(reader.pages),
                    "processed_pages": processed_pages,
                    "text": "\n".join(all_text),
                    "file_size": file_size,
                    "truncated": total_text_size >= max_total_text,
                }
            )

        except Exception as e:
            result["error"] = str(e)

        return result

    def _parse_text(self, file_path: str) -> Dict[str, Any]:
        """解析文本文件"""
        result = {"texts": []}

        try:
            # 流式读取大文本文件，避免一次性加载
            max_chars = 1000000  # 限制最大读取字符数
            read_chars = 0
            content_lines = []
            line_count = 0

            def read_file_with_encoding(encoding):
                nonlocal read_chars, content_lines, line_count
                with open(file_path, "r", encoding=encoding) as f:
                    while read_chars < max_chars:
                        line = f.readline()
                        if not line:
                            break
                        line_count += 1
                        line_length = len(line)
                        if read_chars + line_length <= max_chars:
                            content_lines.append(line)
                            read_chars += line_length
                        else:
                            # 读取部分行
                            remaining = max_chars - read_chars
                            content_lines.append(line[:remaining])
                            read_chars = max_chars
                            break

            try:
                read_file_with_encoding("utf-8")
            except UnicodeDecodeError:
                # 重置变量
                read_chars = 0
                content_lines = []
                line_count = 0
                read_file_with_encoding("gbk")

            content = "".join(content_lines)

            result["texts"].append(
                {
                    "file_path": file_path,
                    "text": content,
                    "line_count": line_count,
                    "truncated": read_chars >= max_chars,
                }
            )
        except Exception as e:
            result["error"] = str(e)

        return result

    def _parse_csv(self, file_path: str) -> Dict[str, Any]:
        """解析CSV文件"""
        result = {"tables": [], "texts": []}

        try:
            import pandas as pd

            # 对于大CSV文件，使用chunksize进行分块读取
            chunks = pd.read_csv(file_path, chunksize=1000)

            all_records = []
            chunk_count = 0
            total_rows = 0
            columns = None

            for chunk in chunks:
                if columns is None:
                    columns = list(chunk.columns)

                chunk_records = chunk.to_dict(orient="records")
                all_records.extend(chunk_records[:1000])  # 限制最多1000条记录
                total_rows += len(chunk)
                chunk_count += 1

                # 只处理前10个chunk，避免内存溢出
                if chunk_count >= 10:
                    break

            result["tables"].append(
                {"data": all_records, "columns": columns or [], "row_count": total_rows}
            )

            # 生成文本摘要
            text_summary = f"CSV文件: {file_path}\n"
            text_summary += f"列数: {len(columns or [])}\n"
            text_summary += f"行数: {total_rows}\n"
            if columns:
                text_summary += (
                    f"列名: {', '.join(columns[:10])}{'...' if len(columns) > 10 else ''}\n"
                )

            result["texts"].append({"file_path": file_path, "text": text_summary})

        except Exception as e:
            result["error"] = str(e)

        return result

    def clear_cache(self):
        """清空缓存"""
        self.cache.clear()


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


class AuditDocumentGenerator(DocumentGenerator):
    """审计文档生成器"""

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

    def generate_audit整改方案(self, data: Dict[str, Any], output_path: str):
        """生成审计整改方案"""
        self.add_title("审计整改方案")

        if "subtitle" in data:
            self.add_subtitle(data["subtitle"])

        self.add_heading("一、整改目标", level=2)
        self.add_paragraph(data.get("整改目标", "无"))

        self.add_heading("二、整改任务", level=2)
        issues = data.get("issues", [])
        for i, issue in enumerate(issues, 1):
            self.add_heading(f"{i}. {issue.get('title', '问题')}", level=3)
            self.add_paragraph(f"问题描述：{issue.get('description', '无')}")
            self.add_paragraph(f"整改措施：{issue.get('rectification', '无')}")
            self.add_paragraph(f"责任部门：{issue.get('department', '无')}")
            self.add_paragraph(f"整改期限：{issue.get('deadline', '无')}")

        self.add_heading("三、整改保障措施", level=2)
        measures = data.get("保障措施", [])
        for i, measure in enumerate(measures, 1):
            self.add_paragraph(f"{i}. {measure}")

        self.add_footer()
        return self.save(output_path)

    def generate_custom_template(self, data: Dict[str, Any], output_path: str):
        """生成自定义模板文档"""
        template_name = data.get("template_name", "自定义文档")
        self.add_title(template_name)

        if "subtitle" in data:
            self.add_subtitle(data["subtitle"])

        # 处理自定义内容
        sections = data.get("sections", [])
        for section in sections:
            if "heading" in section:
                level = section.get("level", 2)
                self.add_heading(section["heading"], level=level)
            if "content" in section:
                if isinstance(section["content"], list):
                    for item in section["content"]:
                        self.add_paragraph(item)
                else:
                    self.add_paragraph(section["content"])
            if "table" in section:
                table_data = section["table"].get("data", [])
                headers = section["table"].get("headers", [])
                if table_data and headers:
                    self.add_table(table_data, headers)

        self.add_footer()
        return self.save(output_path)

    def generate_audit_notification(self, data: Dict[str, Any], output_path: str):
        """生成审计通知书"""
        self.add_title("审计通知书")

        # 文号
        if "document_number" in data:
            self.add_paragraph(f"文号：{data['document_number']}", indent=False)

        # 被审计单位
        self.add_paragraph(f"{data.get('audit_object', '被审计单位')}：")

        # 正文
        self.add_paragraph(
            f"根据《中华人民共和国审计法》规定，我单位决定对你单位进行审计。现将有关事项通知如下："
        )

        self.add_heading("一、审计范围和内容", level=2)
        self.add_paragraph(f"审计范围：{data.get('audit_scope', '未知')}")
        self.add_paragraph(f"审计内容：{data.get('audit_content', '未知')}")

        self.add_heading("二、审计时间", level=2)
        self.add_paragraph(
            f"自{data.get('start_date', '未知')}起，预计需要{data.get('duration', '未知')}个工作日。"
        )

        self.add_heading("三、审计组成员", level=2)
        team_members = data.get("team_members", [])
        for i, member in enumerate(team_members, 1):
            self.add_paragraph(f"{i}. {member}")

        self.add_heading("四、要求", level=2)
        self.add_paragraph("1. 请提供相关资料和必要的工作条件。")
        self.add_paragraph("2. 请及时提供真实、完整的财务会计资料。")
        self.add_paragraph("3. 请安排相关人员配合审计工作。")

        # 落款
        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计单位')}", indent=False)
        self.add_paragraph(
            f"{data.get('date', datetime.now().strftime('%Y年%m月%d日'))}", indent=False
        )

        self.add_footer()
        return self.save(output_path)

    def generate_audit_implementation_plan(self, data: Dict[str, Any], output_path: str):
        """生成审计实施方案"""
        self.add_title("审计实施方案")

        if "subtitle" in data:
            self.add_subtitle(data["subtitle"])

        self.add_heading("一、编制依据", level=2)
        self.add_paragraph("根据《中华人民共和国审计法》和相关审计准则。")

        self.add_heading("二、审计目标", level=2)
        self.add_paragraph(data.get("audit_objective", "无"))

        self.add_heading("三、审计范围", level=2)
        self.add_paragraph(f"时间范围：{data.get('time_scope', '未知')}")
        self.add_paragraph(f"空间范围：{data.get('space_scope', '未知')}")

        self.add_heading("四、审计内容和重点", level=2)
        audit_contents = data.get("audit_contents", [])
        for i, content in enumerate(audit_contents, 1):
            self.add_heading(f"{i}. {content.get('title', '内容')}", level=3)
            self.add_paragraph(content.get("description", "无"))

        self.add_heading("五、审计方法", level=2)
        self.add_paragraph(data.get("audit_method", "无"))

        self.add_heading("六、审计步骤和时间安排", level=2)
        schedule = data.get("schedule", [])
        for i, step in enumerate(schedule, 1):
            self.add_paragraph(
                f"{i}. {step.get('stage', '阶段')}：{step.get('time', '未知')} - {step.get('content', '无')}"
            )

        self.add_heading("七、审计组成员及分工", level=2)
        team = data.get("team", [])
        for member in team:
            self.add_paragraph(
                f"{member.get('name', '姓名')}：{member.get('responsibility', '职责')}"
            )

        self.add_heading("八、工作要求", level=2)
        requirements = data.get("requirements", [])
        for i, req in enumerate(requirements, 1):
            self.add_paragraph(f"{i}. {req}")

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

    def generate_audit_decision(self, data: Dict[str, Any], output_path: str):
        """生成审计决定书"""
        self.add_title("审计决定书")

        # 文号
        if "document_number" in data:
            self.add_paragraph(f"文号：{data['document_number']}", indent=False)

        # 被审计单位
        self.add_paragraph(f"{data.get('audit_object', '被审计单位')}：")

        # 正文
        self.add_paragraph(
            f"根据《中华人民共和国审计法》的规定，我单位对你单位进行了审计，现作出如下审计决定："
        )

        self.add_heading("一、审计发现的问题", level=2)
        issues = data.get("issues", [])
        for i, issue in enumerate(issues, 1):
            self.add_paragraph(f"{i}. {issue.get('description', '无')}")

        self.add_heading("二、审计处理决定", level=2)
        decisions = data.get("decisions", [])
        for i, decision in enumerate(decisions, 1):
            self.add_paragraph(f"{i}. {decision}")

        self.add_heading("三、执行要求", level=2)
        self.add_paragraph(
            "1. 你单位应当自收到本决定之日起30日内执行完毕，并将执行结果书面报告我单位。"
        )
        self.add_paragraph(
            "2. 如对本决定不服，可以在收到本决定之日起60日内，向本级人民政府或者上一级审计机关申请复议。"
        )

        # 落款
        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计单位')}", indent=False)
        self.add_paragraph(
            f"{data.get('date', datetime.now().strftime('%Y年%m月%d日'))}", indent=False
        )

        self.add_footer()
        return self.save(output_path)

    def generate_audit_transfer(self, data: Dict[str, Any], output_path: str):
        """生成审计移送处理书"""
        self.add_title("审计移送处理书")

        # 文号
        if "document_number" in data:
            self.add_paragraph(f"文号：{data['document_number']}", indent=False)

        # 移送单位
        self.add_paragraph(f"{data.get('transfer_to', '移送单位')}：")

        # 正文
        self.add_paragraph(
            f"根据《中华人民共和国审计法》的规定，我单位在对{data.get('audit_object', '被审计单位')}进行审计时，发现以下问题需要移送你单位处理："
        )

        self.add_heading("一、移送事项", level=2)
        transfer_items = data.get("transfer_items", [])
        for i, item in enumerate(transfer_items, 1):
            self.add_heading(f"{i}. {item.get('title', '事项')}", level=3)
            self.add_paragraph(f"问题描述：{item.get('description', '无')}")
            self.add_paragraph(f"相关证据：{item.get('evidence', '无')}")

        self.add_heading("二、移送依据", level=2)
        self.add_paragraph(data.get("transfer_basis", "根据相关法律法规的规定"))

        self.add_heading("三、附件", level=2)
        attachments = data.get("attachments", [])
        for i, attachment in enumerate(attachments, 1):
            self.add_paragraph(f"{i}. {attachment}")

        # 落款
        self.add_paragraph("")
        self.add_paragraph(f"{data.get('audit_unit', '审计单位')}", indent=False)
        self.add_paragraph(
            f"{data.get('date', datetime.now().strftime('%Y年%m月%d日'))}", indent=False
        )

        self.add_footer()
        return self.save(output_path)

    def generate_audit_work_plan(self, data: Dict[str, Any], output_path: str):
        """生成审计工作方案"""
        self.add_title("审计工作方案")

        if "subtitle" in data:
            self.add_subtitle(data["subtitle"])

        self.add_heading("一、编制依据", level=2)
        self.add_paragraph("根据年度审计工作计划和相关要求。")

        self.add_heading("二、审计目标", level=2)
        self.add_paragraph(data.get("audit_objective", "无"))

        self.add_heading("三、审计范围", level=2)
        self.add_paragraph(f"被审计单位：{data.get('audit_object', '未知')}")
        self.add_paragraph(f"审计期间：{data.get('audit_period', '未知')}")

        self.add_heading("四、审计内容和重点", level=2)
        audit_contents = data.get("audit_contents", [])
        for i, content in enumerate(audit_contents, 1):
            self.add_heading(f"{i}. {content.get('title', '内容')}", level=3)
            self.add_paragraph(content.get("description", "无"))

        self.add_heading("五、审计组织和分工", level=2)
        team = data.get("team", [])
        for member in team:
            self.add_paragraph(
                f"{member.get('name', '姓名')}：{member.get('responsibility', '职责')}"
            )

        self.add_heading("六、审计时间安排", level=2)
        schedule = data.get("schedule", [])
        for i, step in enumerate(schedule, 1):
            self.add_paragraph(f"{i}. {step.get('stage', '阶段')}：{step.get('time', '未知')}")

        self.add_heading("七、审计要求", level=2)
        requirements = data.get("requirements", [])
        for i, req in enumerate(requirements, 1):
            self.add_paragraph(f"{i}. {req}")

        self.add_footer()
        return self.save(output_path)

    def generate_audit_issue_list(self, data: Dict[str, Any], output_path: str):
        """生成审计发现问题情况表"""
        self.add_title("审计发现问题情况表")

        self.add_paragraph(f"被审计单位：{data.get('audit_object', '_______________')}")
        self.add_paragraph(f"审计项目：{data.get('project_name', '_______________')}")
        self.add_paragraph(f"审计期间：{data.get('audit_period', '_______________')}")

        self.add_paragraph("")

        issues = data.get("issues", [])

        if not issues:
            self.add_paragraph("本次审计未发现需要整改的问题。")
            self.add_footer()
            return self.save(output_path)

        self.add_heading(f"共发现 {len(issues)} 个问题", level=2)

        for idx, issue in enumerate(issues, 1):
            self.add_heading(f"问题{idx}：{issue.get('title', '')}", level=3)

            info_items = [
                ["问题类别", issue.get("category", "")],
                ["严重程度", issue.get("severity", "")],
                ["涉及金额", f"{issue.get('amount', '')} 万元" if issue.get("amount") else ""],
            ]
            self.add_table(info_items, ["项目", "内容"])

            self.add_paragraph(f"问题描述：{issue.get('description', '')}")

            if issue.get("evidence"):
                self.add_paragraph(f"审计证据：{issue.get('evidence', '')}")

            if issue.get("regulation"):
                self.add_paragraph(f"定性依据：{issue.get('regulation', '')}")

            rect_type = issue.get("rectification_type", "")
            if not rect_type:
                severity = issue.get("severity", "")
                if severity == "重大":
                    rect_type = "立行立改"
                elif severity == "重要":
                    rect_type = "分阶段整改"
                else:
                    rect_type = "持续整改"

            self.add_paragraph(f"整改类型：{rect_type}")
            self.add_paragraph(f"整改要求：{issue.get('suggestion', '')}")
            self.add_paragraph(f"整改时限：{issue.get('deadline', '')}")

            if issue.get("responsibility"):
                self.add_paragraph(f"责任界定：{issue.get('responsibility', '')}")

            self.add_paragraph("")

        summary = data.get("summary", "")
        if summary:
            self.add_heading("问题汇总", level=2)
            self.add_paragraph(summary)

        self.add_footer()
        return self.save(output_path)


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
