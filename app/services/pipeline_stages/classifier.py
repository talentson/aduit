"""
分类阶段
实现知识项的分类和置信度评分
"""

import re
from typing import Dict, Any, Optional, Callable, List

from app.services.pipeline_stages.base import (
    PipelineStage,
    StageInput,
    StageOutput,
    ProgressCallback
)
from app.core.logger import logger


class RuleBasedClassifier(PipelineStage):
    """
    基于规则的分类器

    使用关键词和正则表达式匹配审计类别
    """

    # 审计类别及其关键词
    AUDIT_CATEGORIES = {
        '财务管理': {
            'keywords': ['财务', '会计', '账务', '凭证', '报表', '核算'],
            'patterns': [r'财务报表', r'会计凭证', r'账务处理']
        },
        '预算管理': {
            'keywords': ['预算', '预算编制', '预算执行', '预算调整'],
            'patterns': [r'预算\d+万元', r'预算执行率']
        },
        '政府采购': {
            'keywords': ['采购', '招标', '投标', '中标', '合同'],
            'patterns': [r'采购项目', r'招标公告', r'中标通知书']
        },
        '资产管理': {
            'keywords': ['资产', '固定资产', '无形资产', '存货', '盘点'],
            'patterns': [r'固定资产清单', r'资产盘点']
        },
        '工程项目': {
            'keywords': ['工程', '项目', '建设', '施工', '验收'],
            'patterns': [r'工程项目', r'竣工验收']
        },
        '内部控制': {
            'keywords': ['内控', '内部控制', '风险', '合规', '制度'],
            'patterns': [r'内部控制制度', r'风险评估']
        },
        '审计法规': {
            'keywords': ['审计法', '法规', '条例', '规定', '办法'],
            'patterns': [r'《[^》]+》', r'第\d+条']
        },
        '审计案例': {
            'keywords': ['案例', '问题', '违规', '整改', '处理'],
            'patterns': [r'审计发现', r'违规问题', r'整改措施']
        }
    }

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        初始化规则分类器

        Args:
            config: 阶段配置
                - custom_categories: 自定义类别
        """
        super().__init__(name="rule_classifier", config=config)

        # 合并自定义类别
        custom_categories = self.config.get('custom_categories', {})
        self.categories = {**self.AUDIT_CATEGORIES, **custom_categories}

        logger.info(f"RuleBasedClassifier initialized with {len(self.categories)} categories")

    def process(self, input_data: StageInput,
                progress_callback: Optional[ProgressCallback] = None) -> StageOutput:
        """
        处理分类

        Args:
            input_data: 输入数据（文档列表）
            progress_callback: 进度回调函数

        Returns:
            StageOutput: 输出数据（分类后的文档列表）
        """
        try:
            documents = input_data.data
            if not isinstance(documents, list):
                documents = [documents]

            logger.info(f"Starting rule-based classification for {len(documents)} documents")

            # 更新进度：开始
            self.update_progress(0.1, progress_callback)

            classified_documents = []
            classification_stats = {category: 0 for category in self.categories}

            for i, doc in enumerate(documents):
                # 分类文档
                content = doc.get('content', '')
                title = doc.get('metadata', {}).get('title', '')

                category, confidence, matched_rules = self._classify_document(content, title)

                # 更新统计
                if category in classification_stats:
                    classification_stats[category] += 1

                # 更新文档
                classified_doc = doc.copy()
                classified_doc['category'] = category
                classified_doc['metadata']['classification'] = {
                    'category': category,
                    'confidence': confidence,
                    'method': 'rule-based',
                    'matched_rules': matched_rules
                }
                classified_documents.append(classified_doc)

                # 更新进度
                progress = 0.1 + 0.8 * (i + 1) / len(documents)
                self.update_progress(progress, progress_callback)

            # 更新进度：完成
            self.update_progress(1.0, progress_callback)

            # 统计信息
            statistics = {
                'total_documents': len(documents),
                'classification_distribution': classification_stats,
                'classified_count': sum(1 for doc in classified_documents if doc.get('category'))
            }

            logger.info(f"Rule-based classification completed: {statistics['classified_count']} documents classified")

            return StageOutput.success_output(
                data=classified_documents,
                statistics=statistics
            )

        except Exception as e:
            logger.error(f"Rule-based classification failed: {str(e)}")
            return StageOutput.failure_output(
                error_message=f"Rule-based classification failed: {str(e)}"
            )

    def _classify_document(self, content: str, title: str = '') -> tuple:
        """
        分类文档

        Args:
            content: 文档内容
            title: 文档标题

        Returns:
            tuple: (类别, 置信度, 匹配规则列表)
        """
        # 合并标题和内容
        text = f"{title} {content}".lower()

        # 计算每个类别的得分
        scores = {}
        matched_rules = {}

        for category, rules in self.categories.items():
            score = 0
            matches = []

            # 关键词匹配
            for keyword in rules.get('keywords', []):
                count = text.count(keyword.lower())
                if count > 0:
                    score += count * 2  # 每个关键词得2分
                    matches.append(f"keyword:{keyword}({count})")

            # 正则模式匹配
            for pattern in rules.get('patterns', []):
                found = re.findall(pattern, text)
                if found:
                    score += len(found) * 3  # 每个模式匹配得3分
                    matches.append(f"pattern:{pattern}({len(found)})")

            if score > 0:
                scores[category] = score
                matched_rules[category] = matches

        # 选择得分最高的类别
        if scores:
            best_category = max(scores, key=scores.get)
            total_score = sum(scores.values())
            confidence = scores[best_category] / total_score
            return best_category, confidence, matched_rules.get(best_category, [])

        # 未分类
        return '未分类', 0.0, []


class EmbeddingClassifier(PipelineStage):
    """
    基于向量嵌入的分类器

    使用向量相似度进行分类
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        初始化向量分类器

        Args:
            config: 阶段配置
                - embedding_service: 向量嵌入服务
                - similarity_threshold: 相似度阈值（默认0.7）
        """
        super().__init__(name="embedding_classifier", config=config)

        self.embedding_service = self.config.get('embedding_service', None)
        self.similarity_threshold = self.config.get('similarity_threshold', 0.7)

        logger.info(f"EmbeddingClassifier initialized with threshold={self.similarity_threshold}")

    def process(self, input_data: StageInput,
                progress_callback: Optional[ProgressCallback] = None) -> StageOutput:
        """
        处理向量分类

        Args:
            input_data: 输入数据（文档列表）
            progress_callback: 进度回调函数

        Returns:
            StageOutput: 输出数据（分类后的文档列表）
        """
        try:
            documents = input_data.data
            if not isinstance(documents, list):
                documents = [documents]

            logger.info(f"Starting embedding classification for {len(documents)} documents")

            # 更新进度：开始
            self.update_progress(0.1, progress_callback)

            classified_documents = []

            for i, doc in enumerate(documents):
                # 分类文档
                content = doc.get('content', '')

                if self.embedding_service:
                    # 使用向量嵌入服务
                    category, confidence = self._classify_with_embedding(content)
                else:
                    # 降级：使用已有分类或标记为未分类
                    category = doc.get('category', '未分类')
                    confidence = doc.get('metadata', {}).get('classification', {}).get('confidence', 0.0)

                # 更新文档
                classified_doc = doc.copy()

                # 如果向量分类置信度更高，则更新分类
                existing_confidence = doc.get('metadata', {}).get('classification', {}).get('confidence', 0.0)
                if confidence > existing_confidence:
                    classified_doc['category'] = category
                    classified_doc['metadata']['embedding_classification'] = {
                        'category': category,
                        'confidence': confidence,
                        'method': 'embedding'
                    }

                classified_documents.append(classified_doc)

                # 更新进度
                progress = 0.1 + 0.8 * (i + 1) / len(documents)
                self.update_progress(progress, progress_callback)

            # 更新进度：完成
            self.update_progress(1.0, progress_callback)

            # 统计信息
            statistics = {
                'total_documents': len(documents),
                'embedding_service_available': self.embedding_service is not None
            }

            logger.info(f"Embedding classification completed")

            return StageOutput.success_output(
                data=classified_documents,
                statistics=statistics
            )

        except Exception as e:
            logger.error(f"Embedding classification failed: {str(e)}")
            return StageOutput.failure_output(
                error_message=f"Embedding classification failed: {str(e)}"
            )

    def _classify_with_embedding(self, content: str) -> tuple:
        """
        使用向量嵌入分类

        Args:
            content: 文档内容

        Returns:
            tuple: (类别, 置信度)
        """
        # TODO: 实现向量嵌入分类
        # 这里简化实现，实际应该：
        # 1. 计算文档的向量嵌入
        # 2. 与已知类别的向量进行相似度计算
        # 3. 选择相似度最高的类别

        logger.warning("Embedding classification not fully implemented")
        return '未分类', 0.0


class ClassifyStage(PipelineStage):
    """
    分类阶段

    整合规则分类和向量分类，提供统一的分类接口
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        初始化分类阶段

        Args:
            config: 阶段配置
                - use_rule_classifier: 是否使用规则分类器（默认True）
                - use_embedding_classifier: 是否使用向量分类器（默认False）
                - embedding_service: 向量嵌入服务
        """
        super().__init__(name="classify", config=config)

        self.use_rule_classifier = self.config.get('use_rule_classifier', True)
        self.use_embedding_classifier = self.config.get('use_embedding_classifier', False)

        # 初始化分类器
        self.rule_classifier = None
        self.embedding_classifier = None

        if self.use_rule_classifier:
            self.rule_classifier = RuleBasedClassifier(config)

        if self.use_embedding_classifier:
            self.embedding_classifier = EmbeddingClassifier(config)

        logger.info(f"ClassifyStage initialized with rule={self.use_rule_classifier}, embedding={self.use_embedding_classifier}")

    def process(self, input_data: StageInput,
                progress_callback: Optional[ProgressCallback] = None) -> StageOutput:
        """
        处理分类

        Args:
            input_data: 输入数据（文档列表）
            progress_callback: 进度回调函数

        Returns:
            StageOutput: 输出数据（分类后的文档列表）
        """
        try:
            documents = input_data.data
            if not isinstance(documents, list):
                documents = [documents]

            logger.info(f"Starting classification for {len(documents)} documents")

            # 更新进度：开始
            self.update_progress(0.0, progress_callback)

            # 规则分类
            if self.rule_classifier:
                logger.info("Applying rule-based classification")
                rule_output = self.rule_classifier.process(input_data)
                if not rule_output.success:
                    return rule_output

                documents = rule_output.data
                self.update_progress(0.5, progress_callback)

            # 向量分类
            if self.embedding_classifier:
                logger.info("Applying embedding classification")
                embedding_input = StageInput(data=documents, metadata=input_data.metadata)
                embedding_output = self.embedding_classifier.process(embedding_input)
                if not embedding_output.success:
                    logger.warning(f"Embedding classification failed: {embedding_output.error_message}")
                else:
                    documents = embedding_output.data

            # 更新进度：完成
            self.update_progress(1.0, progress_callback)

            # 统计信息
            category_distribution = {}
            for doc in documents:
                category = doc.get('category', '未分类')
                category_distribution[category] = category_distribution.get(category, 0) + 1

            statistics = {
                'total_documents': len(documents),
                'category_distribution': category_distribution,
                'classified_count': sum(1 for cat in category_distribution if cat != '未分类')
            }

            logger.info(f"Classification completed: {statistics['classified_count']} documents classified")

            return StageOutput.success_output(
                data=documents,
                statistics=statistics
            )

        except Exception as e:
            logger.error(f"Classification failed: {str(e)}")
            return StageOutput.failure_output(
                error_message=f"Classification failed: {str(e)}"
            )
