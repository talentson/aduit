"""
数据质量指标定义
"""

from enum import Enum
from typing import Dict, Any


class QualityDimension(Enum):
    """
    数据质量维度枚举
    """
    COMPLETENESS = "completeness"    # 完整性
    ACCURACY = "accuracy"            # 准确性
    CONSISTENCY = "consistency"        # 一致性
    TIMELINESS = "timeliness"          # 时效性
    RELEVANCE = "relevance"            # 相关性
    VALIDITY = "validity"              # 有效性
    UNIQUENESS = "uniqueness"          # 唯一性
    OVERALL = "overall"                # 整体
    EFFECTIVENESS = "effectiveness"    # 有效性
    COMPLIANCE = "compliance"          # 合规性
    USABILITY = "usability"            # 可用性


class QualityMetric(Enum):
    """
    数据质量指标枚举
    """
    # 向量库质量指标
    VECTOR_DIMENSION_ACCURACY = "vector.dimension_accuracy"  # 向量维度准确性
    VECTOR_METADATA_COMPLETENESS = "vector.metadata_completeness"  # 向量元数据完整性
    VECTOR_DUPLICATION_RATE = "vector.duplication_rate"  # 向量重复率
    
    # 知识库质量指标
    KNOWLEDGE_COMPLETENESS = "knowledge.completeness"  # 知识完整性
    KNOWLEDGE_ACCURACY = "knowledge.accuracy"  # 知识准确性
    KNOWLEDGE_CONSISTENCY = "knowledge.consistency"  # 知识一致性
    KNOWLEDGE_TIMELINESS = "knowledge.timeliness"  # 知识时效性
    
    # 知识图谱质量指标
    GRAPH_ENTITY_COMPLETENESS = "graph.entity_completeness"  # 实体完整性
    GRAPH_RELATION_COMPLETENESS = "graph.relation_completeness"  # 关系完整性
    GRAPH_CONSISTENCY = "graph.consistency"  # 图谱一致性
    
    # 数据处理质量指标
    DATA_EXTRACTION_ACCURACY = "data.extraction_accuracy"  # 数据提取准确性
    DATA_CLEANING_EFFECTIVENESS = "data.cleaning_effectiveness"  # 数据清洗有效性
    DATA_TRANSFORMATION_ACCURACY = "data.transformation_accuracy"  # 数据转换准确性
    
    # 整体质量指标
    OVERALL_DATA_QUALITY = "overall.data_quality"  # 整体数据质量
    DATA_COMPLIANCE = "data.compliance"  # 数据合规性
    DATA_USABILITY = "data.usability"  # 数据可用性


class QualityMetricDefinition:
    """
    质量指标定义
    """
    def __init__(self, name: str, dimension: QualityDimension, description: str, min_value: float = 0.0, max_value: float = 1.0, target_value: float = 1.0):
        """
        初始化质量指标定义

        Args:
            name: 指标名称
            dimension: 质量维度
            description: 指标描述
            min_value: 最小值
            max_value: 最大值
            target_value: 目标值
        """
        self.name = name
        self.dimension = dimension
        self.description = description
        self.min_value = min_value
        self.max_value = max_value
        self.target_value = target_value

    def to_dict(self) -> Dict[str, Any]:
        """
        转换为字典

        Returns:
            Dict[str, Any]: 指标定义字典
        """
        return {
            "name": self.name,
            "dimension": self.dimension.value,
            "description": self.description,
            "min_value": self.min_value,
            "max_value": self.max_value,
            "target_value": self.target_value
        }


# 质量指标定义列表
QUALITY_METRIC_DEFINITIONS = [
    # 向量库质量指标
    QualityMetricDefinition(
        name=QualityMetric.VECTOR_DIMENSION_ACCURACY.value,
        dimension=QualityDimension.ACCURACY,
        description="向量维度准确性",
        target_value=1.0
    ),
    QualityMetricDefinition(
        name=QualityMetric.VECTOR_METADATA_COMPLETENESS.value,
        dimension=QualityDimension.COMPLETENESS,
        description="向量元数据完整性",
        target_value=1.0
    ),
    QualityMetricDefinition(
        name=QualityMetric.VECTOR_DUPLICATION_RATE.value,
        dimension=QualityDimension.UNIQUENESS,
        description="向量重复率",
        target_value=0.0
    ),
    
    # 知识库质量指标
    QualityMetricDefinition(
        name=QualityMetric.KNOWLEDGE_COMPLETENESS.value,
        dimension=QualityDimension.COMPLETENESS,
        description="知识完整性",
        target_value=1.0
    ),
    QualityMetricDefinition(
        name=QualityMetric.KNOWLEDGE_ACCURACY.value,
        dimension=QualityDimension.ACCURACY,
        description="知识准确性",
        target_value=1.0
    ),
    QualityMetricDefinition(
        name=QualityMetric.KNOWLEDGE_CONSISTENCY.value,
        dimension=QualityDimension.CONSISTENCY,
        description="知识一致性",
        target_value=1.0
    ),
    QualityMetricDefinition(
        name=QualityMetric.KNOWLEDGE_TIMELINESS.value,
        dimension=QualityDimension.TIMELINESS,
        description="知识时效性",
        target_value=1.0
    ),
    
    # 知识图谱质量指标
    QualityMetricDefinition(
        name=QualityMetric.GRAPH_ENTITY_COMPLETENESS.value,
        dimension=QualityDimension.COMPLETENESS,
        description="实体完整性",
        target_value=1.0
    ),
    QualityMetricDefinition(
        name=QualityMetric.GRAPH_RELATION_COMPLETENESS.value,
        dimension=QualityDimension.COMPLETENESS,
        description="关系完整性",
        target_value=1.0
    ),
    QualityMetricDefinition(
        name=QualityMetric.GRAPH_CONSISTENCY.value,
        dimension=QualityDimension.CONSISTENCY,
        description="图谱一致性",
        target_value=1.0
    ),
    
    # 数据处理质量指标
    QualityMetricDefinition(
        name=QualityMetric.DATA_EXTRACTION_ACCURACY.value,
        dimension=QualityDimension.ACCURACY,
        description="数据提取准确性",
        target_value=1.0
    ),
    QualityMetricDefinition(
        name=QualityMetric.DATA_CLEANING_EFFECTIVENESS.value,
        dimension=QualityDimension.EFFECTIVENESS,
        description="数据清洗有效性",
        target_value=1.0
    ),
    QualityMetricDefinition(
        name=QualityMetric.DATA_TRANSFORMATION_ACCURACY.value,
        dimension=QualityDimension.ACCURACY,
        description="数据转换准确性",
        target_value=1.0
    ),
    
    # 整体质量指标
    QualityMetricDefinition(
        name=QualityMetric.OVERALL_DATA_QUALITY.value,
        dimension=QualityDimension.OVERALL,
        description="整体数据质量",
        target_value=1.0
    ),
    QualityMetricDefinition(
        name=QualityMetric.DATA_COMPLIANCE.value,
        dimension=QualityDimension.COMPLIANCE,
        description="数据合规性",
        target_value=1.0
    ),
    QualityMetricDefinition(
        name=QualityMetric.DATA_USABILITY.value,
        dimension=QualityDimension.USABILITY,
        description="数据可用性",
        target_value=1.0
    )
]





def get_quality_metric_definition(name: str) -> QualityMetricDefinition:
    """
    根据名称获取质量指标定义

    Args:
        name: 指标名称

    Returns:
        QualityMetricDefinition: 质量指标定义
    """
    for definition in QUALITY_METRIC_DEFINITIONS:
        if definition.name == name:
            return definition
    raise ValueError(f"Quality metric definition not found for: {name}")