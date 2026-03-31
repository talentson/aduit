"""
清洗阶段
实现文本清洗、表格清洗和元数据提取
"""

import re
from typing import Dict, Any, Optional, Callable, List
from datetime import datetime

from app.services.pipeline_stages.base import (
    PipelineStage,
    StageInput,
    StageOutput,
    ProgressCallback
)
from app.core.logger import logger


class TextCleanerStage(PipelineStage):
    """
    文本清洗阶段

    负责清洗文本内容：
    - 规范化空白字符
    - 移除控制字符
    - 修复编码问题
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        初始化文本清洗阶段

        Args:
            config: 阶段配置
                - normalize_whitespace: 是否规范化空白字符（默认True）
                - remove_control_chars: 是否移除控制字符（默认True）
                - fix_encoding: 是否修复编码问题（默认True）
        """
        super().__init__(name="text_cleaner", config=config)

        self.normalize_whitespace = self.config.get('normalize_whitespace', True)
        self.remove_control_chars = self.config.get('remove_control_chars', True)
        self.fix_encoding = self.config.get('fix_encoding', True)

        logger.info(f"TextCleanerStage initialized")

    def process(self, input_data: StageInput,
                progress_callback: Optional[ProgressCallback] = None) -> StageOutput:
        """
        处理文本清洗

        Args:
            input_data: 输入数据（文档列表）
            progress_callback: 进度回调函数

        Returns:
            StageOutput: 输出数据（清洗后的文档列表）
        """
        try:
            documents = input_data.data
            if not isinstance(documents, list):
                documents = [documents]

            logger.info(f"Starting text cleaning for {len(documents)} documents")

            # 更新进度：开始
            self.update_progress(0.1, progress_callback)

            cleaned_documents = []
            total_chars_before = 0
            total_chars_after = 0

            for i, doc in enumerate(documents):
                # 清洗文本
                original_text = doc.get('content', '')
                total_chars_before += len(original_text)

                cleaned_text = self._clean_text(original_text)
                total_chars_after += len(cleaned_text)

                # 更新文档
                cleaned_doc = doc.copy()
                cleaned_doc['content'] = cleaned_text
                cleaned_doc['metadata']['cleaned'] = True
                cleaned_doc['metadata']['original_length'] = len(original_text)
                cleaned_doc['metadata']['cleaned_length'] = len(cleaned_text)

                cleaned_documents.append(cleaned_doc)

                # 更新进度
                progress = 0.1 + 0.8 * (i + 1) / len(documents)
                self.update_progress(progress, progress_callback)

            # 更新进度：完成
            self.update_progress(1.0, progress_callback)

            # 统计信息
            statistics = {
                'total_documents': len(documents),
                'total_chars_before': total_chars_before,
                'total_chars_after': total_chars_after,
                'chars_removed': total_chars_before - total_chars_after,
                'compression_ratio': total_chars_after / total_chars_before if total_chars_before > 0 else 0
            }

            logger.info(f"Text cleaning completed: {len(cleaned_documents)} documents cleaned")

            return StageOutput.success_output(
                data=cleaned_documents,
                statistics=statistics
            )

        except Exception as e:
            logger.error(f"Text cleaning failed: {str(e)}")
            return StageOutput.failure_output(
                error_message=f"Text cleaning failed: {str(e)}"
            )

    def _clean_text(self, text: str) -> str:
        """
        清洗文本

        Args:
            text: 原始文本

        Returns:
            str: 清洗后的文本
        """
        if not text:
            return text

        # 移除控制字符
        if self.remove_control_chars:
            # 移除ASCII控制字符（保留换行符、制表符）
            text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)

        # 规范化空白字符
        if self.normalize_whitespace:
            # 将多个连续空格替换为单个空格
            text = re.sub(r' +', ' ', text)
            # 将多个连续换行符替换为两个换行符
            text = re.sub(r'\n{3,}', '\n\n', text)
            # 移除行首行尾的空白字符
            lines = text.split('\n')
            lines = [line.strip() for line in lines]
            text = '\n'.join(lines)

        # 修复编码问题
        if self.fix_encoding:
            # 修复常见的编码错误
            text = text.replace('â€"', '—')  # 破折号
            text = text.replace('â€"', '"')  # 左双引号
            text = text.replace('â€"', '"')  # 右双引号
            text = text.replace('â€˜', ''')  # 左单引号
            text = text.replace('â€™', ''')  # 右单引号

        return text.strip()


class TableCleanerStage(PipelineStage):
    """
    表格清洗阶段

    负责清洗表格数据：
    - 规范化列名
    - 移除空行列
    - 类型推断
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        初始化表格清洗阶段

        Args:
            config: 阶段配置
                - normalize_column_names: 是否规范化列名（默认True）
                - remove_empty_rows: 是否移除空行（默认True）
                - infer_types: 是否推断类型（默认True）
        """
        super().__init__(name="table_cleaner", config=config)

        self.normalize_column_names = self.config.get('normalize_column_names', True)
        self.remove_empty_rows = self.config.get('remove_empty_rows', True)
        self.infer_types = self.config.get('infer_types', True)

        logger.info(f"TableCleanerStage initialized")

    def process(self, input_data: StageInput,
                progress_callback: Optional[ProgressCallback] = None) -> StageOutput:
        """
        处理表格清洗

        Args:
            input_data: 输入数据（文档列表）
            progress_callback: 进度回调函数

        Returns:
            StageOutput: 输出数据（清洗后的文档列表）
        """
        try:
            documents = input_data.data
            if not isinstance(documents, list):
                documents = [documents]

            logger.info(f"Starting table cleaning for {len(documents)} documents")

            # 更新进度：开始
            self.update_progress(0.1, progress_callback)

            cleaned_documents = []
            tables_processed = 0
            rows_removed = 0

            for i, doc in enumerate(documents):
                # 清洗表格
                tables = doc.get('tables', [])
                if tables:
                    cleaned_tables = []
                    for table in tables:
                        cleaned_table, removed_rows = self._clean_table(table)
                        cleaned_tables.append(cleaned_table)
                        rows_removed += removed_rows
                        tables_processed += 1

                    cleaned_doc = doc.copy()
                    cleaned_doc['tables'] = cleaned_tables
                    cleaned_doc['metadata']['tables_cleaned'] = True
                    cleaned_documents.append(cleaned_doc)
                else:
                    cleaned_documents.append(doc)

                # 更新进度
                progress = 0.1 + 0.8 * (i + 1) / len(documents)
                self.update_progress(progress, progress_callback)

            # 更新进度：完成
            self.update_progress(1.0, progress_callback)

            # 统计信息
            statistics = {
                'total_documents': len(documents),
                'tables_processed': tables_processed,
                'rows_removed': rows_removed
            }

            logger.info(f"Table cleaning completed: {tables_processed} tables cleaned")

            return StageOutput.success_output(
                data=cleaned_documents,
                statistics=statistics
            )

        except Exception as e:
            logger.error(f"Table cleaning failed: {str(e)}")
            return StageOutput.failure_output(
                error_message=f"Table cleaning failed: {str(e)}"
            )

    def _clean_table(self, table: Dict[str, Any]) -> tuple:
        """
        清洗表格

        Args:
            table: 表格数据

        Returns:
            tuple: (清洗后的表格, 移除的行数)
        """
        rows_removed = 0

        # 规范化列名
        if self.normalize_column_names and 'headers' in table:
            headers = table['headers']
            normalized_headers = [self._normalize_column_name(h) for h in headers]
            table['headers'] = normalized_headers

        # 移除空行
        if self.remove_empty_rows and 'rows' in table:
            original_rows = table['rows']
            cleaned_rows = [row for row in original_rows if self._is_valid_row(row)]
            rows_removed = len(original_rows) - len(cleaned_rows)
            table['rows'] = cleaned_rows

        # 推断类型
        if self.infer_types and 'rows' in table:
            table['column_types'] = self._infer_column_types(table)

        return table, rows_removed

    def _normalize_column_name(self, name: str) -> str:
        """
        规范化列名

        Args:
            name: 原始列名

        Returns:
            str: 规范化后的列名
        """
        # 移除空白字符
        name = name.strip()
        # 替换空格为下划线
        name = name.replace(' ', '_')
        # 移除特殊字符
        name = re.sub(r'[^\w\u4e00-\u9fff]', '', name)
        return name

    def _is_valid_row(self, row: List[Any]) -> bool:
        """
        检查行是否有效

        Args:
            row: 行数据

        Returns:
            bool: 是否有效
        """
        # 检查是否所有单元格都为空
        return any(cell is not None and str(cell).strip() != '' for cell in row)

    def _infer_column_types(self, table: Dict[str, Any]) -> List[str]:
        """
        推断列类型

        Args:
            table: 表格数据

        Returns:
            List[str]: 列类型列表
        """
        if 'headers' not in table or 'rows' not in table:
            return []

        num_columns = len(table['headers'])
        column_types = ['string'] * num_columns

        for col_idx in range(num_columns):
            # 收集该列的所有值
            values = []
            for row in table['rows']:
                if col_idx < len(row):
                    values.append(row[col_idx])

            # 推断类型
            if all(self._is_number(v) for v in values if v is not None):
                column_types[col_idx] = 'number'
            elif all(self._is_date(v) for v in values if v is not None):
                column_types[col_idx] = 'date'

        return column_types

    def _is_number(self, value: Any) -> bool:
        """检查是否为数字"""
        if value is None:
            return False
        try:
            float(str(value).replace(',', ''))
            return True
        except (ValueError, TypeError):
            return False

    def _is_date(self, value: Any) -> bool:
        """检查是否为日期"""
        if value is None:
            return False
        # 简化实现：检查常见日期格式
        date_patterns = [
            r'\d{4}-\d{2}-\d{2}',  # YYYY-MM-DD
            r'\d{4}/\d{2}/\d{2}',  # YYYY/MM/DD
            r'\d{2}-\d{2}-\d{4}',  # MM-DD-YYYY
        ]
        value_str = str(value)
        return any(re.match(pattern, value_str) for pattern in date_patterns)


class MetadataExtractorStage(PipelineStage):
    """
    元数据提取阶段

    负责提取文档元数据：
    - 日期
    - 作者
    - 文档类型
    - 审计年度
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        初始化元数据提取阶段

        Args:
            config: 阶段配置
        """
        super().__init__(name="metadata_extractor", config=config)
        logger.info(f"MetadataExtractorStage initialized")

    def process(self, input_data: StageInput,
                progress_callback: Optional[ProgressCallback] = None) -> StageOutput:
        """
        处理元数据提取

        Args:
            input_data: 输入数据（文档列表）
            progress_callback: 进度回调函数

        Returns:
            StageOutput: 输出数据（包含元数据的文档列表）
        """
        try:
            documents = input_data.data
            if not isinstance(documents, list):
                documents = [documents]

            logger.info(f"Starting metadata extraction for {len(documents)} documents")

            # 更新进度：开始
            self.update_progress(0.1, progress_callback)

            processed_documents = []
            metadata_extracted = 0

            for i, doc in enumerate(documents):
                # 提取元数据
                metadata = self._extract_metadata(doc)

                processed_doc = doc.copy()
                if 'metadata' not in processed_doc:
                    processed_doc['metadata'] = {}

                processed_doc['metadata'].update(metadata)
                processed_documents.append(processed_doc)

                if metadata:
                    metadata_extracted += 1

                # 更新进度
                progress = 0.1 + 0.8 * (i + 1) / len(documents)
                self.update_progress(progress, progress_callback)

            # 更新进度：完成
            self.update_progress(1.0, progress_callback)

            # 统计信息
            statistics = {
                'total_documents': len(documents),
                'metadata_extracted': metadata_extracted
            }

            logger.info(f"Metadata extraction completed: {metadata_extracted} documents with metadata")

            return StageOutput.success_output(
                data=processed_documents,
                statistics=statistics
            )

        except Exception as e:
            logger.error(f"Metadata extraction failed: {str(e)}")
            return StageOutput.failure_output(
                error_message=f"Metadata extraction failed: {str(e)}"
            )

    def _extract_metadata(self, doc: Dict[str, Any]) -> Dict[str, Any]:
        """
        提取元数据

        Args:
            doc: 文档数据

        Returns:
            Dict[str, Any]: 提取的元数据
        """
        metadata = {}
        content = doc.get('content', '')

        # 提取日期
        dates = self._extract_dates(content)
        if dates:
            metadata['dates'] = dates
            metadata['primary_date'] = dates[0]  # 使用第一个日期作为主要日期

        # 提取作者
        authors = self._extract_authors(content)
        if authors:
            metadata['authors'] = authors

        # 提取文档类型
        doc_type = self._extract_document_type(content, doc.get('file_name', ''))
        if doc_type:
            metadata['document_type'] = doc_type

        # 提取审计年度
        fiscal_year = self._extract_fiscal_year(content)
        if fiscal_year:
            metadata['fiscal_year'] = fiscal_year

        return metadata

    def _extract_dates(self, text: str) -> List[str]:
        """
        提取日期

        Args:
            text: 文本内容

        Returns:
            List[str]: 日期列表
        """
        dates = []

        # 常见日期格式
        date_patterns = [
            (r'\d{4}年\d{1,2}月\d{1,2}日', 'YYYY年MM月DD日'),
            (r'\d{4}-\d{2}-\d{2}', 'YYYY-MM-DD'),
            (r'\d{4}/\d{2}/\d{2}', 'YYYY/MM/DD'),
            (r'\d{4}\.\d{2}\.\d{2}', 'YYYY.MM.DD'),
        ]

        for pattern, _ in date_patterns:
            matches = re.findall(pattern, text)
            dates.extend(matches)

        return dates[:5]  # 最多返回5个日期

    def _extract_authors(self, text: str) -> List[str]:
        """
        提取作者

        Args:
            text: 文本内容

        Returns:
            List[str]: 作者列表
        """
        authors = []

        # 常见作者模式
        author_patterns = [
            r'作者[：:]\s*([^\n]+)',
            r'编制人[：:]\s*([^\n]+)',
            r'审核人[：:]\s*([^\n]+)',
        ]

        for pattern in author_patterns:
            matches = re.findall(pattern, text)
            authors.extend([m.strip() for m in matches])

        return authors[:3]  # 最多返回3个作者

    def _extract_document_type(self, text: str, file_name: str) -> Optional[str]:
        """
        提取文档类型

        Args:
            text: 文本内容
            file_name: 文件名

        Returns:
            Optional[str]: 文档类型
        """
        # 基于文件名判断
        if '审计报告' in file_name or '审计报告' in text[:500]:
            return '审计报告'
        elif '审计通知书' in file_name or '审计通知书' in text[:500]:
            return '审计通知书'
        elif '审计实施方案' in file_name or '审计实施方案' in text[:500]:
            return '审计实施方案'
        elif '工作底稿' in file_name or '工作底稿' in text[:500]:
            return '工作底稿'
        elif '证据' in file_name or '证据' in text[:500]:
            return '审计证据'

        return None

    def _extract_fiscal_year(self, text: str) -> Optional[str]:
        """
        提取审计年度

        Args:
            text: 文本内容

        Returns:
            Optional[str]: 审计年度
        """
        # 查找财政年度模式
        patterns = [
            r'(\d{4})年度',
            r'(\d{4})年财政',
            r'财政年度[：:]\s*(\d{4})',
        ]

        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return match.group(1)

        return None
