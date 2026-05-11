"""
模型配置管理器
根据不同任务类型使用不同的模型
"""

import os
from enum import Enum
from typing import Dict, Optional
from app.core.logger import logger
from app.core.settings import settings



class TaskType(Enum):
    """任务类型"""
    DOCUMENT_GENERATION = "document_generation"  # 文档生成
    PROFESSIONAL_ANALYSIS = "professional_analysis"  # 专业分析
    PROFESSIONAL_QA = "professional_qa"  # 专业问答
    EMBEDDING = "embedding"  # 向量嵌入


class ModelConfigManager:
    """模型配置管理器"""

    # 模型配置
    MODEL_CONFIGS = {
        TaskType.DOCUMENT_GENERATION: {
            "model": "qwen2.5:3b",  # 更快的基座模型
            "max_tokens": 4096,
            "temperature": 0.7,
            "timeout": 60,
            "description": "文档生成使用快速模型"
        },
        TaskType.PROFESSIONAL_ANALYSIS: {
            "model": "audit-assistant-v6:latest",  # 微调大模型
            "max_tokens": 8192,
            "temperature": 0.3,
            "timeout": 120,
            "description": "专业分析使用微调模型"
        },
        TaskType.PROFESSIONAL_QA: {
            "model": "audit-assistant-v6:latest",  # 微调大模型
            "max_tokens": 4096,
            "temperature": 0.5,
            "timeout": 90,
            "description": "专业问答使用微调模型"
        },
        TaskType.EMBEDDING: {
            "model": "nomic-embed-text",  # 向量模型
            "dimensions": 768,  # 向量维度
            "description": "向量嵌入使用nomic模型"
        }
    }

    # Ollama配置
    OLLAMA_BASE_URL = settings.OLLAMA_BASE_URL

    @classmethod
    def get_model_for_task(cls, task_type: TaskType) -> Dict:
        """获取指定任务的模型配置"""
        config = cls.MODEL_CONFIGS.get(task_type)
        if not config:
            raise ValueError(f"Unknown task type: {task_type}")

        return {
            "base_url": cls.OLLAMA_BASE_URL,
            **config
        }

    @classmethod
    def get_document_generation_model(cls) -> str:
        """获取文档生成模型"""
        return cls.MODEL_CONFIGS[TaskType.DOCUMENT_GENERATION]["model"]

    @classmethod
    def get_professional_analysis_model(cls) -> str:
        """获取专业分析模型"""
        return cls.MODEL_CONFIGS[TaskType.PROFESSIONAL_ANALYSIS]["model"]

    @classmethod
    def get_professional_qa_model(cls) -> str:
        """获取专业问答模型"""
        return cls.MODEL_CONFIGS[TaskType.PROFESSIONAL_QA]["model"]

    @classmethod
    def get_embedding_model(cls) -> str:
        """获取向量嵌入模型"""
        return cls.MODEL_CONFIGS[TaskType.EMBEDDING]["model"]

    @classmethod
    def get_embedding_dimensions(cls) -> int:
        """获取向量维度"""
        return cls.MODEL_CONFIGS[TaskType.EMBEDDING]["dimensions"]

    @classmethod
    def get_all_configs(cls) -> Dict:
        """获取所有模型配置"""
        return {
            task_type.value: {
                "ollama_base_url": cls.OLLAMA_BASE_URL,
                **config
            }
            for task_type, config in cls.MODEL_CONFIGS.items()
        }

    @classmethod
    def print_config(cls):
        """打印配置信息"""
        logger.info("=" * 60)
        logger.info("模型配置信息")
        logger.info("=" * 60)
        logger.info(f"Ollama地址: {cls.OLLAMA_BASE_URL}")
        print()

        for task_type, config in cls.MODEL_CONFIGS.items():
            logger.info(f"{task_type.value}:")
            logger.info(f"  模型: {config.get('model')}")
            logger.info(f"  说明: {config.get('description')}")
            if 'max_tokens' in config:
                logger.info(f"  最大Token: {config['max_tokens']}")
            if 'temperature' in config:
                logger.info(f"  温度: {config['temperature']}")
            if 'timeout' in config:
                logger.info(f"  超时: {config['timeout']}s")
            if 'dimensions' in config:
                logger.info(f"  向量维度: {config['dimensions']}")
            print()

        logger.info("=" * 60)
# 使用示例
if __name__ == "__main__":
    # 打印配置
    ModelConfigManager.print_config()

    # 获取特定任务的模型
    logger.info("\n文档生成模型:", ModelConfigManager.get_document_generation_model())
    logger.info("专业分析模型:", ModelConfigManager.get_professional_analysis_model())
    logger.info("向量模型:", ModelConfigManager.get_embedding_model())
    logger.info("向量维度:", ModelConfigManager.get_embedding_dimensions())