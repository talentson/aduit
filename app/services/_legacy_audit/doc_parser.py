import concurrent.futures
import hashlib
import os
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.logger import logger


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
            logger.warning("警告: pytesseract未安装，OCR功能不可用")
        try:
            from pdf2image import convert_from_path

            self._pdf_available = True
        except ImportError:
            self._pdf_available = False
            logger.warning("警告: pdf2image未安装，PDF OCR功能不可用")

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
                except (ValueError, AttributeError) as exc:
                    logger.warning(f"[audit.doc_parser] Unhandled ValueError, AttributeError: {exc}", exc_info=True)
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
