import hashlib
import json
import logging
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import PIL
import requests
from bs4 import BeautifulSoup
from PIL import Image


class KnowledgeImporter:
    """知识库导入器 - 支持多种知识导入方式"""

    def __init__(self):
        self.supported_formats = [
            ".txt",
            ".md",
            ".docx",
            ".doc",
            ".pdf",
            ".xlsx",
            ".xls",
            ".json",
            ".csv",
            ".pptx",
            ".ppt",
            ".jpg",
            ".jpeg",
            ".png",
            ".bmp",
            ".tiff",
        ]
        self.imported_items = []
        self.categories = {
            "regulation": "法规",
            "case": "案例",
            "issue": "问题",
            "plan": "方案",
            "notification": "通知",
            "report": "报告",
            "web_content": "网页内容",
            "database": "数据库",
            "api": "API",
            "general": "通用",
        }
        # 数据安全与隐私保护配置
        self.sensitive_patterns = {
            "phone": r"1[3-9]\d{9}",  # 手机号
            "id_card": r"[1-9]\d{5}(18|19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{3}[0-9Xx]",  # 身份证号
            "bank_card": r"\d{16,19}",  # 银行卡号
            "email": r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}",  # 邮箱
            "address": r"[省市县].+?[路街道].+?[号栋楼]",  # 地址
            "name": r"[\u4e00-\u9fa5]{2,4}",  # 姓名
        }
        # 配置日志
        logging.basicConfig(
            level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )
        self.logger = logging.getLogger("KnowledgeImporter")

    def scan_local_files(self, folder_path: str, extensions: List[str] = None) -> List[Dict]:
        """扫描本地文件夹，查找可导入的知识文件"""
        results = []

        if extensions is None:
            extensions = self.supported_formats

        folder = Path(folder_path)
        if not folder.exists():
            return results

        for ext in extensions:
            for file_path in folder.rglob(f"*{ext}"):
                try:
                    file_info = {
                        "path": str(file_path),
                        "name": file_path.name,
                        "size": file_path.stat().st_size,
                        "modified": datetime.fromtimestamp(file_path.stat().st_mtime).strftime(
                            "%Y-%m-%d %H:%M:%S"
                        ),
                        "extension": ext,
                        "content_type": self._guess_content_type(file_path.name),
                    }
                    results.append(file_info)
                except Exception as e:
                    print(f"读取文件信息失败: {file_path}, {e}")

        return results

    def _guess_content_type(self, filename: str) -> str:
        """根据文件名猜测内容类型"""
        name_lower = filename.lower()

        if "法规" in name_lower or "法律" in name_lower or "条例" in name_lower:
            return "regulation"
        elif "案例" in name_lower:
            return "case"
        elif "问题" in name_lower:
            return "issue"
        elif "方案" in name_lower or "计划" in name_lower:
            return "plan"
        elif "通知" in name_lower:
            return "notification"
        elif "报告" in name_lower:
            return "report"
        else:
            return "general"

    def import_file(self, file_path: str, content_type: str = None) -> Dict:
        """导入单个文件到知识库"""
        path = Path(file_path)

        if not path.exists():
            return {"success": False, "error": "文件不存在"}

        if path.suffix.lower() not in self.supported_formats:
            return {"success": False, "error": f"不支持的文件格式: {path.suffix}"}

        # 检查文件大小，限制为1G
        max_size = 1 * 1024 * 1024 * 1024  # 1G
        if path.stat().st_size > max_size:
            return {
                "success": False,
                "error": f"文件大小超过限制（1G）: {path.stat().st_size / (1024 * 1024):.2f}MB",
            }

        content_type = content_type or self._guess_content_type(path.name)

        try:
            if path.suffix.lower() in [".txt", ".md", ".json", ".csv"]:
                content = self._read_text_file(path)
            elif path.suffix.lower() in [".docx", ".doc"]:
                content = self._read_word_file(path)
            elif path.suffix.lower() == ".pdf":
                content = self._read_pdf_file(path)
            elif path.suffix.lower() in [".xlsx", ".xls"]:
                content = self._read_excel_file(path)
            elif path.suffix.lower() in [".pptx", ".ppt"]:
                content = self._read_powerpoint_file(path)
            elif path.suffix.lower() in [".jpg", ".jpeg", ".png", ".bmp", ".tiff"]:
                content = self._read_image_file(path)
            else:
                return {"success": False, "error": "无法读取文件内容"}

            # 确保数据安全，处理敏感信息
            security_result = self.ensure_data_security(content)
            masked_content = security_result["masked_content"]

            item = {
                "id": self._generate_id(masked_content),
                "title": path.stem,
                "content": masked_content[:5000],
                "content_type": content_type,
                "source": str(path),
                "import_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "keywords": self._extract_keywords(masked_content),
                "file_size": path.stat().st_size,
                "tags": [],
                "has_sensitive_info": security_result["has_sensitive_info"],
                "sensitive_info_types": (
                    list(security_result["sensitive_info"].keys())
                    if security_result["has_sensitive_info"]
                    else []
                ),
            }

            self.imported_items.append(item)
            return {"success": True, "item": item}

        except Exception as e:
            return {"success": False, "error": str(e)}

    def fetch_webpage(self, url: str) -> Dict:
        """抓取网页内容"""
        try:
            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
            response = requests.get(url, headers=headers, timeout=30)
            response.encoding = response.apparent_encoding

            soup = BeautifulSoup(response.text, "html.parser")

            for script in soup(["script", "style"]):
                script.decompose()

            title = soup.title.string if soup.title else url
            text = soup.get_text()
            lines = (line.strip() for line in text.splitlines())
            chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
            content = "\n".join(chunk for chunk in chunks if chunk)

            item = {
                "id": self._generate_id(content),
                "title": title[:200],
                "content": content[:5000],
                "content_type": "web_content",
                "source": url,
                "import_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "keywords": self._extract_keywords(content),
                "url": url,
                "tags": [],
            }

            return {"success": True, "item": item}

        except Exception as e:
            return {"success": False, "error": str(e)}

    def import_from_api(self, api_url: str, headers: dict = None) -> Dict:
        """从API导入知识"""
        try:
            default_headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            }
            if headers:
                default_headers.update(headers)

            response = requests.get(api_url, headers=default_headers, timeout=30)
            response.raise_for_status()

            data = response.json()

            items = []
            if isinstance(data, list):
                for item_data in data:
                    item = {
                        "id": self._generate_id(str(item_data)),
                        "title": item_data.get("title", "API数据"),
                        "content": str(item_data)[:5000],
                        "content_type": "api",
                        "source": api_url,
                        "import_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "keywords": self._extract_keywords(str(item_data)),
                        "api_data": item_data,
                        "tags": [],
                    }
                    items.append(item)
                    self.imported_items.append(item)
            else:
                item = {
                    "id": self._generate_id(str(data)),
                    "title": data.get("title", "API数据"),
                    "content": str(data)[:5000],
                    "content_type": "api",
                    "source": api_url,
                    "import_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "keywords": self._extract_keywords(str(data)),
                    "api_data": data,
                    "tags": [],
                }
                items.append(item)
                self.imported_items.append(item)

            return {"success": True, "items": items, "total": len(items)}

        except Exception as e:
            return {"success": False, "error": str(e)}

    def import_from_database(self, connection_string: str, query: str) -> Dict:
        """从数据库导入知识"""
        try:
            import sqlite3

            conn = sqlite3.connect(connection_string)
            cursor = conn.cursor()
            cursor.execute(query)
            rows = cursor.fetchall()
            conn.close()

            items = []
            for row in rows:
                content = str(row)
                item = {
                    "id": self._generate_id(content),
                    "title": f"数据库记录_{len(items) + 1}",
                    "content": content[:5000],
                    "content_type": "database",
                    "source": connection_string,
                    "import_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "keywords": self._extract_keywords(content),
                    "database_row": row,
                    "tags": [],
                }
                items.append(item)
                self.imported_items.append(item)

            return {"success": True, "items": items, "total": len(items)}

        except Exception as e:
            return {"success": False, "error": str(e)}

    def import_from_excel_structured(self, file_path: str, sheet_name: str = None) -> Dict:
        """从Excel表格导入结构化知识"""
        try:
            import pandas as pd

            if sheet_name:
                df = pd.read_excel(file_path, sheet_name=sheet_name)
            else:
                df = pd.read_excel(file_path)

            items = []
            for index, row in df.iterrows():
                content = row.to_string()
                item = {
                    "id": self._generate_id(content),
                    "title": row.get("title", row.get("名称", f"Excel记录_{index + 1}")),
                    "content": content[:5000],
                    "content_type": self._guess_content_type(str(row.get("title", ""))),
                    "source": file_path,
                    "import_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "keywords": self._extract_keywords(content),
                    "excel_row": row.to_dict(),
                    "tags": [],
                }
                items.append(item)
                self.imported_items.append(item)

            return {"success": True, "items": items, "total": len(items)}

        except Exception as e:
            return {"success": False, "error": str(e)}

    def batch_import(self, file_paths: List[str]) -> Dict:
        """批量导入文件"""
        results = []
        success_count = 0
        error_count = 0

        for file_path in file_paths:
            result = self.import_file(file_path)
            if result.get("success"):
                success_count += 1
                results.append(result["item"])
            else:
                error_count += 1

        return {
            "total": len(file_paths),
            "success": success_count,
            "errors": error_count,
            "items": results,
        }

    def get_imported_items(self) -> List[Dict]:
        """获取已导入的知识条目"""
        return self.imported_items

    def clear_imported(self):
        """清空已导入列表"""
        self.imported_items = []

    def update_item(self, item_id: str, updates: Dict) -> Dict:
        """更新知识条目"""
        for item in self.imported_items:
            if item.get("id") == item_id:
                item.update(updates)
                return {"success": True, "item": item}
        return {"success": False, "error": "条目不存在"}

    def delete_item(self, item_id: str) -> Dict:
        """删除知识条目"""
        for i, item in enumerate(self.imported_items):
            if item.get("id") == item_id:
                deleted_item = self.imported_items.pop(i)
                return {"success": True, "item": deleted_item}
        return {"success": False, "error": "条目不存在"}

    def add_tags(self, item_id: str, tags: List[str]) -> Dict:
        """为知识条目添加标签"""
        for item in self.imported_items:
            if item.get("id") == item_id:
                existing_tags = item.get("tags", [])
                new_tags = list(set(existing_tags + tags))
                item["tags"] = new_tags
                return {"success": True, "tags": new_tags}
        return {"success": False, "error": "条目不存在"}

    def export_items(self, format: str = "json", filters: Dict = None) -> Dict:
        """导出知识条目"""
        items_to_export = self.imported_items

        if filters:
            items_to_export = [
                item
                for item in items_to_export
                if all(item.get(k) == v for k, v in filters.items())
            ]

        if format == "json":
            return {"success": True, "data": items_to_export, "format": "json"}
        elif format == "csv":
            try:
                import pandas as pd

                df = pd.DataFrame(items_to_export)
                csv_content = df.to_csv(index=False)
                return {"success": True, "data": csv_content, "format": "csv"}
            except Exception as e:
                return {"success": False, "error": str(e)}
        else:
            return {"success": False, "error": "不支持的导出格式"}

    def _read_text_file(self, path: Path) -> str:
        """读取文本文件"""
        try:
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
        except UnicodeDecodeError:
            with open(path, "r", encoding="gbk") as f:
                return f.read()

    def _read_word_file(self, path: Path) -> str:
        """读取Word文件"""
        try:
            from docx import Document

            doc = Document(path)
            text = []
            for para in doc.paragraphs:
                if para.text.strip():
                    text.append(para.text)
            return "\n".join(text)
        except Exception:
            return f"[Word文件: {path.name}]"

    def _read_pdf_file(self, path: Path) -> str:
        """读取PDF文件"""
        try:
            from pypdf import PdfReader

            reader = PdfReader(path)
            text = []
            for page in reader.pages:
                text.append(page.extract_text())
            return "\n".join(text)
        except Exception:
            return f"[PDF文件: {path.name}]"

    def _read_excel_file(self, path: Path) -> str:
        """读取Excel文件"""
        try:
            import pandas as pd

            df = pd.read_excel(path, sheet_name=0)
            return df.to_string()
        except Exception:
            return f"[Excel文件: {path.name}]"

    def _read_powerpoint_file(self, path: Path) -> str:
        """读取PowerPoint文件"""
        try:
            from pptx import Presentation

            prs = Presentation(path)
            text = []
            for slide in prs.slides:
                for shape in slide.shapes:
                    if hasattr(shape, "text"):
                        if shape.text.strip():
                            text.append(shape.text)
            return "\n".join(text)
        except Exception:
            return f"[PowerPoint文件: {path.name}]"

    def _read_image_file(self, path: Path) -> str:
        """读取图片文件并进行OCR文本识别"""
        try:
            import pytesseract

            img = Image.open(path)
            text = pytesseract.image_to_string(img, lang="chi_sim+eng")
            if text.strip():
                return text
            else:
                return f"[图片文件: {path.name}]"
        except ImportError:
            return f"[OCR未安装: {path.name}]"
        except Exception as e:
            return f"[图片文件: {path.name}]"

    def _extract_keywords(self, content: str, max_keywords: int = 10) -> List[str]:
        """提取关键词"""
        stop_words = {
            "的",
            "了",
            "在",
            "是",
            "我",
            "有",
            "和",
            "就",
            "不",
            "人",
            "都",
            "一",
            "一个",
            "上",
            "也",
            "很",
            "到",
            "说",
            "要",
            "去",
            "你",
            "会",
            "着",
            "没有",
            "看",
            "好",
            "自己",
            "这",
        }

        words = re.findall(r"[\u4e00-\u9fa5]{2,}", content)
        word_freq = {}
        for word in words:
            if word not in stop_words:
                word_freq[word] = word_freq.get(word, 0) + 1

        sorted_words = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)
        return [w[0] for w in sorted_words[:max_keywords]]

    def _generate_id(self, content: str) -> str:
        """生成唯一ID"""
        return hashlib.md5(content.encode()).hexdigest()[:12]

    def detect_sensitive_info(self, content: str) -> Dict[str, List[str]]:
        """检测敏感信息"""
        sensitive_info = {}

        for info_type, pattern in self.sensitive_patterns.items():
            matches = re.findall(pattern, content)
            if matches:
                sensitive_info[info_type] = matches

        return sensitive_info

    def mask_sensitive_info(self, content: str) -> str:
        """对敏感信息进行脱敏处理"""
        masked_content = content

        # 手机号脱敏：保留前3位和后4位
        masked_content = re.sub(r"1([3-9]\d{2})\d{4}(\d{4})", r"1\1****\2", masked_content)

        # 身份证号脱敏：保留前6位和后4位
        masked_content = re.sub(
            r"([1-9]\d{5})(18|19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(\d{3})[0-9Xx]",
            r"\1**********\5",
            masked_content,
        )

        # 银行卡号脱敏：保留前4位和后4位
        masked_content = re.sub(r"(\d{4})\d{8,11}(\d{4})", r"\1********\2", masked_content)

        # 邮箱脱敏：保留用户名的前3位和域名
        masked_content = re.sub(
            r"([a-zA-Z0-9._%+-]{3})[a-zA-Z0-9._%+-]*(@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})",
            r"\1***\2",
            masked_content,
        )

        # 地址脱敏：保留省市，其余用*代替
        masked_content = re.sub(
            r"([省市县][^路街道]+)[路街道].+?[号栋楼]", r"\1****", masked_content
        )

        # 姓名脱敏：保留姓氏，其余用*代替
        masked_content = re.sub(r"([\u4e00-\u9fa5])[\u4e00-\u9fa5]{1,3}", r"\1**", masked_content)

        return masked_content

    def ensure_data_security(self, content: str) -> Dict[str, Any]:
        """确保数据安全，返回脱敏后的内容和敏感信息检测结果"""
        # 检测敏感信息
        sensitive_info = self.detect_sensitive_info(content)

        # 对敏感信息进行脱敏
        masked_content = self.mask_sensitive_info(content)

        # 记录日志
        if sensitive_info:
            self.logger.warning(f"检测到敏感信息: {sensitive_info}")

        return {
            "masked_content": masked_content,
            "sensitive_info": sensitive_info,
            "has_sensitive_info": len(sensitive_info) > 0,
        }

    def search_imported(self, keyword: str) -> List[Dict]:
        """搜索已导入的内容"""
        if not keyword:
            return self.imported_items

        keyword_lower = keyword.lower()
        results = []

        for item in self.imported_items:
            if keyword_lower in item.get("title", "").lower():
                results.append(item)
            elif keyword_lower in item.get("content", "").lower():
                results.append(item)
            elif any(keyword_lower in k.lower() for k in item.get("keywords", [])):
                results.append(item)
            elif any(keyword_lower in t.lower() for t in item.get("tags", [])):
                results.append(item)

        return results

    def get_categories(self) -> Dict:
        """获取分类列表"""
        return self.categories

    def get_items_by_category(self, category: str) -> List[Dict]:
        """按分类获取知识条目"""
        return [item for item in self.imported_items if item.get("content_type") == category]
