"""
去重阶段
实现精确去重和语义去重
"""

import hashlib
from typing import Dict, Any, Optional, Callable, List, Set

from app.services.pipeline_stages.base import (
    PipelineStage,
    StageInput,
    StageOutput,
    ProgressCallback
)
from app.core.logger import logger


class ExactDeduplicator(PipelineStage):
    """
    精确去重器

    基于内容哈希的精确匹配去重
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        初始化精确去重器

        Args:
            config: 阶段配置
                - hash_algorithm: 哈希算法（默认md5）
        """
        super().__init__(name="exact_deduplicator", config=config)

        self.hash_algorithm = self.config.get('hash_algorithm', 'md5')

        logger.info(f"ExactDeduplicator initialized with algorithm={self.hash_algorithm}")

    def process(self, input_data: StageInput,
                progress_callback: Optional[ProgressCallback] = None) -> StageOutput:
        """
        处理精确去重

        Args:
            input_data: 输入数据（文档列表）
            progress_callback: 进度回调函数

        Returns:
            StageOutput: 输出数据（去重后的文档列表）
        """
        try:
            documents = input_data.data
            if not isinstance(documents, list):
                documents = [documents]

            logger.info(f"Starting exact deduplication for {len(documents)} documents")

            # 更新进度：开始
            self.update_progress(0.1, progress_callback)

            # 计算哈希并去重
            unique_documents = []
            seen_hashes: Set[str] = set()
            duplicates = []

            for i, doc in enumerate(documents):
                # 计算内容哈希
                content = doc.get('content', '')
                content_hash = self._compute_hash(content)

                if content_hash not in seen_hashes:
                    # 新文档
                    seen_hashes.add(content_hash)
                    unique_doc = doc.copy()
                    unique_doc['metadata']['content_hash'] = content_hash
                    unique_documents.append(unique_doc)
                else:
                    # 重复文档
                    duplicates.append({
                        'file_name': doc.get('file_name', 'unknown'),
                        'content_hash': content_hash,
                        'reason': 'exact_duplicate'
                    })

                # 更新进度
                progress = 0.1 + 0.8 * (i + 1) / len(documents)
                self.update_progress(progress, progress_callback)

            # 更新进度：完成
            self.update_progress(1.0, progress_callback)

            # 统计信息
            statistics = {
                'total_documents': len(documents),
                'unique_documents': len(unique_documents),
                'duplicates_removed': len(duplicates),
                'dedup_rate': len(duplicates) / len(documents) if documents else 0
            }

            metadata = {
                'duplicates': duplicates[:10]  # 只保存前10个重复项
            }

            logger.info(f"Exact deduplication completed: {len(duplicates)} duplicates removed")

            return StageOutput.success_output(
                data=unique_documents,
                metadata=metadata,
                statistics=statistics
            )

        except Exception as e:
            logger.error(f"Exact deduplication failed: {str(e)}")
            return StageOutput.failure_output(
                error_message=f"Exact deduplication failed: {str(e)}"
            )

    def _compute_hash(self, content: str) -> str:
        """
        计算内容哈希

        Args:
            content: 文本内容

        Returns:
            str: 哈希值
        """
        if self.hash_algorithm == 'md5':
            return hashlib.md5(content.encode('utf-8')).hexdigest()
        elif self.hash_algorithm == 'sha256':
            return hashlib.sha256(content.encode('utf-8')).hexdigest()
        else:
            return hashlib.md5(content.encode('utf-8')).hexdigest()


class SemanticDeduplicator(PipelineStage):
    """
    语义去重器

    基于向量相似度的语义去重
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        初始化语义去重器

        Args:
            config: 阶段配置
                - embedding_service: 向量嵌入服务
                - similarity_threshold: 相似度阈值（默认0.95）
        """
        super().__init__(name="semantic_deduplicator", config=config)

        self.embedding_service = self.config.get('embedding_service', None)
        self.similarity_threshold = self.config.get('similarity_threshold', 0.95)

        logger.info(f"SemanticDeduplicator initialized with threshold={self.similarity_threshold}")

    def process(self, input_data: StageInput,
                progress_callback: Optional[ProgressCallback] = None) -> StageOutput:
        """
        处理语义去重

        Args:
            input_data: 输入数据（文档列表）
            progress_callback: 进度回调函数

        Returns:
            StageOutput: 输出数据（去重后的文档列表）
        """
        try:
            documents = input_data.data
            if not isinstance(documents, list):
                documents = [documents]

            logger.info(f"Starting semantic deduplication for {len(documents)} documents")

            # 更新进度：开始
            self.update_progress(0.1, progress_callback)

            if self.embedding_service:
                # 使用向量嵌入服务进行语义去重
                unique_documents, duplicates = self._deduplicate_with_embedding(documents, progress_callback)
            else:
                # 降级：只进行简单的文本相似度检查
                unique_documents, duplicates = self._deduplicate_with_text_similarity(documents, progress_callback)

            # 更新进度：完成
            self.update_progress(1.0, progress_callback)

            # 统计信息
            statistics = {
                'total_documents': len(documents),
                'unique_documents': len(unique_documents),
                'duplicates_removed': len(duplicates),
                'dedup_rate': len(duplicates) / len(documents) if documents else 0,
                'method': 'embedding' if self.embedding_service else 'text_similarity'
            }

            metadata = {
                'duplicates': duplicates[:10]  # 只保存前10个重复项
            }

            logger.info(f"Semantic deduplication completed: {len(duplicates)} duplicates removed")

            return StageOutput.success_output(
                data=unique_documents,
                metadata=metadata,
                statistics=statistics
            )

        except Exception as e:
            logger.error(f"Semantic deduplication failed: {str(e)}")
            return StageOutput.failure_output(
                error_message=f"Semantic deduplication failed: {str(e)}"
            )

    def _deduplicate_with_embedding(self, documents: List[Dict],
                                   progress_callback: Optional[ProgressCallback] = None) -> tuple:
        """
        使用向量嵌入进行语义去重

        Args:
            documents: 文档列表
            progress_callback: 进度回调函数

        Returns:
            tuple: (唯一文档列表, 重复文档列表)
        """
        # TODO: 实现向量嵌入去重
        # 这里简化实现，实际应该：
        # 1. 计算所有文档的向量嵌入
        # 2. 计算向量相似度矩阵
        # 3. 根据相似度阈值识别重复项

        logger.warning("Embedding deduplication not fully implemented, using text similarity instead")
        return self._deduplicate_with_text_similarity(documents, progress_callback)

    def _deduplicate_with_text_similarity(self, documents: List[Dict],
                                         progress_callback: Optional[ProgressCallback] = None) -> tuple:
        """
        使用文本相似度进行去重

        Args:
            documents: 文档列表
            progress_callback: 进度回调函数

        Returns:
            tuple: (唯一文档列表, 重复文档列表)
        """
        unique_documents = []
        duplicates = []

        for i, doc in enumerate(documents):
            content = doc.get('content', '')

            # 检查是否与已有文档相似
            is_duplicate = False
            for unique_doc in unique_documents:
                unique_content = unique_doc.get('content', '')

                # 计算简单的文本相似度（Jaccard相似度）
                similarity = self._compute_text_similarity(content, unique_content)

                if similarity >= self.similarity_threshold:
                    is_duplicate = True
                    duplicates.append({
                        'file_name': doc.get('file_name', 'unknown'),
                        'similar_to': unique_doc.get('file_name', 'unknown'),
                        'similarity': similarity,
                        'reason': 'semantic_duplicate'
                    })
                    break

            if not is_duplicate:
                unique_documents.append(doc)

            # 更新进度
            if progress_callback:
                progress = 0.1 + 0.8 * (i + 1) / len(documents)
                self.update_progress(progress, progress_callback)

        return unique_documents, duplicates

    def _compute_text_similarity(self, text1: str, text2: str) -> float:
        """
        计算文本相似度（Jaccard相似度）

        Args:
            text1: 文本1
            text2: 文本2

        Returns:
            float: 相似度（0-1）
        """
        # 简化实现：使用字符级别的Jaccard相似度
        set1 = set(text1)
        set2 = set(text2)

        if not set1 and not set2:
            return 1.0

        intersection = len(set1 & set2)
        union = len(set1 | set2)

        return intersection / union if union > 0 else 0.0


class DedupStage(PipelineStage):
    """
    去重阶段

    整合精确去重和语义去重
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        初始化去重阶段

        Args:
            config: 阶段配置
                - enable_exact_dedup: 是否启用精确去重（默认True）
                - enable_semantic_dedup: 是否启用语义去重（默认True）
                - similarity_threshold: 语义相似度阈值（默认0.95）
                - embedding_service: 向量嵌入服务
        """
        super().__init__(name="dedup", config=config)

        self.enable_exact_dedup = self.config.get('enable_exact_dedup', True)
        self.enable_semantic_dedup = self.config.get('enable_semantic_dedup', True)

        # 初始化去重器
        self.exact_deduplicator = None
        self.semantic_deduplicator = None

        if self.enable_exact_dedup:
            self.exact_deduplicator = ExactDeduplicator(config)

        if self.enable_semantic_dedup:
            self.semantic_deduplicator = SemanticDeduplicator(config)

        logger.info(f"DedupStage initialized with exact={self.enable_exact_dedup}, semantic={self.enable_semantic_dedup}")

    def process(self, input_data: StageInput,
                progress_callback: Optional[ProgressCallback] = None) -> StageOutput:
        """
        处理去重

        Args:
            input_data: 输入数据（文档列表）
            progress_callback: 进度回调函数

        Returns:
            StageOutput: 输出数据（去重后的文档列表）
        """
        try:
            documents = input_data.data
            if not isinstance(documents, list):
                documents = [documents]

            logger.info(f"Starting deduplication for {len(documents)} documents")

            # 更新进度：开始
            self.update_progress(0.0, progress_callback)

            total_duplicates = 0

            # 精确去重
            if self.exact_deduplicator:
                logger.info("Applying exact deduplication")
                exact_output = self.exact_deduplicator.process(input_data)
                if not exact_output.success:
                    return exact_output

                documents = exact_output.data
                total_duplicates += exact_output.statistics.get('duplicates_removed', 0)
                self.update_progress(0.5, progress_callback)

            # 语义去重
            if self.semantic_deduplicator:
                logger.info("Applying semantic deduplication")
                semantic_input = StageInput(data=documents, metadata=input_data.metadata)
                semantic_output = self.semantic_deduplicator.process(semantic_input)
                if not semantic_output.success:
                    logger.warning(f"Semantic deduplication failed: {semantic_output.error_message}")
                else:
                    documents = semantic_output.data
                    total_duplicates += semantic_output.statistics.get('duplicates_removed', 0)

            # 更新进度：完成
            self.update_progress(1.0, progress_callback)

            # 统计信息
            statistics = {
                'original_documents': len(input_data.data) if isinstance(input_data.data, list) else 1,
                'unique_documents': len(documents),
                'total_duplicates_removed': total_duplicates,
                'dedup_rate': total_duplicates / len(input_data.data) if isinstance(input_data.data, list) and input_data.data else 0
            }

            logger.info(f"Deduplication completed: {total_duplicates} duplicates removed")

            return StageOutput.success_output(
                data=documents,
                statistics=statistics
            )

        except Exception as e:
            logger.error(f"Deduplication failed: {str(e)}")
            return StageOutput.failure_output(
                error_message=f"Deduplication failed: {str(e)}"
            )
