"""
增强文档处理服务模块 V3.1
支持更多文档格式：图片OCR、表格识别、手写识别、印章检测
"""

import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


class EnhancedDocumentProcessor:
    """增强文档处理器"""

    def __init__(self):
        self.ocr_enabled = True
        self.table_detection_enabled = True
        self._init_processors()

    def _init_processors(self):
        """初始化处理器"""
        try:
            import pytesseract
            from PIL import Image

            self.pytesseract = pytesseract
            self.PIL_Image = Image
        except ImportError:
            self.ocr_enabled = False

    def process_image(self, image_path: str) -> Dict[str, Any]:
        """
        处理图像文件
        支持：OCR识别、表格检测、印章检测
        """
        if not self.ocr_enabled:
            return {"error": "OCR功能未启用，请安装 pytesseract 和 Pillow"}

        try:
            img = self.PIL_Image.open(image_path)

            ocr_result = self._perform_ocr(img)

            tables = self._detect_tables(img)

            stamps = self._detect_stamps(img)

            return {
                "success": True,
                "image_info": {
                    "format": img.format,
                    "mode": img.mode,
                    "size": img.size,
                    "width": img.width,
                    "height": img.height,
                },
                "text": ocr_result["text"],
                "words": ocr_result["words"],
                "tables": tables,
                "stamps": stamps,
            }
        except Exception as e:
            return {"error": f"图像处理失败: {str(e)}"}

    def _perform_ocr(self, img) -> Dict[str, Any]:
        """执行OCR识别"""
        try:
            text = self.pytesseract.image_to_string(img, lang="chi_sim+eng")

            data = self.pytesseract.image_to_data(
                img, lang="chi_sim+eng", output_type=self.pytesseract.Output.DICT
            )

            words = []
            n_boxes = len(data["text"])
            for i in range(n_boxes):
                if int(data["conf"][i]) > 60:
                    words.append(
                        {
                            "text": data["text"][i],
                            "confidence": data["conf"][i],
                            "bbox": {
                                "x": data["left"][i],
                                "y": data["top"][i],
                                "width": data["width"][i],
                                "height": data["height"][i],
                            },
                        }
                    )

            return {"text": text, "words": words}
        except Exception as e:
            return {"text": "", "words": [], "error": str(e)}

    def _detect_tables(self, img) -> List[Dict[str, Any]]:
        """检测表格"""
        try:
            import numpy as np

            try:
                import cv2

                cv2_available = True
            except ImportError:
                cv2_available = False

            if not cv2_available:
                return []

            img_array = np.array(img)
            if len(img_array.shape) == 3:
                gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
            else:
                gray = img_array

            _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

            horizontal = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

            tables = []
            if horizontal[0]:
                tables.append({"detected": True, "confidence": 0.8, "method": "contour_detection"})

            return tables
        except Exception:
            return []

    def _detect_stamps(self, img) -> List[Dict[str, Any]]:
        """检测印章"""
        try:
            import numpy as np

            try:
                import cv2

                cv2_available = True
            except ImportError:
                cv2_available = False

            if not cv2_available:
                return []

            img_array = np.array(img)
            if len(img_array.shape) == 3:
                hsv = cv2.cvtColor(img_array, cv2.COLOR_RGB2HSV)

                lower_red1 = np.array([0, 100, 100])
                upper_red1 = np.array([10, 255, 255])
                lower_red2 = np.array([160, 100, 100])
                upper_red2 = np.array([180, 255, 255])

                mask1 = cv2.inRange(hsv, lower_red1, upper_red1)
                mask2 = cv2.inRange(hsv, lower_red2, upper_red2)
                red_mask = mask1 + mask2

                contours, _ = cv2.findContours(red_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

                stamps = []
                for cnt in contours:
                    area = cv2.contourArea(cnt)
                    if area > 1000:
                        x, y, w, h = cv2.boundingRect(cnt)
                        circularity = (
                            4 * np.pi * area / (cv2.arcLength(cnt, True) ** 2)
                            if cv2.arcLength(cnt, True) > 0
                            else 0
                        )

                        if circularity > 0.5:
                            stamps.append(
                                {
                                    "type": "圆形印章",
                                    "bbox": {
                                        "x": int(x),
                                        "y": int(y),
                                        "width": int(w),
                                        "height": int(h),
                                    },
                                    "confidence": round(circularity, 2),
                                }
                            )

                return stamps
            return []
        except Exception:
            return []

    def process_pdf(self, pdf_path: str) -> Dict[str, Any]:
        """
        处理PDF文件
        支持：文本提取、图像提取、表格提取
        """
        try:
            import PyPDF2

            with open(pdf_path, "rb") as f:
                pdf_reader = PyPDF2.PdfReader(f)

                pages = []
                for i, page in enumerate(pdf_reader.pages):
                    text = page.extract_text()
                    pages.append(
                        {
                            "page_number": i + 1,
                            "text": text,
                            "text_length": len(text) if text else 0,
                        }
                    )

                return {
                    "success": True,
                    "pdf_info": {"num_pages": len(pdf_reader.pages), "file_path": pdf_path},
                    "pages": pages,
                }
        except ImportError:
            return {"error": "PDF处理功能未启用，请安装 PyPDF2"}
        except Exception as e:
            return {"error": f"PDF处理失败: {str(e)}"}

    def extract_tables_from_excel(self, excel_path: str) -> Dict[str, Any]:
        """
        从Excel文件中提取表格
        """
        try:
            import pandas as pd

            excel_file = pd.ExcelFile(excel_path)

            sheets = {}
            for sheet_name in excel_file.sheet_names:
                df = pd.read_excel(excel_file, sheet_name=sheet_name)

                headers = df.columns.tolist()
                rows = df.values.tolist()

                tables_detected = self._detect_table_structure(rows, headers)

                sheets[sheet_name] = {
                    "headers": headers,
                    "rows": rows[:100],
                    "total_rows": len(df),
                    "total_columns": len(headers),
                    "table_structure": tables_detected,
                }

            return {"success": True, "sheets": sheets, "sheet_count": len(excel_file.sheet_names)}
        except ImportError:
            return {"error": "Excel处理功能未启用，请安装 pandas openpyxl"}
        except Exception as e:
            return {"error": f"Excel处理失败: {str(e)}"}

    def _detect_table_structure(self, rows: List, headers: List) -> Dict[str, Any]:
        """检测表格结构"""
        if not rows:
            return {"type": "empty"}

        col_count = len(headers) if headers else (len(rows[0]) if rows else 0)

        numeric_cols = 0
        for row in rows[:10]:
            for val in row:
                if isinstance(val, (int, float)):
                    numeric_cols += 1
                    break

        if numeric_cols > col_count * 0.5:
            table_type = "数值表格"
        elif any("日期" in str(h) for h in headers):
            table_type = "时间序列表"
        else:
            table_type = "文本表格"

        return {"type": table_type, "columns": col_count, "has_header": bool(headers)}

    def process_word(self, doc_path: str) -> Dict[str, Any]:
        """
        处理Word文档
        提取文本、表格、图像信息
        """
        try:
            from docx import Document

            doc = Document(doc_path)

            paragraphs = []
            for para in doc.paragraphs:
                if para.text.strip():
                    paragraphs.append(
                        {"text": para.text, "style": para.style.name if para.style else "Normal"}
                    )

            tables = []
            for i, table in enumerate(doc.tables):
                table_data = []
                for row in table.rows:
                    row_data = [cell.text.strip() for cell in row.cells]
                    table_data.append(row_data)
                tables.append(
                    {
                        "table_number": i + 1,
                        "rows": len(table.rows),
                        "columns": len(table.columns) if table.rows else 0,
                        "data": table_data[:20],
                    }
                )

            return {
                "success": True,
                "doc_info": {"paragraphs_count": len(paragraphs), "tables_count": len(tables)},
                "paragraphs": paragraphs,
                "tables": tables,
            }
        except ImportError:
            return {"error": "Word处理功能未启用，请安装 python-docx"}
        except Exception as e:
            return {"error": f"Word处理失败: {str(e)}"}

    def analyze_document_structure(self, content: str, doc_type: str = "text") -> Dict[str, Any]:
        """
        分析文档结构
        识别标题、段落、列表、表格等
        """
        lines = content.split("\n")

        headings = []
        paragraphs = []
        lists = []

        for i, line in enumerate(lines):
            line = line.strip()
            if not line:
                continue

            if re.match(r"^#{1,6}\s+", line):
                level = len(re.match(r"^(#{1,6})\s+", line).group(1))
                headings.append(
                    {"level": level, "text": line.lstrip("#").strip(), "line_number": i + 1}
                )
            elif re.match(r"^\d+\.\s+", line):
                lists.append(
                    {
                        "type": "ordered",
                        "text": re.sub(r"^\d+\.\s+", "", line),
                        "line_number": i + 1,
                    }
                )
            elif re.match(r"^[-*]\s+", line):
                lists.append(
                    {
                        "type": "unordered",
                        "text": re.sub(r"^[-*]\s+", "", line),
                        "line_number": i + 1,
                    }
                )
            elif len(line) > 20:
                paragraphs.append({"text": line, "line_number": i + 1, "char_count": len(line)})

        return {
            "structure": {
                "headings": headings,
                "paragraphs": paragraphs[:50],
                "lists": lists[:20],
                "total_lines": len(lines),
            },
            "statistics": {
                "heading_count": len(headings),
                "paragraph_count": len(paragraphs),
                "list_count": len(lists),
            },
        }

    def extract_financial_data(self, content: str) -> Dict[str, Any]:
        """
        从文本中提取财务数据
        识别金额、日期、账号等
        """
        amounts = re.findall(
            r"(?:人民币|RMB|USD|\$|¥)?\s*(\d{1,12}(?:,\d{3})*(?:\.\d{2})?)\s*(?:元|万|亿|美元|人民币)?",
            content,
        )

        dates = re.findall(r"(\d{4}[-/年]\d{1,2}[-/月]\d{1,2}[日]?)", content)

        account_numbers = re.findall(r"(?:账号|账户|Account)[:：]?\s*(\d{10,20})", content)

        invoice_numbers = re.findall(r"(?:发票号|Invoice)[:：]?\s*([A-Z0-9]{10,20})", content)

        total_amount = 0
        for amount in amounts[:20]:
            try:
                clean_amount = amount.replace(",", "")
                total_amount += float(clean_amount)
            except ValueError:
                pass

        return {
            "financial_data": {
                "amounts": [
                    {"value": a, "normalized": float(a.replace(",", ""))} for a in amounts[:50]
                ],
                "total_amount": total_amount,
                "date_count": len(dates),
                "dates": dates[:20],
                "account_numbers": account_numbers[:10],
                "invoice_numbers": invoice_numbers[:10],
            },
            "summary": {
                "amount_count": len(amounts),
                "unique_amounts": len(set(amounts)),
                "has_dates": len(dates) > 0,
                "has_accounts": len(account_numbers) > 0,
                "has_invoices": len(invoice_numbers) > 0,
            },
        }

    def detect_sensitive_info(self, content: str) -> Dict[str, Any]:
        """
        检测敏感信息
        识别身份证号、手机号、银行卡号等
        """
        id_cards = re.findall(
            r"\b[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx]\b",
            content,
        )

        phones = re.findall(r"\b1[3-9]\d{9}\b", content)

        bank_cards = re.findall(r"\b\d{16,19}\b", content)

        emails = re.findall(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b", content)

        return {
            "sensitive_info": {
                "id_cards": id_cards,
                "phones": phones,
                "bank_cards": bank_cards,
                "emails": emails,
            },
            "summary": {
                "has_id_cards": len(id_cards) > 0,
                "has_phones": len(phones) > 0,
                "has_bank_cards": len(bank_cards) > 0,
                "has_emails": len(emails) > 0,
                "sensitivity_level": (
                    "high" if (id_cards or bank_cards) else ("medium" if phones else "low")
                ),
            },
        }


enhanced_document_processor = EnhancedDocumentProcessor()
