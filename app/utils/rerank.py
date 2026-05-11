import os
import time
from typing import Any, Dict, List, Tuple

import numpy as np

from app.services.model_manager import model_manager


class RerankModel:
    """重排序模型 - 用于对搜索结果进行重新排序"""

    def __init__(self, model_name: str = "default"):
        self.model_name = model_name
        self._initialize_model()

    def _initialize_model(self):
        """初始化重排序模型"""
        # 模型管理器已经在导入时初始化
        pass

    def rerank(self, query: str, documents: List[str], top_k: int = 5) -> List[Tuple[str, float]]:
        """对文档进行重排序"""
        if not documents:
            return []

        try:
            # 使用模型管理器获取重排序结果
            pairs = [(query, doc) for doc in documents]
            scores = model_manager.predict("cross-encoder", pairs)

            if scores is not None:
                # 按分数排序
                doc_score_pairs = list(zip(documents, scores))
                doc_score_pairs.sort(key=lambda x: x[1], reverse=True)
                return doc_score_pairs[:top_k]
            else:
                # 使用基于关键词匹配的重排序
                return self._keyword_based_rerank(query, documents, top_k)
        except Exception as e:
            logger.info(f"重排序失败: {e}")
            return self._keyword_based_rerank(query, documents, top_k)

    def _keyword_based_rerank(
        self, query: str, documents: List[str], top_k: int = 5
    ) -> List[Tuple[str, float]]:
        """基于关键词匹配的重排序"""
        query_keywords = set(query.lower().split())
        doc_score_pairs = []

        for doc in documents:
            doc_keywords = set(doc.lower().split())
            # 计算关键词匹配度
            common_keywords = query_keywords.intersection(doc_keywords)
            score = len(common_keywords) / (len(query_keywords) + 1e-10)
            doc_score_pairs.append((doc, score))

        # 按分数排序
        doc_score_pairs.sort(key=lambda x: x[1], reverse=True)

        return doc_score_pairs[:top_k]

    def rerank_with_metadata(
        self, query: str, items: List[Dict[str, Any]], top_k: int = 5, content_key: str = "content"
    ) -> List[Dict[str, Any]]:
        """对带元数据的项目进行重排序"""
        if not items:
            return []

        # 提取内容
        documents = [item.get(content_key, "") for item in items]

        # 重排序
        reranked = self.rerank(query, documents, top_k)

        # 重建结果
        result = []
        for doc, score in reranked:
            # 找到对应的项目
            for item in items:
                if item.get(content_key) == doc:
                    item["score"] = score
                    result.append(item)
                    break

        return result

    def is_available(self) -> bool:
        """检查模型是否可用"""
        return model_manager.is_model_available("cross-encoder")


class RerankManager:
    """重排序管理器 - 统一管理重排序服务"""

    def __init__(self):
        self.models = {}

    def get_model(self, model_name: str = "default") -> RerankModel:
        """获取指定的重排序模型"""
        if model_name not in self.models:
            self.models[model_name] = RerankModel(model_name)
        return self.models[model_name]

    def rerank(
        self, query: str, documents: List[str], top_k: int = 5, model_name: str = "default"
    ) -> List[Tuple[str, float]]:
        """对文档进行重排序"""
        model = self.get_model(model_name)
        return model.rerank(query, documents, top_k)

    def rerank_with_metadata(
        self,
        query: str,
        items: List[Dict[str, Any]],
        top_k: int = 5,
        content_key: str = "content",
        model_name: str = "default",
    ) -> List[Dict[str, Any]]:
        """对带元数据的项目进行重排序"""
        model = self.get_model(model_name)
        return model.rerank_with_metadata(query, items, top_k, content_key)

    def is_model_available(self, model_name: str = "default") -> bool:
        """检查模型是否可用"""
        model = self.get_model(model_name)
        return model.is_available()


# 全局重排序管理器实例
rerank_manager = RerankManager()
