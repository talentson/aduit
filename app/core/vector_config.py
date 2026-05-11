"""
向量配置管理模块
统一管理向量维度和embedding模型配置
"""

import os
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict
from app.core.logger import logger


class VectorConfig(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    """向量配置"""

    # 向量维度 - 统一使用Ollama embedding的维度
    # Ollama nomic-embed-text模型返回4096维向量
    VECTOR_DIM: int = 4096

    # Embedding模型配置
    EMBEDDING_MODEL_TYPE: str = "ollama"  # ollama, sentence-transformers
    EMBEDDING_MODEL_NAME: str = "nomic-embed-text"  # Ollama模型名称

    # Sentence Transformers配置(备用)
    SENTENCE_TRANSFORMER_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    SENTENCE_TRANSFORMER_DIM: int = 384

    # Ollama配置
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_EMBEDDING_MODEL: str = "qwen3-embedding:latest"
    OLLAMA_EMBEDDING_DIM: int = 4096

    # FAISS索引参数
    FAISS_NLIST: int = 100  # 聚类中心数量
    FAISS_NPROBE: int = 10  # 搜索时探测的聚类数量

    # 索引文件路径
    INDEX_DIR: str = "data/vector_index"
    INDEX_FILE: str = "knowledge_vectors.index"
    ID_MAP_FILE: str = "knowledge_vectors.id_map"
    METADATA_FILE: str = "knowledge_vectors.metadata.json"

    def validate_dimension(self) -> bool:
        """验证向量维度配置是否一致"""
        if self.EMBEDDING_MODEL_TYPE == "ollama":
            expected_dim = self.OLLAMA_EMBEDDING_DIM
            if self.VECTOR_DIM != expected_dim:
                logger.warning(
                    f"向量维度不匹配: VECTOR_DIM={self.VECTOR_DIM}, "
                    f"但Ollama embedding返回{expected_dim}维。正在修正..."
                )
                self.VECTOR_DIM = expected_dim
                return False
        elif self.EMBEDDING_MODEL_TYPE == "sentence-transformers":
            expected_dim = self.SENTENCE_TRANSFORMER_DIM
            if self.VECTOR_DIM != expected_dim:
                logger.warning(
                    f"向量维度不匹配: VECTOR_DIM={self.VECTOR_DIM}, "
                    f"但Sentence Transformer返回{expected_dim}维。正在修正..."
                )
                self.VECTOR_DIM = expected_dim
                return False

        logger.info(f"向量维度验证通过: {self.VECTOR_DIM}维")
        return True

    def get_embedding_dimension(self) -> int:
        """获取当前embedding模型的输出维度"""
        if self.EMBEDDING_MODEL_TYPE == "ollama":
            return self.OLLAMA_EMBEDDING_DIM
        elif self.EMBEDDING_MODEL_TYPE == "sentence-transformers":
            return self.SENTENCE_TRANSFORMER_DIM
        else:
            raise ValueError(f"未知的embedding模型类型: {self.EMBEDDING_MODEL_TYPE}")


# 全局向量配置实例
vector_config = VectorConfig()


def get_vector_config() -> VectorConfig:
    """获取向量配置实例"""
    # 验证维度配置
    vector_config.validate_dimension()
    return vector_config


def update_vector_dimension(new_dim: int):
    """更新向量维度配置"""
    global vector_config
    logger.info(f"更新向量维度: {vector_config.VECTOR_DIM} -> {new_dim}")
    vector_config.VECTOR_DIM = new_dim

    # 保存到环境变量
    os.environ["VECTOR_DIM"] = str(new_dim)
    logger.info(f"向量维度已更新为: {new_dim}")
