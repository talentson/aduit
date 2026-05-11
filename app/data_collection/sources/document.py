from app.core.logger import logger
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.services.legacy_audit import OCRProcessor, OptimizedDocumentParser

# logger migrated to app.core.logger
class DocumentDataCollector:
    """文档数据采集器"""

    def __init__(self):
        self.parser = OptimizedDocumentParser(enable_ocr=True)
        self.ocr_processor = OCRProcessor()

    def collect(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """采集文档数据"""
        try:
            file_paths = config.get("file_paths", [])
            enable_ocr = config.get("enable_ocr", True)
            max_workers = config.get("max_workers", 8)

            if not file_paths:
                raise ValueError("缺少file_paths参数")

            # 确保file_paths是列表
            if isinstance(file_paths, str):
                file_paths = [file_paths]

            # 验证文件是否存在
            valid_files = []
            invalid_files = []

            for file_path in file_paths:
                if os.path.exists(file_path):
                    valid_files.append(file_path)
                else:
                    invalid_files.append(file_path)

            if not valid_files:
                raise ValueError(f"所有文件路径都不存在: {invalid_files}")

            if invalid_files:
                logger.warning(f"以下文件不存在: {invalid_files}")

            logger.info(f"开始处理{len(valid_files)}个文档")
            start_time = datetime.now()

            # 解析文档
            parsed_data = self.parser.parse_files(valid_files)

            # 如果启用OCR，处理图片和PDF
            if enable_ocr and self.ocr_processor.is_available():
                logger.info("启用OCR处理")
                # OCR处理已在parse_files中完成

            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()

            logger.info(f"文档数据采集完成，处理了{len(valid_files)}个文件，耗时: {duration:.2f}秒")

            return {
                "success": True,
                "file_paths": valid_files,
                "invalid_files": invalid_files,
                "parsed_data": parsed_data,
                "duration": duration,
                "timestamp": end_time.isoformat(),
                "ocr_available": self.ocr_processor.is_available(),
            }

        except Exception as e:
            logger.error(f"文档数据采集失败: {str(e)}")
            return {"success": False, "error": str(e), "timestamp": datetime.now().isoformat()}

    def process_single_document(self, file_path: str, enable_ocr: bool = True) -> Dict[str, Any]:
        """处理单个文档"""
        return self.collect({"file_paths": [file_path], "enable_ocr": enable_ocr})

    def batch_process_documents(
        self, file_paths: List[str], enable_ocr: bool = True, max_workers: int = 8
    ) -> Dict[str, Any]:
        """批量处理文档"""
        return self.collect(
            {"file_paths": file_paths, "enable_ocr": enable_ocr, "max_workers": max_workers}
        )

    def extract_financial_info(self, file_path: str) -> Dict[str, Any]:
        """提取财务文档信息"""
        try:
            if not os.path.exists(file_path):
                raise ValueError(f"文件不存在: {file_path}")

            # 处理文档
            result = self.ocr_processor.process_document(file_path)

            if result.get("success"):
                # 提取财务信息
                if result.get("text"):
                    financial_info = self.ocr_processor.extract_financial_info(result["text"])
                    result["financial_info"] = financial_info

            return {"success": True, "file_path": file_path, "result": result}

        except Exception as e:
            logger.error(f"提取财务信息失败: {str(e)}")
            return {"success": False, "error": str(e)}

    def get_supported_formats(self) -> Dict[str, List[str]]:
        """获取支持的文件格式"""
        return {
            "document_formats": [".xlsx", ".xls", ".docx", ".doc", ".pdf", ".txt", ".md", ".csv"],
            "image_formats": [".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".gif", ".webp"],
        }

    def check_ocr_availability(self) -> Dict[str, Any]:
        """检查OCR功能可用性"""
        return {
            "ocr_available": self.ocr_processor.is_available(),
            "tesseract_available": hasattr(self.ocr_processor, "_tesseract_available")
            and self.ocr_processor._tesseract_available,
            "pdf_available": hasattr(self.ocr_processor, "_pdf_available")
            and self.ocr_processor._pdf_available,
        }


class DataLoader:
    """数据加载器"""

    def __init__(self, config_path: str):
        """初始化数据加载器"""
        self.config_path = config_path
        self.collector = DocumentDataCollector()

    def get_dataset_splits(self) -> Dict[str, List[Dict]]:
        """获取数据集拆分"""
        # 这里返回模拟数据，实际项目中应该从文件或数据库加载
        return {
            "train": [
                {"text": "虚列支出套取资金", "label": "财务违规"},
                {"text": "截留隐瞒收入", "label": "财务违规"},
                {"text": "超预算支出", "label": "预算管理"},
                {"text": "资产账实不符", "label": "资产管理"},
                {"text": "规避招标", "label": "采购违规"},
            ],
            "validation": [
                {"text": "围标串标", "label": "采购违规"},
                {"text": "违规发放津补贴", "label": "违反八项规定"},
            ],
            "test": [
                {"text": "公款旅游", "label": "违反八项规定"},
                {"text": "白条入账", "label": "财务管理"},
            ],
        }
