"""
扩展的模型配置
支持Qwen3-8B模型和QLoRA微调
"""

from dataclasses import dataclass, field
from typing import List, Dict, Any
from enum import Enum

from app.core.logger import logger


class ModelSize(str, Enum):
    """模型大小枚举"""
    # Qwen2系列
    QWEN2_7B = "Qwen/Qwen2-7B-Instruct"
    QWEN2_1_8B = "Qwen/Qwen2-1.8B-Instruct"
    QWEN2_4B = "Qwen/Qwen2-4B-Instruct"
    
    # Qwen3系列（新增）
    QWEN3_8B = "Qwen/Qwen3-8B"


class QuantizationType(str, Enum):
    """量化类型枚举"""
    NONE = "none"
    BIT4 = "4bit"  # 4位量化
    BIT8 = "8bit"  # 8位量化


@dataclass
class LoRAConfig:
    """
    LoRA配置
    
    针对不同模型大小有不同的推荐参数：
    - Qwen2-7B: rank=64, alpha=16
    - Qwen3-8B: rank=128, alpha=32
    """
    rank: int = 128  # LoRA秩，Qwen3-8B推荐128
    alpha: int = 32  # LoRA缩放系数，Qwen3-8B推荐32
    dropout: float = 0.05
    
    # LoRA目标模块
    # Qwen2和Qwen3的模块名称相同
    target_modules: List[str] = field(default_factory=lambda: [
        "q_proj", "k_proj", "v_proj", "o_proj",
        "gate_proj", "up_proj", "down_proj"
    ])
    
    bias: str = "none"
    task_type: str = "CAUSAL_LM"
    inference_mode: bool = False

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "rank": self.rank,
            "alpha": self.alpha,
            "dropout": self.dropout,
            "target_modules": self.target_modules,
            "bias": self.bias,
            "task_type": self.task_type,
            "inference_mode": self.inference_mode,
        }

    @classmethod
    def for_qwen2_7b(cls) -> 'LoRAConfig':
        """为Qwen2-7B创建推荐配置"""
        return cls(
            rank=64,
            alpha=16,
            dropout=0.05,
            target_modules=[
                "q_proj", "k_proj", "v_proj", "o_proj",
                "gate_proj", "up_proj", "down_proj"
            ]
        )

    @classmethod
    def for_qwen3_8b(cls) -> 'LoRAConfig':
        """为Qwen3-8B创建推荐配置"""
        return cls(
            rank=128,
            alpha=32,
            dropout=0.05,
            target_modules=[
                "q_proj", "k_proj", "v_proj", "o_proj",
                "gate_proj", "up_proj", "down_proj"
            ]
        )


@dataclass
class QLoRAConfig:
    """
    QLoRA配置（量化LoRA）
    
    结合4位量化和LoRA，大幅降低内存占用
    """
    # 量化配置
    quantization_type: QuantizationType = QuantizationType.BIT4
    compute_dtype: str = "float16"  # 计算数据类型
    quant_storage_dtype: str = "uint8"  # 量化存储数据类型
    
    # 双量化配置
    use_double_quant: bool = True  # 是否使用双量化
    quant_method: str = "bitsandbytes"  # 量化方法
    
    # LoRA配置
    lora_config: LoRAConfig = field(default_factory=LoRAConfig)
    
    # 其他优化
    use_gradient_checkpointing: bool = True  # 梯度检查点
    use_flash_attention: bool = False  # Flash Attention（如果支持）

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "quantization_type": self.quantization_type.value,
            "compute_dtype": self.compute_dtype,
            "quant_storage_dtype": self.quant_storage_dtype,
            "use_double_quant": self.use_double_quant,
            "quant_method": self.quant_method,
            "lora_config": self.lora_config.to_dict(),
            "use_gradient_checkpointing": self.use_gradient_checkpointing,
            "use_flash_attention": self.use_flash_attention,
        }

    @classmethod
    def for_qwen3_8b(cls) -> 'QLoRAConfig':
        """为Qwen3-8B创建推荐QLoRA配置"""
        return cls(
            quantization_type=QuantizationType.BIT4,
            compute_dtype="float16",
            quant_storage_dtype="uint8",
            use_double_quant=True,
            quant_method="bitsandbytes",
            lora_config=LoRAConfig.for_qwen3_8b(),
            use_gradient_checkpointing=True,
            use_flash_attention=False
        )


@dataclass
class TrainingConfig:
    """
    训练配置
    
    针对不同模型大小有不同的推荐参数：
    - Qwen2-7B: batch_size=8, epochs=15, max_seq_length=2048
    - Qwen3-8B: batch_size=4, epochs=20, max_seq_length=32768
    """
    base_model: str = ModelSize.QWEN3_8B.value  # 默认使用Qwen3-8B
    output_dir: str = "models/audit-lora"
    logging_dir: str = "logs/audit-lora"

    # 训练参数
    batch_size: int = 4  # Qwen3-8B推荐4
    gradient_accumulation_steps: int = 4
    learning_rate: float = 2e-4  # Qwen3-8B推荐2e-4
    num_train_epochs: int = 20  # Qwen3-8B推荐20
    max_seq_length: int = 32768  # Qwen3支持32K上下文
    max_grad_norm: float = 0.5

    # 日志和保存
    logging_steps: int = 10
    save_steps: int = 100
    eval_steps: int = 100
    warmup_steps: int = 100

    # 学习率调度器
    lr_scheduler_type: str = "cosine"
    save_total_limit: int = 3
    val_size: float = 0.1

    # 混合精度训练
    fp16: bool = True
    bf16: bool = False  # BFloat16（推荐用于新硬件）
    ddp_find_unused_parameters: bool = False

    # LoRA配置
    use_lora: bool = True
    lora_config: LoRAConfig = field(default_factory=LoRAConfig)
    
    # QLoRA配置
    use_qlora: bool = False
    qlora_config: QLoRAConfig = field(default_factory=QLoRAConfig)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        config = {
            "base_model": self.base_model,
            "output_dir": self.output_dir,
            "logging_dir": self.logging_dir,
            "batch_size": self.batch_size,
            "gradient_accumulation_steps": self.gradient_accumulation_steps,
            "learning_rate": self.learning_rate,
            "num_train_epochs": self.num_train_epochs,
            "max_seq_length": self.max_seq_length,
            "max_grad_norm": self.max_grad_norm,
            "logging_steps": self.logging_steps,
            "save_steps": self.save_steps,
            "eval_steps": self.eval_steps,
            "warmup_steps": self.warmup_steps,
            "lr_scheduler_type": self.lr_scheduler_type,
            "save_total_limit": self.save_total_limit,
            "val_size": self.val_size,
            "fp16": self.fp16,
            "bf16": self.bf16,
            "ddp_find_unused_parameters": self.ddp_find_unused_parameters,
            "use_lora": self.use_lora,
            "use_qlora": self.use_qlora,
        }
        
        if self.use_lora and not self.use_qlora:
            config["lora_config"] = self.lora_config.to_dict()
        
        if self.use_qlora:
            config["qlora_config"] = self.qlora_config.to_dict()
        
        return config

    @classmethod
    def for_qwen2_7b(cls) -> 'TrainingConfig':
        """为Qwen2-7B创建推荐配置"""
        return cls(
            base_model=ModelSize.QWEN2_7B.value,
            batch_size=8,
            learning_rate=3e-4,
            num_train_epochs=15,
            max_seq_length=2048,
            use_lora=True,
            use_qlora=False,
            lora_config=LoRAConfig.for_qwen2_7b()
        )

    @classmethod
    def for_qwen3_8b(cls, use_qlora: bool = False) -> 'TrainingConfig':
        """
        为Qwen3-8B创建推荐配置
        
        Args:
            use_qlora: 是否使用QLoRA（推荐True以节省内存）
        """
        config = cls(
            base_model=ModelSize.QWEN3_8B.value,
            batch_size=4,
            learning_rate=2e-4,
            num_train_epochs=20,
            max_seq_length=32768,  # Qwen3支持32K上下文
            use_lora=True,
            use_qlora=use_qlora,
            lora_config=LoRAConfig.for_qwen3_8b()
        )
        
        if use_qlora:
            config.qlora_config = QLoRAConfig.for_qwen3_8b()
        
        return config


def get_model_config(model_type: str = "qwen3-8b", use_qlora: bool = False) -> TrainingConfig:
    """
    获取模型配置的便捷函数
    
    Args:
        model_type: 模型类型（"qwen2-7b", "qwen3-8b"）
        use_qlora: 是否使用QLoRA
    
    Returns:
        TrainingConfig: 训练配置
    """
    if model_type.lower() == "qwen2-7b":
        return TrainingConfig.for_qwen2_7b()
    elif model_type.lower() == "qwen3-8b":
        return TrainingConfig.for_qwen3_8b(use_qlora=use_qlora)
    else:
        logger.warning(f"Unknown model type: {model_type}, using Qwen3-8B")
        return TrainingConfig.for_qwen3_8b(use_qlora=use_qlora)
