"""
实体提取阶段
实现审计相关实体的识别和提取
"""

import re
import asyncio
from typing import Dict, Any, Optional, Callable, List

from app.services.pipeline_stages.base import (
    PipelineStage,
    StageInput,
    StageOutput,
    ProgressCallback
)
from app.core.logger import logger


class EntityExtractorStage(PipelineStage):
    """
    实体提取阶段

    负责从文本中识别审计相关实体：
    - 金额
    - 日期
    - 部门
    - 项目
    - 合同号
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        初始化实体提取阶段

        Args:
            config: 阶段配置
                - use_llm: 是否使用LLM进行实体识别（默认False，使用规则）
                - llm_service: LLM服务实例
        """
        super().__init__(name="entity_extractor", config=config)

        self.use_llm = self.config.get('use_llm', False)
        self.llm_service = self.config.get('llm_service', None)

        logger.info(f"EntityExtractorStage initialized with LLM={self.use_llm}")

    def process(self, input_data: StageInput,
                progress_callback: Optional[ProgressCallback] = None) -> StageOutput:
        """
        处理实体提取

        Args:
            input_data: 输入数据（文档列表）
            progress_callback: 进度回调函数

        Returns:
            StageOutput: 输出数据（包含实体的文档列表）
        """
        try:
            documents = input_data.data
            if not isinstance(documents, list):
                documents = [documents]

            logger.info(f"Starting entity extraction for {len(documents)} documents")

            # 更新进度：开始
            self.update_progress(0.1, progress_callback)

            processed_documents = []
            total_entities = 0

            for i, doc in enumerate(documents):
                # 提取实体
                content = doc.get('content', '')

                if self.use_llm and self.llm_service:
                    # 使用LLM提取实体
                    entities = self._extract_with_llm(content)
                else:
                    # 使用规则提取实体
                    entities = self._extract_with_rules(content)

                total_entities += len(entities)

                # 更新文档
                processed_doc = doc.copy()
                processed_doc['entities'] = entities
                processed_doc['metadata']['entity_count'] = len(entities)
                processed_documents.append(processed_doc)

                # 更新进度
                progress = 0.1 + 0.8 * (i + 1) / len(documents)
                self.update_progress(progress, progress_callback)

            # 更新进度：完成
            self.update_progress(1.0, progress_callback)

            # 统计信息
            statistics = {
                'total_documents': len(documents),
                'total_entities': total_entities,
                'avg_entities_per_doc': total_entities / len(documents) if documents else 0
            }

            logger.info(f"Entity extraction completed: {total_entities} entities extracted")

            return StageOutput.success_output(
                data=processed_documents,
                statistics=statistics
            )

        except Exception as e:
            logger.error(f"Entity extraction failed: {str(e)}")
            return StageOutput.failure_output(
                error_message=f"Entity extraction failed: {str(e)}"
            )

    def _extract_with_rules(self, text: str) -> List[Dict[str, Any]]:
        """
        使用规则提取实体

        Args:
            text: 文本内容

        Returns:
            List[Dict[str, Any]]: 实体列表
        """
        entities = []

        # 提取金额
        amounts = self._extract_amounts(text)
        entities.extend(amounts)

        # 提取日期
        dates = self._extract_dates(text)
        entities.extend(dates)

        # 提取部门
        departments = self._extract_departments(text)
        entities.extend(departments)

        # 提取项目
        projects = self._extract_projects(text)
        entities.extend(projects)

        # 提取合同号
        contracts = self._extract_contracts(text)
        entities.extend(contracts)

        return entities

    def _extract_with_llm(self, text: str) -> List[Dict[str, Any]]:
        """
        使用LLM提取实体

        Args:
            text: 文本内容

        Returns:
            List[Dict[str, Any]]: 实体列表
        """
        try:
            from app.services.extraction.extractors.llm_extractor import LLMExtractor
            extractor = LLMExtractor()
            result = asyncio.run(extractor.extract(text))
            if result and result.entities:
                return [
                    {"type": e.entity_type.value, "text": e.text, "confidence": e.confidence}
                    for e in result.entities
                ]
        except ImportError as e:
            logger.warning(f"LLMExtractor not available, falling back to rules: {e}")
        return self._extract_with_rules(text)

    def _extract_amounts(self, text: str) -> List[Dict[str, Any]]:
        """
        提取金额

        Args:
            text: 文本内容

        Returns:
            List[Dict[str, Any]]: 金额实体列表
        """
        entities = []

        # 金额模式
        patterns = [
            # 中文金额
            (r'(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*元', 'CNY'),
            (r'人民币\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*元', 'CNY'),
            # 大写金额（简化匹配）
            (r'([壹贰叁肆伍陆柒捌玖拾佰仟万亿零整]+)', 'CNY_CHINESE'),
        ]

        for pattern, currency in patterns:
            matches = re.finditer(pattern, text)
            for match in matches:
                amount_str = match.group(1)

                # 转换为数值
                try:
                    if currency == 'CNY':
                        amount = float(amount_str.replace(',', ''))
                    else:
                        amount = amount_str  # 大写金额保持原样

                    entities.append({
                        'type': 'amount',
                        'value': amount,
                        'currency': currency,
                        'text': match.group(0),
                        'position': match.start()
                    })
                except ValueError:
                    continue

        return entities

    def _extract_dates(self, text: str) -> List[Dict[str, Any]]:
        """
        提取日期

        Args:
            text: 文本内容

        Returns:
            List[Dict[str, Any]]: 日期实体列表
        """
        entities = []

        # 日期模式
        patterns = [
            (r'(\d{4})年(\d{1,2})月(\d{1,2})日', 'YYYY年MM月DD日'),
            (r'(\d{4})-(\d{2})-(\d{2})', 'YYYY-MM-DD'),
            (r'(\d{4})/(\d{2})/(\d{2})', 'YYYY/MM/DD'),
            (r'(\d{4})\.(\d{2})\.(\d{2})', 'YYYY.MM.DD'),
        ]

        for pattern, date_format in patterns:
            matches = re.finditer(pattern, text)
            for match in matches:
                try:
                    year, month, day = match.groups()
                    date_str = f"{year}-{month.zfill(2)}-{day.zfill(2)}"

                    entities.append({
                        'type': 'date',
                        'value': date_str,
                        'format': date_format,
                        'text': match.group(0),
                        'position': match.start()
                    })
                except (ValueError, IndexError):
                    continue

        return entities

    def _extract_departments(self, text: str) -> List[Dict[str, Any]]:
        """
        提取部门

        Args:
            text: 文本内容

        Returns:
            List[Dict[str, Any]]: 部门实体列表
        """
        entities = []

        # 部门关键词
        dept_keywords = [
            '局', '委', '办', '厅', '部', '院', '所', '中心',
            '公司', '集团', '企业', '单位', '机构'
        ]

        # 部门模式
        patterns = [
            r'([^\s，。；：！？]{2,20}(?:' + '|'.join(dept_keywords) + '))',
        ]

        for pattern in patterns:
            matches = re.finditer(pattern, text)
            for match in matches:
                dept_name = match.group(1)

                # 过滤掉太短或太长的匹配
                if 4 <= len(dept_name) <= 30:
                    entities.append({
                        'type': 'department',
                        'value': dept_name,
                        'text': dept_name,
                        'position': match.start()
                    })

        # 去重
        seen = set()
        unique_entities = []
        for entity in entities:
            if entity['value'] not in seen:
                seen.add(entity['value'])
                unique_entities.append(entity)

        return unique_entities[:10]  # 最多返回10个部门

    def _extract_projects(self, text: str) -> List[Dict[str, Any]]:
        """
        提取项目

        Args:
            text: 文本内容

        Returns:
            List[Dict[str, Any]]: 项目实体列表
        """
        entities = []

        # 项目模式
        patterns = [
            r'([^\s，。；：！？]{2,50}项目)',
            r'([^\s，。；：！？]{2,50}工程)',
        ]

        for pattern in patterns:
            matches = re.finditer(pattern, text)
            for match in matches:
                project_name = match.group(1)

                # 过滤掉太短或太长的匹配
                if 4 <= len(project_name) <= 50:
                    entities.append({
                        'type': 'project',
                        'value': project_name,
                        'text': project_name,
                        'position': match.start()
                    })

        # 去重
        seen = set()
        unique_entities = []
        for entity in entities:
            if entity['value'] not in seen:
                seen.add(entity['value'])
                unique_entities.append(entity)

        return unique_entities[:10]  # 最多返回10个项目

    def _extract_contracts(self, text: str) -> List[Dict[str, Any]]:
        """
        提取合同号

        Args:
            text: 文本内容

        Returns:
            List[Dict[str, Any]]: 合同号实体列表
        """
        entities = []

        # 合同号模式
        patterns = [
            r'合同编号[：:]\s*([A-Za-z0-9\-]+)',
            r'合同号[：:]\s*([A-Za-z0-9\-]+)',
            r'([A-Za-z]{2,4}\d{4,8}[A-Za-z0-9\-]*)',  # 通用合同号格式
        ]

        for pattern in patterns:
            matches = re.finditer(pattern, text)
            for match in matches:
                contract_no = match.group(1)

                entities.append({
                    'type': 'contract',
                    'value': contract_no,
                    'text': match.group(0),
                    'position': match.start()
                })

        # 去重
        seen = set()
        unique_entities = []
        for entity in entities:
            if entity['value'] not in seen:
                seen.add(entity['value'])
                unique_entities.append(entity)

        return unique_entities[:10]  # 最多返回10个合同号


class RegulationExtractorStage(PipelineStage):
    """
    法规引用提取阶段

    负责识别和提取法规引用：
    - 《法规名称》第X条
    - 法规条款引用
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        初始化法规引用提取阶段

        Args:
            config: 阶段配置
        """
        super().__init__(name="regulation_extractor", config=config)
        logger.info(f"RegulationExtractorStage initialized")

    def process(self, input_data: StageInput,
                progress_callback: Optional[ProgressCallback] = None) -> StageOutput:
        """
        处理法规引用提取

        Args:
            input_data: 输入数据（文档列表）
            progress_callback: 进度回调函数

        Returns:
            StageOutput: 输出数据（包含法规引用的文档列表）
        """
        try:
            documents = input_data.data
            if not isinstance(documents, list):
                documents = [documents]

            logger.info(f"Starting regulation extraction for {len(documents)} documents")

            # 更新进度：开始
            self.update_progress(0.1, progress_callback)

            processed_documents = []
            total_regulations = 0

            for i, doc in enumerate(documents):
                # 提取法规引用
                content = doc.get('content', '')
                regulations = self._extract_regulations(content)

                total_regulations += len(regulations)

                # 更新文档
                processed_doc = doc.copy()
                if 'entities' not in processed_doc:
                    processed_doc['entities'] = []

                processed_doc['entities'].extend(regulations)
                processed_doc['metadata']['regulation_count'] = len(regulations)
                processed_documents.append(processed_doc)

                # 更新进度
                progress = 0.1 + 0.8 * (i + 1) / len(documents)
                self.update_progress(progress, progress_callback)

            # 更新进度：完成
            self.update_progress(1.0, progress_callback)

            # 统计信息
            statistics = {
                'total_documents': len(documents),
                'total_regulations': total_regulations,
                'avg_regulations_per_doc': total_regulations / len(documents) if documents else 0
            }

            logger.info(f"Regulation extraction completed: {total_regulations} regulations extracted")

            return StageOutput.success_output(
                data=processed_documents,
                statistics=statistics
            )

        except Exception as e:
            logger.error(f"Regulation extraction failed: {str(e)}")
            return StageOutput.failure_output(
                error_message=f"Regulation extraction failed: {str(e)}"
            )

    def _extract_regulations(self, text: str) -> List[Dict[str, Any]]:
        """
        提取法规引用

        Args:
            text: 文本内容

        Returns:
            List[Dict[str, Any]]: 法规引用列表
        """
        entities = []

        # 法规引用模式
        patterns = [
            # 《法规名称》第X条
            r'《([^》]+)》第([一二三四五六七八九十百千万\d]+)条',
            # 《法规名称》第X条第X款
            r'《([^》]+)》第([一二三四五六七八九十百千万\d]+)条第([一二三四五六七八九十百千万\d]+)款',
            # 《法规名称》
            r'《([^》]+)》',
        ]

        for pattern in patterns:
            matches = re.finditer(pattern, text)
            for match in matches:
                groups = match.groups()

                regulation = {
                    'type': 'regulation',
                    'name': groups[0],  # 法规名称
                    'text': match.group(0),
                    'position': match.start()
                }

                # 添加条款信息
                if len(groups) > 1 and groups[1]:
                    regulation['article'] = groups[1]
                if len(groups) > 2 and groups[2]:
                    regulation['clause'] = groups[2]

                entities.append(regulation)

        # 去重
        seen = set()
        unique_entities = []
        for entity in entities:
            key = (entity['name'], entity.get('article', ''), entity.get('clause', ''))
            if key not in seen:
                seen.add(key)
                unique_entities.append(entity)

        return unique_entities
