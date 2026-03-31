"""
索引阶段
集成UnifiedKnowledgeBase建立向量索引和全文搜索索引
"""

from typing import Dict, Any, Optional, Callable, List

from app.services.pipeline_stages.base import (
    PipelineStage,
    StageInput,
    StageOutput,
    ProgressCallback
)
from app.core.logger import logger


class IndexStage(PipelineStage):
    """
    索引阶段

    负责将处理后的知识项建立索引：
    - 向量索引（用于语义搜索）
    - 全文搜索索引（用于关键词搜索）
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        初始化索引阶段

        Args:
            config: 阶段配置
                - knowledge_base: 知识库实例
                - enable_vector_index: 是否启用向量索引（默认True）
                - enable_fulltext_index: 是否启用全文索引（默认True）
                - embedding_service: 向量嵌入服务
        """
        super().__init__(name="index", config=config)

        self.knowledge_base = self.config.get('knowledge_base', None)
        self.enable_vector_index = self.config.get('enable_vector_index', True)
        self.enable_fulltext_index = self.config.get('enable_fulltext_index', True)
        self.embedding_service = self.config.get('embedding_service', None)

        logger.info(f"IndexStage initialized with vector={self.enable_vector_index}, fulltext={self.enable_fulltext_index}")

    def process(self, input_data: StageInput,
                progress_callback: Optional[ProgressCallback] = None) -> StageOutput:
        """
        处理索引建立

        Args:
            input_data: 输入数据（文档列表）
            progress_callback: 进度回调函数

        Returns:
            StageOutput: 输出数据（索引后的知识项列表）
        """
        try:
            documents = input_data.data
            if not isinstance(documents, list):
                documents = [documents]

            logger.info(f"Starting indexing for {len(documents)} documents")

            # 更新进度：开始
            self.update_progress(0.1, progress_callback)

            indexed_items = []
            failed_items = []

            for i, doc in enumerate(documents):
                try:
                    # 转换为知识项
                    knowledge_item = self._convert_to_knowledge_item(doc)

                    # 建立索引
                    if self.knowledge_base:
                        # 使用知识库建立索引
                        item_id = self._index_to_knowledge_base(knowledge_item)
                        if item_id:
                            knowledge_item['id'] = item_id
                            indexed_items.append(knowledge_item)
                        else:
                            failed_items.append({
                                'file_name': doc.get('file_name', 'unknown'),
                                'reason': 'Failed to index to knowledge base'
                            })
                    else:
                        # 无知识库，只保存元数据
                        knowledge_item['id'] = knowledge_item.get('metadata', {}).get('item_id')
                        indexed_items.append(knowledge_item)

                except Exception as e:
                    logger.error(f"Failed to index document: {str(e)}")
                    failed_items.append({
                        'file_name': doc.get('file_name', 'unknown'),
                        'reason': str(e)
                    })

                # 更新进度
                progress = 0.1 + 0.8 * (i + 1) / len(documents)
                self.update_progress(progress, progress_callback)

            # 更新进度：完成
            self.update_progress(1.0, progress_callback)

            # 统计信息
            statistics = {
                'total_documents': len(documents),
                'indexed_items': len(indexed_items),
                'failed_items': len(failed_items),
                'success_rate': len(indexed_items) / len(documents) if documents else 0,
                'vector_index_enabled': self.enable_vector_index,
                'fulltext_index_enabled': self.enable_fulltext_index
            }

            metadata = {
                'failed_items': failed_items[:10]  # 只保存前10个失败项
            }

            logger.info(f"Indexing completed: {len(indexed_items)} items indexed")

            return StageOutput.success_output(
                data=indexed_items,
                metadata=metadata,
                statistics=statistics
            )

        except Exception as e:
            logger.error(f"Indexing failed: {str(e)}")
            return StageOutput.failure_output(
                error_message=f"Indexing failed: {str(e)}"
            )

    def _convert_to_knowledge_item(self, doc: Dict[str, Any]) -> Dict[str, Any]:
        """
        将文档转换为知识项

        Args:
            doc: 文档数据

        Returns:
            Dict[str, Any]: 知识项数据
        """
        # 提取基本信息
        knowledge_item = {
            'title': doc.get('metadata', {}).get('title', doc.get('file_name', 'Untitled')),
            'content': doc.get('content', ''),
            'category': doc.get('category', '未分类'),
            'item_type': self._determine_item_type(doc),
            'metadata': doc.get('metadata', {}),
            'entities': doc.get('entities', [])
        }

        # 添加向量嵌入（如果有）
        if self.enable_vector_index and self.embedding_service:
            # TODO: 计算向量嵌入
            # knowledge_item['embedding'] = self.embedding_service.embed(knowledge_item['content'])
            pass

        return knowledge_item

    def _determine_item_type(self, doc: Dict[str, Any]) -> str:
        """
        确定知识项类型

        Args:
            doc: 文档数据

        Returns:
            str: 知识项类型
        """
        # 基于文档类型或内容判断
        doc_type = doc.get('metadata', {}).get('document_type', '')
        category = doc.get('category', '')

        if '法规' in category or '法规' in doc_type:
            return 'regulation'
        elif '案例' in category or '案例' in doc_type:
            return 'case'
        elif '方法' in category or '方法' in doc_type:
            return 'method'
        else:
            return 'entity'

    def _index_to_knowledge_base(self, knowledge_item: Dict[str, Any]) -> Optional[str]:
        """
        将知识项索引到知识库

        Args:
            knowledge_item: 知识项数据

        Returns:
            Optional[str]: 知识项ID
        """
        try:
            # TODO: 实现知识库索引
            # 这里简化实现，实际应该调用知识库的添加方法
            # item_id = self.knowledge_base.add_item(knowledge_item)

            if hasattr(self.knowledge_base, 'add_item'):
                # 如果知识库有add_item方法
                item_id = self.knowledge_base.add_item(knowledge_item)
                return item_id
            else:
                # 知识库不支持添加，返回None
                logger.warning("Knowledge base does not support add_item method")
                return None

        except Exception as e:
            logger.error(f"Failed to index to knowledge base: {str(e)}")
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

        # 检查是否为文档列表
        data = input_data.data
        if not isinstance(data, list):
            logger.error("Input must be a list of documents")
            return False

        return True


class ExportStage(PipelineStage):
    """
    导出阶段

    负责将处理后的知识项导出为各种格式
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        初始化导出阶段

        Args:
            config: 阶段配置
                - export_format: 导出格式（json、csv、jsonl）
                - output_dir: 输出目录
        """
        super().__init__(name="export", config=config)

        self.export_format = self.config.get('export_format', 'json')
        self.output_dir = self.config.get('output_dir', './output')

        logger.info(f"ExportStage initialized with format={self.export_format}")

    def process(self, input_data: StageInput,
                progress_callback: Optional[ProgressCallback] = None) -> StageOutput:
        """
        处理导出

        Args:
            input_data: 输入数据（知识项列表）
            progress_callback: 进度回调函数

        Returns:
            StageOutput: 输出数据（导出结果）
        """
        try:
            items = input_data.data
            if not isinstance(items, list):
                items = [items]

            logger.info(f"Starting export for {len(items)} items")

            # 更新进度：开始
            self.update_progress(0.1, progress_callback)

            # 导出数据
            export_result = self._export_items(items)

            # 更新进度：完成
            self.update_progress(1.0, progress_callback)

            # 统计信息
            statistics = {
                'total_items': len(items),
                'export_format': self.export_format,
                'output_file': export_result.get('output_file', '')
            }

            logger.info(f"Export completed: {len(items)} items exported")

            return StageOutput.success_output(
                data=items,
                metadata=export_result,
                statistics=statistics
            )

        except Exception as e:
            logger.error(f"Export failed: {str(e)}")
            return StageOutput.failure_output(
                error_message=f"Export failed: {str(e)}"
            )

    def _export_items(self, items: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        导出知识项

        Args:
            items: 知识项列表

        Returns:
            Dict[str, Any]: 导出结果
        """
        # TODO: 实现导出逻辑
        # 这里简化实现，实际应该：
        # 1. 根据导出格式生成文件
        # 2. 保存到指定目录
        # 3. 返回文件路径

        logger.warning("Export not fully implemented")

        return {
            'output_file': f'knowledge_items.{self.export_format}',
            'item_count': len(items)
        }
