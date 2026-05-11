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


class CacheManager:
    """缓存管理器 - 提升重复文件处理效率"""

    def __init__(self, max_size: int = 100, max_memory_mb: int = 500):
        self._cache = {}
        self._max_size = max_size
        self._max_memory_mb = max_memory_mb * 1024 * 1024  # 转换为字节
        self._lock = threading.Lock()
        self._memory_usage = 0
        self._access_times = {}  # 记录访问时间，用于LRU缓存

    def _get_file_hash(self, file_path: str) -> str:
        """计算文件哈希值"""
        hasher = hashlib.md5()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                hasher.update(chunk)
        return hasher.hexdigest()

    def _estimate_data_size(self, data: Dict) -> int:
        """估算数据大小（字节）"""
        import sys

        return sys.getsizeof(data) + sum(
            sys.getsizeof(v) for v in data.values() if isinstance(v, (dict, list, str))
        )

    def get(self, file_path: str) -> Optional[Dict]:
        """获取缓存"""
        with self._lock:
            file_hash = self._get_file_hash(file_path)
            if file_hash in self._cache:
                # 更新访问时间
                self._access_times[file_hash] = time.time()
                return self._cache[file_hash]
            return None

    def set(self, file_path: str, data: Dict):
        """设置缓存"""
        with self._lock:
            file_hash = self._get_file_hash(file_path)
            data_size = self._estimate_data_size(data)

            # 检查内存使用
            while (
                len(self._cache) >= self._max_size
                or self._memory_usage + data_size > self._max_memory_mb
            ):
                # 使用LRU策略删除最久未使用的缓存
                if not self._access_times:
                    break
                lru_key = min(self._access_times, key=self._access_times.get)
                if lru_key in self._cache:
                    old_data_size = self._estimate_data_size(self._cache[lru_key])
                    self._memory_usage -= old_data_size
                    del self._cache[lru_key]
                    del self._access_times[lru_key]

            # 添加新缓存
            self._cache[file_hash] = data
            self._memory_usage += data_size
            self._access_times[file_hash] = time.time()

    def clear(self):
        """清空缓存"""
        with self._lock:
            self._cache.clear()
            self._access_times.clear()
            self._memory_usage = 0

    def get_stats(self) -> Dict:
        """获取缓存统计信息"""
        with self._lock:
            return {
                "cache_size": len(self._cache),
                "memory_usage_mb": round(self._memory_usage / (1024 * 1024), 2),
                "max_memory_mb": self._max_memory_mb / (1024 * 1024),
                "access_times_count": len(self._access_times),
            }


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
            logger.info("警告: pytesseract未安装，OCR功能不可用")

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


class OptimizedDocumentParser:
    """优化版文档解析器 - 支持多种格式和OCR"""

    IMAGE_FORMATS = [".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".gif", ".webp"]
    DOCUMENT_FORMATS = [".xlsx", ".xls", ".docx", ".doc", ".pdf", ".txt", ".md", ".csv"]

    def __init__(self, enable_ocr: bool = True, max_workers: int = None):
        import multiprocessing
        import os

        self.supported_formats = self.DOCUMENT_FORMATS + self.IMAGE_FORMATS
        # 增加缓存大小，使用内存限制
        self.cache = CacheManager(max_size=500, max_memory_mb=1000)
        self.ocr_processor = OCRProcessor() if enable_ocr else None
        # 自动检测CPU核心数，设置合理的线程数
        self.max_workers = max_workers or min(multiprocessing.cpu_count() * 2, 16)
        self._progress_callback = None
        # 动态内存阈值，根据系统内存自动调整
        self._detect_system_memory()
        self._thread_pools = {}

    def _detect_system_memory(self):
        """检测系统内存并设置合理的内存阈值"""
        import psutil

        total_memory = psutil.virtual_memory().total
        # 使用系统内存的30%作为阈值
        self.memory_threshold = int(total_memory * 0.3)
        print(
            f"系统内存: {round(total_memory / (1024*1024*1024), 2)}GB, 内存阈值: {round(self.memory_threshold / (1024*1024), 2)}MB"
        )

    def _get_thread_pool(self, pool_name: str, max_workers: int = None):
        """获取或创建线程池"""
        if pool_name not in self._thread_pools:
            workers = max_workers or self.max_workers
            self._thread_pools[pool_name] = concurrent.futures.ThreadPoolExecutor(
                max_workers=workers
            )
        return self._thread_pools[pool_name]

    def _shutdown_thread_pools(self):
        """关闭所有线程池"""
        for pool in self._thread_pools.values():
            pool.shutdown(wait=False)
        self._thread_pools.clear()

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
                "batch_processing": False,
                "thread_pool_size": 0,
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

        if total_files == 0:
            parsed_data["stats"]["processing_time"] = round(time.time() - start_time, 2)
            return parsed_data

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
                    # 缓存所有文件的结果，但根据文件大小调整缓存策略
                    file_size = os.path.getsize(file_path)
                    if file_size < 50 * 1024 * 1024:  # 50MB以下
                        self.cache.set(file_path, data)
                    return (file_path, data, False)
                except Exception as e:
                    return (file_path, str(e), None)

            # 批量处理，每批处理10个文件
            batch_size = 10
            total_batches = (len(document_files) + batch_size - 1) // batch_size

            for batch_idx in range(total_batches):
                start_idx = batch_idx * batch_size
                end_idx = min(start_idx + batch_size, len(document_files))
                batch_files = document_files[start_idx:end_idx]

                # 根据批次大小动态调整线程数
                actual_workers = min(self.max_workers, len(batch_files))
                parsed_data["stats"]["thread_pool_size"] = actual_workers

                with concurrent.futures.ThreadPoolExecutor(max_workers=actual_workers) as executor:
                    futures = {
                        executor.submit(process_document, path): path for path in batch_files
                    }

                    for i, future in enumerate(concurrent.futures.as_completed(futures)):
                        global_idx = start_idx + i
                        self._report_progress(
                            global_idx, total_files, f"处理文档: {Path(futures[future]).name}"
                        )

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

        # 批量处理图片文件
        if image_files and self.ocr_processor and self.ocr_processor.is_available():
            self._report_progress(len(document_files), total_files, "处理图片OCR...")

            # 批量处理，每批处理5个图片
            batch_size = 5
            total_batches = (len(image_files) + batch_size - 1) // batch_size

            for batch_idx in range(total_batches):
                start_idx = batch_idx * batch_size
                end_idx = min(start_idx + batch_size, len(image_files))
                batch_files = image_files[start_idx:end_idx]

                ocr_results = self.ocr_processor.batch_process_images(
                    batch_files, max_workers=min(self.max_workers, len(batch_files))
                )

                for result in ocr_results:
                    if result.get("success"):
                        parsed_data["ocr_results"].append(result)
                        parsed_data["texts"].append(
                            {
                                "file_path": result["image_path"],
                                "text": result["text"],
                                "source": "ocr",
                            }
                        )
                        parsed_data["stats"]["processed_files"] += 1
                    else:
                        parsed_data["errors"].append(
                            {
                                "file": result["image_path"],
                                "error": result.get("error", "OCR处理失败"),
                            }
                        )
                        parsed_data["stats"]["failed_files"] += 1

        # 获取缓存统计信息
        cache_stats = self.cache.get_stats()
        parsed_data["stats"].update(
            {
                "cache_size": cache_stats["cache_size"],
                "cache_memory_usage_mb": cache_stats["memory_usage_mb"],
                "batch_processing": True,
            }
        )

        parsed_data["stats"]["processing_time"] = round(time.time() - start_time, 2)
        parsed_data["stats"]["memory_usage"] = round(get_memory_usage() / (1024 * 1024), 2)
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

            # 提取所有文本内容，包括表格中的文本
            all_text = "\n".join(text_content)
            
            # 处理表格，提取表格中的文本
            table_texts = []
            tables = []
            for table_idx, table in enumerate(doc.tables):
                table_data = []
                table_text = []
                for row in table.rows:
                    row_data = []
                    row_text = []
                    for cell in row.cells:
                        cell_text = cell.text.strip()
                        row_data.append(cell_text)
                        if cell_text:
                            row_text.append(cell_text)
                    table_data.append(row_data)
                    if row_text:
                        table_texts.append(" ".join(row_text))
                
                # 以字典格式存储表格数据
                tables.append({
                    "table_index": table_idx,
                    "data": table_data,
                    "row_count": len(table_data),
                    "col_count": len(table_data[0]) if table_data else 0
                })

            # 将表格文本添加到总文本中
            if table_texts:
                all_text += "\n" + "\n".join(table_texts)

            result["documents"].append(
                {
                    "file_path": file_path,
                    "text": all_text,
                    "paragraph_count": len(text_content),
                    "table_count": len(tables)
                }
            )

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


def create_parser(enable_ocr: bool = True) -> OptimizedDocumentParser:
    """创建文档解析器实例"""
    return OptimizedDocumentParser(enable_ocr=enable_ocr)
