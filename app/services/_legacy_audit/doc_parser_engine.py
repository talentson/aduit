import concurrent.futures
import os
import time
from pathlib import Path
from typing import Any, Dict, List

from app.services._legacy_audit.doc_parser import CacheManager, OCRProcessor
from app.services._legacy_audit.doc_format_parser import parse_excel, parse_word, parse_pdf, parse_text, parse_csv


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
        self.memory_threshold = 800 * 1024 * 1024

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

        import psutil

        def get_memory_usage():
            process = psutil.Process(os.getpid())
            return process.memory_info().rss

        valid_files = [f for f in file_paths if Path(f).suffix.lower() in self.supported_formats]
        total_files = len(valid_files)

        file_info = []
        for file_path in valid_files:
            try:
                file_size = os.path.getsize(file_path)
                file_info.append((file_path, file_size))
            except OSError:
                file_info.append((file_path, 0))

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

        if document_files:
            self._report_progress(0, total_files, "并行处理文档...")

            def process_document(file_path):
                current_memory = get_memory_usage()
                if current_memory > self.memory_threshold:
                    self.cache.clear()

                cached = self.cache.get(file_path)
                if cached:
                    return (file_path, cached, True)
                try:
                    data = self._parse_document(file_path)
                    file_size = os.path.getsize(file_path)
                    if file_size < 10 * 1024 * 1024:
                        self.cache.set(file_path, data)
                    return (file_path, data, False)
                except Exception as e:
                    return (file_path, str(e), None)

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
            return parse_excel(file_path)
        elif ext in [".docx", ".doc"]:
            return parse_word(file_path)
        elif ext == ".pdf":
            return parse_pdf(file_path)
        elif ext in [".txt", ".md"]:
            return parse_text(file_path)
        elif ext == ".csv":
            return parse_csv(file_path)
        else:
            return {"texts": [{"file_path": file_path, "text": ""}]}

    def clear_cache(self):
        """清空缓存"""
        self.cache.clear()
