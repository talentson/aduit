"""
WeKnora-style Document Parser
支持 PDF、Word、Excel、Markdown 等格式的文档解析，增强 OCR 能力
"""

import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.logger import logger


class DocumentParser:
    """文档解析器"""
    
    SUPPORTED_FORMATS = [".pdf", ".docx", ".doc", ".md", ".txt", ".html", ".xlsx", ".xls", ".jpg", ".jpeg", ".png", ".bmp", ".tiff"]
    
    def __init__(self, enable_ocr: bool = False):
        self.enable_ocr = enable_ocr
        self.parsers = {
            ".pdf": self._parse_pdf,
            ".docx": self._parse_docx,
            ".doc": self._parse_doc,
            ".md": self._parse_markdown,
            ".txt": self._parse_text,
            ".html": self._parse_html,
            ".xlsx": self._parse_excel,
            ".xls": self._parse_excel,
            ".jpg": self._parse_image,
            ".jpeg": self._parse_image,
            ".png": self._parse_image,
            ".bmp": self._parse_image,
            ".tiff": self._parse_image
        }
    
    def parse(self, file_path: str) -> Dict[str, Any]:
        """解析文档"""
        ext = Path(file_path).suffix.lower()
        
        if ext not in self.parsers:
            return {"error": f"不支持的格式: {ext}"}
        
        try:
            return self.parsers[ext](file_path)
        except Exception as e:
            logger.error(f"解析失败: {file_path}, error: {e}")
            return {"error": str(e), "file_path": file_path}
    
    def _parse_pdf(self, file_path: str) -> Dict[str, Any]:
        """解析 PDF"""
        try:
            import PyPDF2
            
            text_parts = []
            tables = []
            with open(file_path, "rb") as f:
                reader = PyPDF2.PdfReader(f)
                for page_num, page in enumerate(reader.pages):
                    text = page.extract_text()
                    if text:
                        text_parts.append(text)
                    
                    # 尝试提取表格
                    try:
                        if hasattr(page, 'extract_tables'):
                            page_tables = page.extract_tables()
                            for table in page_tables:
                                if table and any(row for row in table):
                                    tables.append({
                                        "page": page_num + 1,
                                        "data": table
                                    })
                    except Exception:
                        pass
            
            full_text = "\n".join(text_parts)
            result = {
                "format": "pdf",
                "title": self._extract_title_from_path(file_path),
                "content": full_text,
                "chunks": self._chunk_text(full_text),
                "metadata": {"pages": len(reader.pages)}
            }
            
            if tables:
                result["tables"] = tables
            
            return result
        except ImportError:
            return self._parse_pdf_fallback(file_path)
        except Exception as e:
            logger.error(f"PDF解析失败: {e}")
            if self.enable_ocr:
                return self._parse_image(file_path)
            return self._parse_pdf_fallback(file_path)
    
    def _parse_pdf_fallback(self, file_path: str) -> Dict[str, Any]:
        """PDF 解析降级方案"""
        return {
            "format": "pdf",
            "title": self._extract_title_from_path(file_path),
            "content": "[PDF解析需要安装 PyPDF2]",
            "chunks": [],
            "error": "请安装 PyPDF2: pip install PyPDF2"
        }
    
    def _parse_docx(self, file_path: str) -> Dict[str, Any]:
        """解析 Word DOCX"""
        try:
            from docx import Document
            
            doc = Document(file_path)
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            tables = []
            
            # 提取表格
            for table_num, table in enumerate(doc.tables):
                table_data = []
                for row in table.rows:
                    row_data = [cell.text.strip() for cell in row.cells]
                    if any(row_data):
                        table_data.append(row_data)
                if table_data:
                    tables.append({
                        "table_num": table_num + 1,
                        "data": table_data
                    })
            
            full_text = "\n".join(paragraphs)
            result = {
                "format": "docx",
                "title": self._extract_title_from_path(file_path),
                "content": full_text,
                "chunks": self._chunk_text(full_text),
                "metadata": {"paragraphs": len(paragraphs)}
            }
            
            if tables:
                result["tables"] = tables
            
            return result
        except ImportError:
            return self._parse_docx_fallback(file_path)
        except Exception as e:
            logger.error(f"DOCX解析失败: {e}")
            return self._parse_docx_fallback(file_path)
    
    def _parse_docx_fallback(self, file_path: str) -> Dict[str, Any]:
        """DOCX 解析降级方案"""
        return {
            "format": "docx",
            "title": self._extract_title_from_path(file_path),
            "content": "[DOCX解析需要安装 python-docx]",
            "chunks": [],
            "error": "请安装 python-docx: pip install python-docx"
        }
    
    def _parse_doc(self, file_path: str) -> Dict[str, Any]:
        """解析旧版 Word DOC"""
        return {
            "format": "doc",
            "title": self._extract_title_from_path(file_path),
            "content": "[DOC格式解析需要安装 pywin32 或转换为DOCX]",
            "chunks": [],
            "error": "请将DOC转换为DOCX格式"
        }
    
    def _parse_excel(self, file_path: str) -> Dict[str, Any]:
        """解析 Excel 文件"""
        try:
            import pandas as pd
            
            tables = []
            content = []
            
            # 读取所有工作表
            xl_file = pd.ExcelFile(file_path)
            for sheet_name in xl_file.sheet_names:
                df = pd.read_excel(file_path, sheet_name=sheet_name)
                
                # 提取表格数据
                table_data = []
                # 添加表头
                table_data.append(list(df.columns))
                # 添加数据行
                for _, row in df.iterrows():
                    row_data = list(row.fillna('').astype(str))
                    if any(row_data):
                        table_data.append(row_data)
                
                if table_data:
                    tables.append({
                        "sheet_name": sheet_name,
                        "data": table_data
                    })
                
                # 提取文本内容
                sheet_text = f"工作表: {sheet_name}\n"
                for _, row in df.iterrows():
                    row_text = " | ".join([str(cell) for cell in row.fillna('') if str(cell).strip()])
                    if row_text:
                        sheet_text += row_text + "\n"
                if sheet_text:
                    content.append(sheet_text)
            
            full_text = "\n".join(content)
            result = {
                "format": "excel",
                "title": self._extract_title_from_path(file_path),
                "content": full_text,
                "chunks": self._chunk_text(full_text),
                "metadata": {"sheets": len(xl_file.sheet_names)}
            }
            
            if tables:
                result["tables"] = tables
            
            return result
        except ImportError:
            return {
                "format": "excel",
                "title": self._extract_title_from_path(file_path),
                "content": "[Excel解析需要安装 pandas 和 openpyxl]",
                "chunks": [],
                "error": "请安装依赖: pip install pandas openpyxl"
            }
        except Exception as e:
            logger.error(f"Excel解析失败: {e}")
            return {
                "format": "excel",
                "title": self._extract_title_from_path(file_path),
                "content": "[Excel解析失败]",
                "chunks": [],
                "error": str(e)
            }
    
    def _parse_image(self, file_path: str) -> Dict[str, Any]:
        """解析图片文件（OCR）"""
        if not self.enable_ocr:
            return {
                "format": "image",
                "title": self._extract_title_from_path(file_path),
                "content": "[OCR功能未启用]",
                "chunks": [],
                "error": "请启用OCR功能"
            }
        
        try:
            import pytesseract
            from PIL import Image
            
            img = Image.open(file_path)
            text = pytesseract.image_to_string(img, lang='chi_sim+eng')
            
            return {
                "format": "image",
                "title": self._extract_title_from_path(file_path),
                "content": text,
                "chunks": self._chunk_text(text),
                "metadata": {"ocr_applied": True}
            }
        except ImportError:
            return {
                "format": "image",
                "title": self._extract_title_from_path(file_path),
                "content": "[OCR解析需要安装 pytesseract 和 PIL]",
                "chunks": [],
                "error": "请安装依赖: pip install pytesseract Pillow"
            }
        except Exception as e:
            logger.error(f"OCR解析失败: {e}")
            return {
                "format": "image",
                "title": self._extract_title_from_path(file_path),
                "content": "[OCR解析失败]",
                "chunks": [],
                "error": str(e)
            }
    
    def _parse_markdown(self, file_path: str) -> Dict[str, Any]:
        """解析 Markdown"""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
            
            title = self._extract_title_from_markdown(content) or self._extract_title_from_path(file_path)
            
            return {
                "format": "markdown",
                "title": title,
                "content": content,
                "chunks": self._chunk_text(content),
                "metadata": {"headings": self._extract_headings(content)}
            }
        except Exception as e:
            logger.error(f"Markdown解析失败: {e}")
            return {
                "format": "markdown",
                "title": self._extract_title_from_path(file_path),
                "content": "[Markdown解析失败]",
                "chunks": [],
                "error": str(e)
            }
    
    def _parse_text(self, file_path: str) -> Dict[str, Any]:
        """解析纯文本"""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
            
            return {
                "format": "text",
                "title": self._extract_title_from_path(file_path),
                "content": content,
                "chunks": self._chunk_text(content),
                "metadata": {}
            }
        except Exception as e:
            logger.error(f"文本解析失败: {e}")
            return {
                "format": "text",
                "title": self._extract_title_from_path(file_path),
                "content": "[文本解析失败]",
                "chunks": [],
                "error": str(e)
            }
    
    def _parse_html(self, file_path: str) -> Dict[str, Any]:
        """解析 HTML"""
        try:
            from bs4 import BeautifulSoup
            
            with open(file_path, "r", encoding="utf-8") as f:
                soup = BeautifulSoup(f.read(), "html.parser")
            
            for script in soup(["script", "style"]):
                script.decompose()
            
            content = soup.get_text(separator="\n")
            
            return {
                "format": "html",
                "title": soup.title.string if soup.title else self._extract_title_from_path(file_path),
                "content": content,
                "chunks": self._chunk_text(content),
                "metadata": {}
            }
        except ImportError:
            return self._parse_text(file_path)
        except Exception as e:
            logger.error(f"HTML解析失败: {e}")
            return self._parse_text(file_path)
    
    def _chunk_text(self, text: str, chunk_size: int = 500, overlap: int = 50) -> List[str]:
        """将文本分块"""
        text = re.sub(r'\s+', ' ', text)
        text = text.strip()
        
        if len(text) <= chunk_size:
            return [text] if text else []
        
        chunks = []
        start = 0
        
        while start < len(text):
            end = start + chunk_size
            
            if end < len(text):
                newline_pos = text.rfind("\n", start, end)
                if newline_pos > start:
                    end = newline_pos
            
            chunk = text[start:end].strip()
            if chunk:
                chunks.append(chunk)
            
            start = end - overlap
        
        return chunks
    
    def _extract_title_from_path(self, file_path: str) -> str:
        """从路径提取标题"""
        basename = Path(file_path).stem
        return basename
    
    def _extract_title_from_markdown(self, content: str) -> Optional[str]:
        """从 Markdown 提取标题"""
        match = re.search(r'^#\s+(.+)$', content, re.MULTILINE)
        if match:
            return match.group(1).strip()
        return None
    
    def _extract_headings(self, content: str) -> List[str]:
        """提取 Markdown 标题"""
        headings = re.findall(r'^(#{1,6})\s+(.+)$', content, re.MULTILINE)
        return [h[1].strip() for h in headings]
    
    def parse_directory(self, directory: str, max_workers: int = 4) -> List[Dict[str, Any]]:
        """批量解析目录下的文档（并行）"""
        import concurrent.futures
        results = []
        file_paths = []
        
        # 先收集所有文件路径
        for root, dirs, files in os.walk(directory):
            for file in files:
                ext = Path(file).suffix.lower()
                if ext in self.SUPPORTED_FORMATS:
                    file_paths.append(os.path.join(root, file))
        
        # 并行处理
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_file = {executor.submit(self.parse, file_path): file_path for file_path in file_paths}
            
            for future in concurrent.futures.as_completed(future_to_file):
                file_path = future_to_file[future]
                try:
                    result = future.result()
                    result["file_path"] = file_path
                    results.append(result)
                except Exception as e:
                    logger.error(f"解析文件 {file_path} 失败: {str(e)}")
                    results.append({"error": str(e), "file_path": file_path})
        
        return results
    
    def parse_files(self, file_paths: List[str], max_workers: int = 4) -> Dict[str, Any]:
        """批量解析文件列表（并行）"""
        import concurrent.futures
        results = {
            "documents": [],
            "tables": [],
            "errors": []
        }
        
        # 并行处理
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_file = {executor.submit(self.parse, file_path): file_path for file_path in file_paths}
            
            for future in concurrent.futures.as_completed(future_to_file):
                file_path = future_to_file[future]
                try:
                    result = future.result()
                    result["file_path"] = file_path
                    
                    if "error" in result:
                        results["errors"].append(result)
                    else:
                        results["documents"].append(result)
                        if "tables" in result:
                            results["tables"].extend(result["tables"])
                except Exception as e:
                    logger.error(f"解析文件 {file_path} 失败: {str(e)}")
                    results["errors"].append({"error": str(e), "file_path": file_path})
        
        return results
    
    def parse_large_document(self, file_path: str, chunk_size: int = 100000) -> Dict[str, Any]:
        """解析大文档（分块处理）"""
        ext = Path(file_path).suffix.lower()
        
        if ext == ".txt":
            return self._parse_large_text(file_path, chunk_size)
        elif ext == ".pdf":
            return self._parse_pdf(file_path)  # PDF解析已经是分页处理
        elif ext in [".docx", ".doc"]:
            return self._parse_docx(file_path)  # Word解析已经是分段处理
        else:
            return self.parse(file_path)
    
    def _parse_large_text(self, file_path: str, chunk_size: int) -> Dict[str, Any]:
        """解析大文本文件"""
        try:
            chunks = []
            total_size = os.path.getsize(file_path)
            processed_size = 0
            
            with open(file_path, "r", encoding="utf-8") as f:
                while processed_size < total_size:
                    chunk = f.read(chunk_size)
                    if not chunk:
                        break
                    chunks.append(chunk)
                    processed_size += len(chunk)
            
            full_text = "".join(chunks)
            return {
                "format": "text",
                "title": self._extract_title_from_path(file_path),
                "content": full_text,
                "chunks": self._chunk_text(full_text),
                "metadata": {
                    "size": total_size,
                    "chunk_count": len(chunks)
                }
            }
        except Exception as e:
            logger.error(f"解析大文本文件失败: {e}")
            return {
                "format": "text",
                "title": self._extract_title_from_path(file_path),
                "content": "[解析失败]",
                "chunks": [],
                "error": str(e)
            }


def create_parser(enable_ocr: bool = False) -> DocumentParser:
    """创建文档解析器"""
    return DocumentParser(enable_ocr=enable_ocr)


document_parser = DocumentParser()
