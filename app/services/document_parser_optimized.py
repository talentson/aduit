import os
import asyncio
import concurrent.futures
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
import hashlib
import threading
import functools
import time

class CacheManager:
    """缓存管理器 - 提升重复文件处理效率"""
    
    def __init__(self, max_size: int = 100):
        self._cache = {}
        self._max_size = max_size
        self._lock = threading.Lock()
    
    def _get_file_hash(self, file_path: str) -> str:
        """计算文件哈希值"""
        hasher = hashlib.md5()
        with open(file_path, 'rb') as f:
            for chunk in iter(lambda: f.read(8192), b''):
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
    """OCR处理器 - 支持图片文字识别"""
    
    def __init__(self):
        self._tesseract_available = False
        self._pytesseract = None
        self._check_ocr_availability()
    
    def _check_ocr_availability(self):
        """检查OCR库是否可用"""
        try:
            import pytesseract
            self._pytesseract = pytesseract
            self._tesseract_available = True
        except ImportError:
            self._tesseract_available = False
            print("警告: pytesseract未安装，OCR功能不可用")
    
    def is_available(self) -> bool:
        """检查OCR是否可用"""
        return self._tesseract_available
    
    def process_image(self, image_path: str, lang: str = 'chi_sim+eng') -> Dict[str, Any]:
        """处理图片，提取文字"""
        if not self._tesseract_available:
            return {
                "success": False,
                "error": "OCR功能不可用，请安装pytesseract和Tesseract-OCR",
                "text": ""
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
                "image_path": image_path
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "text": ""
            }
    
    def _preprocess_image(self, img) -> 'Image':
        """图片预处理 - 提升OCR识别率"""
        from PIL import Image, ImageEnhance, ImageFilter
        
        if img.mode != 'L':
            img = img.convert('L')
        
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
                    results.append({
                        "success": False,
                        "error": str(e),
                        "image_path": path,
                        "text": ""
                    })
        
        return results


class OptimizedDocumentParser:
    """优化版文档解析器 - 支持多种格式和OCR"""
    
    IMAGE_FORMATS = ['.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif', '.gif', '.webp']
    DOCUMENT_FORMATS = ['.xlsx', '.xls', '.docx', '.doc', '.pdf', '.txt', '.md', '.csv']
    
    def __init__(self, enable_ocr: bool = True, max_workers: int = 4):
        self.supported_formats = self.DOCUMENT_FORMATS + self.IMAGE_FORMATS
        self.cache = CacheManager()
        self.ocr_processor = OCRProcessor() if enable_ocr else None
        self.max_workers = max_workers
        self._progress_callback = None
    
    def set_progress_callback(self, callback):
        """设置进度回调函数"""
        self._progress_callback = callback
    
    def _report_progress(self, current: int, total: int, message: str = ""):
        """报告处理进度"""
        if self._progress_callback:
            self._progress_callback({
                "current": current,
                "total": total,
                "percent": round(current / total * 100, 1) if total > 0 else 0,
                "message": message
            })
    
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
                "cache_hits": 0
            }
        }
        
        valid_files = [f for f in file_paths if Path(f).suffix.lower() in self.supported_formats]
        total_files = len(valid_files)
        
        document_files = []
        image_files = []
        
        for file_path in valid_files:
            ext = Path(file_path).suffix.lower()
            if ext in self.IMAGE_FORMATS:
                image_files.append(file_path)
            else:
                document_files.append(file_path)
        
        # 并行处理文档文件
        if document_files:
            self._report_progress(0, total_files, "并行处理文档...")
            
            def process_document(file_path):
                cached = self.cache.get(file_path)
                if cached:
                    return (file_path, cached, True)
                try:
                    data = self._parse_document(file_path)
                    self.cache.set(file_path, data)
                    return (file_path, data, False)
                except Exception as e:
                    return (file_path, str(e), None)
            
            with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as executor:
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
                        parsed_data["errors"].append({
                            "file": file_path,
                            "error": result
                        })
                        parsed_data["stats"]["failed_files"] += 1
        
        if image_files and self.ocr_processor and self.ocr_processor.is_available():
            self._report_progress(len(document_files), total_files, "处理图片OCR...")
            
            ocr_results = self.ocr_processor.batch_process_images(
                image_files, 
                max_workers=self.max_workers
            )
            
            for result in ocr_results:
                if result.get("success"):
                    parsed_data["ocr_results"].append(result)
                    parsed_data["texts"].append({
                        "file_path": result["image_path"],
                        "text": result["text"],
                        "source": "ocr"
                    })
                    parsed_data["stats"]["processed_files"] += 1
                else:
                    parsed_data["errors"].append({
                        "file": result["image_path"],
                        "error": result.get("error", "OCR处理失败")
                    })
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
        
        if ext in ['.xlsx', '.xls']:
            return self._parse_excel(file_path)
        elif ext in ['.docx', '.doc']:
            return self._parse_word(file_path)
        elif ext == '.pdf':
            return self._parse_pdf(file_path)
        elif ext in ['.txt', '.md']:
            return self._parse_text(file_path)
        elif ext == '.csv':
            return self._parse_csv(file_path)
        else:
            return {"texts": [{"file_path": file_path, "text": ""}]}
    
    def _parse_excel(self, file_path: str) -> Dict[str, Any]:
        """解析Excel文件（优化版）"""
        result = {"tables": [], "financial_data": {}}
        
        try:
            import pandas as pd
            
            xls = pd.ExcelFile(file_path)
            
            for sheet_name in xls.sheet_names:
                # 对于大Excel文件，使用chunksize进行分块读取
                chunks = pd.read_excel(xls, sheet_name=sheet_name, chunksize=1000)
                
                all_records = []
                chunk_count = 0
                
                for chunk in chunks:
                    chunk_records = chunk.to_dict(orient="records")
                    all_records.extend(chunk_records[:1000])  # 限制每个sheet最多1000条记录
                    chunk_count += 1
                    
                    # 只处理前10个chunk，避免内存溢出
                    if chunk_count >= 10:
                        break
                
                # 计算财务数据
                # 重新读取文件，但只计算数值列的统计信息
                df = pd.read_excel(xls, sheet_name=sheet_name, nrows=10000)  # 限制读取行数
                numeric_cols = df.select_dtypes(include=['number']).columns
                
                for col in numeric_cols:
                    result["financial_data"][f"{sheet_name}_{col}"] = {
                        "sum": float(df[col].sum()),
                        "mean": float(df[col].mean()),
                        "count": int(df[col].count())
                    }
                
                result["tables"].append({
                    "sheet_name": sheet_name,
                    "data": all_records,
                    "columns": list(df.columns),
                    "row_count": len(df),
                    "col_count": len(df.columns)
                })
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
            
            result["documents"].append({
                "file_path": file_path,
                "text": "\n".join(text_content),
                "paragraph_count": len(text_content)
            })
            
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
            from pypdf import PdfReader
            reader = PdfReader(file_path)
            
            text_content = []
            all_text = []
            max_pages = 100  # 限制处理的最大页数
            processed_pages = 0
            
            for page_num, page in enumerate(reader.pages):
                if processed_pages >= max_pages:
                    break
                
                try:
                    text = page.extract_text()
                    if text:
                        # 限制每页文本长度
                        page_text = text[:50000]  # 限制每页最多50000字符
                        text_content.append({
                            "page": page_num + 1,
                            "text": page_text
                        })
                        all_text.append(page_text)
                        processed_pages += 1
                except Exception as page_error:
                    # 跳过处理失败的页面
                    continue
            
            result["texts"].append({
                "file_path": file_path,
                "pages": text_content,
                "page_count": len(reader.pages),
                "processed_pages": processed_pages,
                "text": "\n".join(all_text)
            })
            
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
                with open(file_path, 'r', encoding=encoding) as f:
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
                read_file_with_encoding('utf-8')
            except UnicodeDecodeError:
                # 重置变量
                read_chars = 0
                content_lines = []
                line_count = 0
                read_file_with_encoding('gbk')
            
            content = ''.join(content_lines)
            
            result["texts"].append({
                "file_path": file_path,
                "text": content,
                "line_count": line_count,
                "truncated": read_chars >= max_chars
            })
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
            
            result["tables"].append({
                "data": all_records,
                "columns": columns or [],
                "row_count": total_rows
            })
            
            # 生成文本摘要
            text_summary = f"CSV文件: {file_path}\n"
            text_summary += f"列数: {len(columns or [])}\n"
            text_summary += f"行数: {total_rows}\n"
            if columns:
                text_summary += f"列名: {', '.join(columns[:10])}{'...' if len(columns) > 10 else ''}\n"
            
            result["texts"].append({
                "file_path": file_path,
                "text": text_summary
            })
            
        except Exception as e:
            result["error"] = str(e)
        
        return result
    
    def clear_cache(self):
        """清空缓存"""
        self.cache.clear()


def create_parser(enable_ocr: bool = True) -> OptimizedDocumentParser:
    """创建文档解析器实例"""
    return OptimizedDocumentParser(enable_ocr=enable_ocr)
