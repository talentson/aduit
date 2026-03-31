"""
知识管道相关数据库模型
包含知识项、训练样本、模型配置、管道执行记录、规则反馈等模型
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, Column, DateTime, Float, Index, Integer, String, Text
from sqlalchemy import Enum as SQLEnum
from sqlalchemy import ForeignKey
from sqlalchemy.orm import relationship

from app.database.config import Base


def generate_uuid() -> str:
    """Generate UUID string"""
    return str(uuid.uuid4())


# ==================== 枚举类型 ====================


class ItemType(enum.Enum):
    """知识项类型"""
    REGULATION = "regulation"  # 法规
    CASE = "case"  # 案例
    METHOD = "method"  # 方法
    ENTITY = "entity"  # 实体


class SampleType(enum.Enum):
    """训练样本类型"""
    QA = "qa"  # 问答对
    NER = "ner"  # 命名实体识别
    RELATION = "relation"  # 关系抽取


class ModelType(enum.Enum):
    """模型类型"""
    QWEN2_7B = "Qwen2-7B"
    QWEN3_8B = "Qwen3-8B"


class QuantizationType(enum.Enum):
    """量化类型"""
    NONE = "none"  # 无量化
    BIT4 = "4bit"  # 4位量化
    BIT8 = "8bit"  # 8位量化


class PipelineStatus(enum.Enum):
    """管道执行状态"""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    ROLLBACK = "rollback"


class RuleStatus(enum.Enum):
    """规则状态"""
    ENABLED = "enabled"  # 启用
    DISABLED = "disabled"  # 禁用
    PENDING = "pending"  # 待审核


# ==================== 知识项模型 ====================


class KnowledgeItem(Base):
    """
    知识项模型

    存储经过知识管道处理后的结构化知识数据
    """

    __tablename__ = "knowledge_items"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    item_type = Column(SQLEnum(ItemType), nullable=False, comment="知识项类型")
    title = Column(String(200), nullable=False, comment="标题")
    content = Column(Text, nullable=False, comment="内容")
    category = Column(String(100), nullable=False, comment="分类")

    # 向量嵌入（存储为JSON数组）
    embedding = Column(JSON, nullable=True, comment="向量嵌入")

    # 提取的实体
    entities = Column(JSON, nullable=True, comment="提取的实体")

    # 元数据
    metadata = Column(JSON, nullable=True, comment="元数据")

    # 版本控制
    version = Column(Integer, default=1, comment="版本号")
    created_at = Column(DateTime, default=datetime.utcnow, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment="更新时间")

    # 索引
    __table_args__ = (
        Index('idx_knowledge_item_type', 'item_type'),
        Index('idx_knowledge_category', 'category'),
        Index('idx_knowledge_created_at', 'created_at'),
        {'comment': '知识项表'}
    )

    def __repr__(self) -> str:
        return f"<KnowledgeItem(id={self.id}, type={self.item_type.value}, title={self.title})>"


# ==================== 审计规则模型 ====================


class AuditRule(Base):
    """
    审计规则模型

    存储审计规则及其与知识库的关联关系
    """

    __tablename__ = "audit_rules"

    id = Column(String(20), primary_key=True, comment="规则ID（如R001）")
    name = Column(String(100), nullable=False, comment="规则名称")
    keywords = Column(JSON, nullable=False, comment="关键词列表")
    pattern = Column(String(500), nullable=True, comment="正则表达式模式")
    category = Column(String(100), nullable=False, comment="规则类别")

    # 知识库关联
    knowledge_links = Column(JSON, nullable=True, comment="关联的知识项ID列表")

    # 性能指标
    performance = Column(JSON, nullable=False, comment="性能指标（真阳性、假阳性、准确率等）")

    # 状态
    status = Column(SQLEnum(RuleStatus), default=RuleStatus.ENABLED, comment="规则状态")

    # 版本控制
    version = Column(Integer, default=1, comment="版本号")
    created_at = Column(DateTime, default=datetime.utcnow, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment="更新时间")

    # 索引
    __table_args__ = (
        Index('idx_audit_rule_category', 'category'),
        Index('idx_audit_rule_status', 'status'),
        {'comment': '审计规则表'}
    )

    def __repr__(self) -> str:
        return f"<AuditRule(id={self.id}, name={self.name}, status={self.status.value})>"


# ==================== 训练样本模型 ====================


class TrainingSample(Base):
    """
    训练样本模型

    存储从知识库生成的训练数据
    """

    __tablename__ = "training_samples"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    sample_type = Column(SQLEnum(SampleType), nullable=False, comment="样本类型")
    instruction = Column(Text, nullable=False, comment="指令文本")
    input_text = Column(Text, nullable=False, comment="输入文本")
    output_text = Column(Text, nullable=False, comment="期望输出")

    # 质量评分
    quality_score = Column(Float, nullable=False, comment="质量评分（0-1）")

    # 来源知识项
    source_knowledge_id = Column(String(36), ForeignKey('knowledge_items.id'), nullable=True, comment="来源知识项ID")

    created_at = Column(DateTime, default=datetime.utcnow, comment="创建时间")

    # 索引
    __table_args__ = (
        Index('idx_training_sample_type', 'sample_type'),
        Index('idx_training_quality_score', 'quality_score'),
        {'comment': '训练样本表'}
    )

    def __repr__(self) -> str:
        return f"<TrainingSample(id={self.id}, type={self.sample_type.value}, quality={self.quality_score})>"


# ==================== 模型配置模型 ====================


class ModelConfig(Base):
    """
    模型配置模型

    存储模型微调的配置参数
    """

    __tablename__ = "model_configs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    model_name = Column(String(100), nullable=False, comment="模型名称（如Qwen/Qwen3-8B）")
    model_type = Column(SQLEnum(ModelType), nullable=False, comment="模型类型")

    # LoRA配置
    lora_rank = Column(Integer, default=128, comment="LoRA秩")
    lora_alpha = Column(Integer, default=32, comment="LoRA缩放系数")
    lora_target_modules = Column(JSON, nullable=False, comment="LoRA目标模块列表")
    lora_dropout = Column(Float, default=0.05, comment="LoRA dropout")

    # 训练配置
    max_seq_length = Column(Integer, default=32768, comment="最大序列长度")
    batch_size = Column(Integer, default=4, comment="批次大小")
    epochs = Column(Integer, default=20, comment="训练轮数")
    learning_rate = Column(Float, default=0.0002, comment="学习率")

    # 量化配置
    quantization = Column(SQLEnum(QuantizationType), default=QuantizationType.NONE, comment="量化方式")

    created_at = Column(DateTime, default=datetime.utcnow, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment="更新时间")

    # 索引
    __table_args__ = (
        Index('idx_model_config_type', 'model_type'),
        {'comment': '模型配置表'}
    )

    def __repr__(self) -> str:
        return f"<ModelConfig(id={self.id}, model={self.model_name}, type={self.model_type.value})>"


# ==================== 管道执行记录模型 ====================


class PipelineExecution(Base):
    """
    管道执行记录模型

    记录知识管道的执行历史和结果
    """

    __tablename__ = "pipeline_executions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    config = Column(JSON, nullable=False, comment="管道配置")
    input_files = Column(JSON, nullable=False, comment="输入文件列表")

    # 各阶段结果
    stage_results = Column(JSON, nullable=False, comment="各阶段执行结果")

    # 状态
    status = Column(SQLEnum(PipelineStatus), nullable=False, comment="执行状态")

    # 时间戳
    start_time = Column(DateTime, default=datetime.utcnow, comment="开始时间")
    end_time = Column(DateTime, nullable=True, comment="结束时间")

    # 错误信息
    error_message = Column(Text, nullable=True, comment="错误信息")

    # 统计信息
    total_items = Column(Integer, default=0, comment="处理的总项数")
    statistics = Column(JSON, nullable=True, comment="统计信息")

    # 索引
    __table_args__ = (
        Index('idx_pipeline_execution_status', 'status'),
        Index('idx_pipeline_start_time', 'start_time'),
        {'comment': '管道执行记录表'}
    )

    def __repr__(self) -> str:
        return f"<PipelineExecution(id={self.id}, status={self.status.value}, items={self.total_items})>"


# ==================== 规则反馈模型 ====================


class RuleFeedback(Base):
    """
    规则反馈模型

    记录用户对规则匹配结果的反馈
    """

    __tablename__ = "rule_feedbacks"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    rule_id = Column(String(20), ForeignKey('audit_rules.id'), nullable=False, comment="规则ID")
    is_true_positive = Column(Boolean, nullable=False, comment="是否为真阳性")
    case_id = Column(String(36), nullable=True, comment="案例ID")
    comment = Column(Text, nullable=True, comment="反馈备注")

    # 反馈者
    user_id = Column(Integer, nullable=False, comment="用户ID")
    created_at = Column(DateTime, default=datetime.utcnow, comment="反馈时间")

    # 索引
    __table_args__ = (
        Index('idx_rule_feedback_rule', 'rule_id'),
        Index('idx_rule_feedback_user', 'user_id'),
        Index('idx_rule_feedback_time', 'created_at'),
        {'comment': '规则反馈表'}
    )

    def __repr__(self) -> str:
        return f"<RuleFeedback(id={self.id}, rule={self.rule_id}, is_tp={self.is_true_positive})>"


# ==================== 模型训练记录模型 ====================


class ModelTraining(Base):
    """
    模型训练记录模型

    记录模型微调的训练历史
    """

    __tablename__ = "model_trainings"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    model_config_id = Column(String(36), ForeignKey('model_configs.id'), nullable=False, comment="模型配置ID")
    training_data_file = Column(String(255), nullable=False, comment="训练数据文件路径")

    # 训练状态
    status = Column(SQLEnum(PipelineStatus), nullable=False, comment="训练状态")

    # 时间戳
    start_time = Column(DateTime, default=datetime.utcnow, comment="开始时间")
    end_time = Column(DateTime, nullable=True, comment="结束时间")

    # 训练指标
    current_epoch = Column(Integer, default=0, comment="当前轮数")
    total_epochs = Column(Integer, nullable=False, comment="总轮数")
    metrics = Column(JSON, nullable=True, comment="训练指标（loss、accuracy等）")

    # 评估结果
    evaluation_result = Column(JSON, nullable=True, comment="评估结果")

    # 模型文件
    model_file = Column(String(255), nullable=True, comment="训练后的模型文件路径")

    # 错误信息
    error_message = Column(Text, nullable=True, comment="错误信息")

    # 索引
    __table_args__ = (
        Index('idx_model_training_status', 'status'),
        Index('idx_model_training_start_time', 'start_time'),
        {'comment': '模型训练记录表'}
    )

    def __repr__(self) -> str:
        return f"<ModelTraining(id={self.id}, status={self.status.value}, epoch={self.current_epoch}/{self.total_epochs})>"
