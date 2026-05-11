import os
import time
from typing import Any, Dict, List, Optional

import numpy as np

from app.services.model_manager import model_manager


class VectorModel:
    """向量模型 - 用于文本嵌入和相似度计算"""

    def __init__(self, model_name: str = "default"):
        self.model_name = model_name
        self.vector_dim = 768  # 默认向量维度
        self._initialize_model()

    def _initialize_model(self):
        """初始化向量模型"""
        # 模型管理器已经在导入时初始化
        pass

    def embed(self, text: str) -> List[float]:
        """生成文本的向量表示"""
        if not text:
            return [0.0] * self.vector_dim

        try:
            # 使用模型管理器获取向量
            embedding = model_manager.predict("sentence-transformer", text)

            if embedding is not None:
                return embedding
            else:
                # 使用模拟向量
                return self._generate_mock_embedding(text)
        except Exception as e:
            logger.info(f"生成向量失败: {e}")
            return self._generate_mock_embedding(text)

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """批量生成文本的向量表示"""
        embeddings = []
        for text in texts:
            embeddings.append(self.embed(text))
        return embeddings

    def calculate_similarity(self, vector1: List[float], vector2: List[float]) -> float:
        """计算两个向量的相似度"""
        try:
            vec1 = np.array(vector1)
            vec2 = np.array(vector2)

            # 计算余弦相似度
            dot_product = np.dot(vec1, vec2)
            norm1 = np.linalg.norm(vec1)
            norm2 = np.linalg.norm(vec2)

            if norm1 == 0 or norm2 == 0:
                return 0.0

            return float(dot_product / (norm1 * norm2))
        except Exception as e:
            logger.info(f"计算相似度失败: {e}")
            return 0.0

    def _generate_mock_embedding(self, text: str) -> List[float]:
        """生成模拟向量"""
        # 基于文本的哈希值生成固定长度的向量
        import hashlib

        hash_value = hashlib.md5(text.encode()).hexdigest()

        # 将哈希值转换为向量
        vector = []
        for i in range(0, len(hash_value), 2):
            if i + 1 < len(hash_value):
                value = int(hash_value[i : i + 2], 16) / 255.0 - 0.5
                vector.append(value)

        # 补齐到指定维度
        while len(vector) < self.vector_dim:
            vector.append(0.0)

        return vector[: self.vector_dim]

    def get_vector_dimension(self) -> int:
        """获取向量维度"""
        return self.vector_dim

    def is_available(self) -> bool:
        """检查模型是否可用"""
        return model_manager.is_model_available("sentence-transformer")


class VectorManager:
    """向量管理器 - 统一管理向量模型"""

    def __init__(self):
        self.models = {}
        self.default_model = None

    def get_model(self, model_name: str = "default") -> VectorModel:
        """获取指定的向量模型"""
        if model_name not in self.models:
            self.models[model_name] = VectorModel(model_name)
        return self.models[model_name]

    def embed(self, text: str, model_name: str = "default") -> List[float]:
        """生成文本的向量表示"""
        model = self.get_model(model_name)
        return model.embed(text)

    def embed_batch(self, texts: List[str], model_name: str = "default") -> List[List[float]]:
        """批量生成文本的向量表示"""
        model = self.get_model(model_name)
        return model.embed_batch(texts)

    def calculate_similarity(self, vector1: List[float], vector2: List[float]) -> float:
        """计算两个向量的相似度"""
        model = self.get_model()
        return model.calculate_similarity(vector1, vector2)

    def get_vector_dimension(self, model_name: str = "default") -> int:
        """获取向量维度"""
        model = self.get_model(model_name)
        return model.get_vector_dimension()

    def is_model_available(self, model_name: str = "default") -> bool:
        """检查模型是否可用"""
        model = self.get_model(model_name)
        return model.is_available()


# 全局向量管理器实例
vector_manager = VectorManager()
