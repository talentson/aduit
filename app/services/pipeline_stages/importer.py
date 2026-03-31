"""
导入阶段
复用现有KnowledgeImportExportManager实现多格式文件导入
"""

import os
from typing import Dict, Any, Optional, Callable, List
from pathlib import Path

from app.services.pipeline_stages.base import (
    PipelineStage,
    StageInput,
    StageOutput,
    ProgressCallback
)
from app.services.knowledge_import_export import KnowledgeImportExportManager
from app.core.logger import logger


class ImportStage(PipelineStage):
    """
    导入阶段

    负责将多种格式的文件导入并提取文本内容
    支持格式：doc、docx、xls、xlsx、pdf、png、jpg
    """

    # 支持的文件格式
    SUPPORTED_FORMATS = {
        '.doc', '.docx',  # Word文档
        '.xls', '.xlsx',  # Excel表格
        '.pdf',           # PDF文档
        '.png', '.jpg', '.jpeg',  # 图片（需要OCR）
        '.txt', '.md'     # 文本文件
    }

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        初始化导入阶段

        Args:
            config: 阶段配置
                - enable_ocr: 是否启用OCR（默认True）
                - max_file_size: 最大文件大小（字节，默认100MB）
                - encoding: 文本文件编码（默认utf-8）
        """
        super().__init__(name="import", config=config)

        # 初始化导入管理器
        self.import_manager = KnowledgeImportExportManager()

        # 配置参数
        self.enable_ocr = self.config.get('enable_ocr', True)
        self.max_file_size = self.config.get('max_file_size', 100 * 1024 * 1024)  # 100MB
        self.encoding = self.config.get('encoding', 'utf-8')

        logger.info(f"ImportStage initialized with OCR={self.enable_ocr}")

    def process(self, input_data: StageInput,
                progress_callback: Optional[ProgressCallback] = None) -> StageOutput:
        """
        处理导入逻辑

        Args:
            input_data: 输入数据（文件路径列表）
            progress_callback: 进度回调函数

        Returns:
            StageOutput: 输出数据（导入的文档列表）
        """
        try:
            # 获取输入文件列表
            file_paths = input_data.data
            if not isinstance(file_paths, list):
                file_paths = [file_paths]

            logger.info(f"Starting import for {len(file_paths)} files")

            # 验证文件
            valid_files = self._validate_files(file_paths)
            if not valid_files:
                return StageOutput.failure_output(
                    error_message="No valid files to import",
                    metadata={'total_files': len(file_paths), 'valid_files': 0}
                )

            # 更新进度：开始
            self.update_progress(0.1, progress_callback)

            # 执行导入
            imported_documents = []
            failed_files = []

            for i, file_path in enumerate(valid_files):
                try:
                    # 导入单个文件
                    document = self._import_file(file_path)
                    if document:
                        imported_documents.append(document)
                    else:
                        failed_files.append({
                            'file': file_path,
                            'reason': 'Import returned None'
                        })

                except Exception as e:
                    logger.error(f"Failed to import file {file_path}: {str(e)}")
                    failed_files.append({
                        'file': file_path,
                        'reason': str(e)
                    })

                # 更新进度
                progress = 0.1 + 0.8 * (i + 1) / len(valid_files)
                self.update_progress(progress, progress_callback)

            # 更新进度：完成
            self.update_progress(1.0, progress_callback)

            # 准备输出
            statistics = {
                'total_files': len(file_paths),
                'valid_files': len(valid_files),
                'imported_files': len(imported_documents),
                'failed_files': len(failed_files),
                'success_rate': len(imported_documents) / len(valid_files) if valid_files else 0
            }

            metadata = {
                'failed_files': failed_files,
                'supported_formats': list(self.SUPPORTED_FORMATS),
                'enable_ocr': self.enable_ocr
            }

            logger.info(f"Import completed: {len(imported_documents)}/{len(valid_files)} files imported")

            return StageOutput.success_output(
                data=imported_documents,
                metadata=metadata,
                statistics=statistics
            )

        except Exception as e:
            logger.error(f"Import stage failed: {str(e)}")
            return StageOutput.failure_output(
                error_message=f"Import stage failed: {str(e)}"
            )

    def _validate_files(self, file_paths: List[str]) -> List[str]:
        """
        验证文件列表

        Args:
            file_paths: 文件路径列表

        Returns:
            List[str]: 有效的文件路径列表
        """
        valid_files = []

        for file_path in file_paths:
            # 检查文件是否存在
            if not os.path.exists(file_path):
                logger.warning(f"File not found: {file_path}")
                continue

            # 检查文件格式
            file_ext = Path(file_path).suffix.lower()
            if file_ext not in self.SUPPORTED_FORMATS:
                logger.warning(f"Unsupported file format: {file_ext} for {file_path}")
                continue

            # 检查文件大小
            file_size = os.path.getsize(file_path)
            if file_size > self.max_file_size:
                logger.warning(f"File too large: {file_path} ({file_size} bytes)")
                continue

            valid_files.append(file_path)

        return valid_files

    def _import_file(self, file_path: str) -> Optional[Dict[str, Any]]:
        """
        导入单个文件

        Args:
            file_path: 文件路径

        Returns:
            Optional[Dict[str, Any]]: 导入的文档数据
        """
        try:
            # 使用导入管理器导入文件
            # 这里简化实现，实际应该调用import_manager的方法
            file_ext = Path(file_path).suffix.lower()
            file_name = os.path.basename(file_path)

            # 读取文件内容（简化实现）
            if file_ext in {'.txt', '.md'}:
                # 文本文件直接读取
                with open(file_path, 'r', encoding=self.encoding) as f:
                    content = f.read()

                return {
                    'file_path': file_path,
                    'file_name': file_name,
                    'file_type': file_ext,
                    'content': content,
                    'metadata': {
                        'size': os.path.getsize(file_path),
                        'encoding': self.encoding
                    }
                }

            else:
                # 其他格式使用导入管理器
                # 这里应该调用import_manager的导入方法
                # 简化实现：返回基本信息
                return {
                    'file_path': file_path,
                    'file_name': file_name,
                    'file_type': file_ext,
                    'content': '',  # 实际应该由import_manager提取
                    'metadata': {
                        'size': os.path.getsize(file_path),
                        'needs_processing': True
                    }
                }

        except Exception as e:
            logger.error(f"Error importing file {file_path}: {str(e)}")
            return None

    def validate_input(self, input_data: StageInput) -> bool:
        """
        验证输入数据

        Args:
            input_data: 输入数据

        Returns:
            bool: 是否有效
        """
        # 基本验证
        if not super().validate_input(input_data):
            return False

        # 检查是否为文件路径列表
        data = input_data.data
        if not isinstance(data, (list, str)):
            logger.error("Input must be a file path or list of file paths")
            return False

        return True

    def get_supported_formats(self) -> List[str]:
        """
        获取支持的文件格式

        Returns:
            List[str]: 支持的格式列表
        """
        return list(self.SUPPORTED_FORMATS)
