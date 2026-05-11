import json
import os
import pickle
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np


class VectorDatabase:
    """向量数据库 - 用于存储和检索向量嵌入"""

    def __init__(self, db_path: str = "vector_db"):
        self.db_path = db_path
        self.vectors = {}
        self.metadata = {}
        self.index = {}
        self._initialize_db()

    def _initialize_db(self):
        """初始化数据库"""
        # 创建数据库目录
        Path(self.db_path).mkdir(parents=True, exist_ok=True)

        # 加载现有数据
        self._load_data()

    def _load_data(self):
        """加载现有数据"""
        vectors_file = os.path.join(self.db_path, "vectors.pkl")
        metadata_file = os.path.join(self.db_path, "metadata.pkl")
        index_file = os.path.join(self.db_path, "index.pkl")

        if os.path.exists(vectors_file):
            try:
                with open(vectors_file, "rb") as f:
                    self.vectors = pickle.load(f)
            except Exception as e:
                logger.info(f"加载向量数据失败: {e}")

        if os.path.exists(metadata_file):
            try:
                with open(metadata_file, "rb") as f:
                    self.metadata = pickle.load(f)
            except Exception as e:
                logger.info(f"加载元数据失败: {e}")

        if os.path.exists(index_file):
            try:
                with open(index_file, "rb") as f:
                    self.index = pickle.load(f)
            except Exception as e:
                logger.info(f"加载索引失败: {e}")

    def _save_data(self):
        """保存数据"""
        vectors_file = os.path.join(self.db_path, "vectors.pkl")
        metadata_file = os.path.join(self.db_path, "metadata.pkl")
        index_file = os.path.join(self.db_path, "index.pkl")

        try:
            with open(vectors_file, "wb") as f:
                pickle.dump(self.vectors, f)
        except Exception as e:
            logger.info(f"保存向量数据失败: {e}")

        try:
            with open(metadata_file, "wb") as f:
                pickle.dump(self.metadata, f)
        except Exception as e:
            logger.info(f"保存元数据失败: {e}")

        try:
            with open(index_file, "wb") as f:
                pickle.dump(self.index, f)
        except Exception as e:
            logger.info(f"保存索引失败: {e}")

    def add_vector(
        self, vector_id: str, vector: List[float], metadata: Optional[Dict[str, Any]] = None
    ):
        """添加向量"""
        self.vectors[vector_id] = vector
        if metadata:
            self.metadata[vector_id] = metadata
        self._update_index(vector_id, vector)
        self._save_data()

    def add_vectors(
        self, vectors: Dict[str, List[float]], metadata: Optional[Dict[str, Dict[str, Any]]] = None
    ):
        """批量添加向量"""
        for vector_id, vector in vectors.items():
            self.vectors[vector_id] = vector
            if metadata and vector_id in metadata:
                self.metadata[vector_id] = metadata[vector_id]
            self._update_index(vector_id, vector)
        self._save_data()

    def get_vector(self, vector_id: str) -> Optional[List[float]]:
        """获取向量"""
        return self.vectors.get(vector_id)

    def get_metadata(self, vector_id: str) -> Optional[Dict[str, Any]]:
        """获取元数据"""
        return self.metadata.get(vector_id)

    def delete_vector(self, vector_id: str):
        """删除向量"""
        if vector_id in self.vectors:
            del self.vectors[vector_id]
        if vector_id in self.metadata:
            del self.metadata[vector_id]
        if vector_id in self.index:
            del self.index[vector_id]
        self._save_data()

    def search(self, query_vector: List[float], top_k: int = 5) -> List[Tuple[str, float]]:
        """搜索相似向量"""
        if not self.vectors:
            return []

        # 计算相似度
        similarities = []
        for vector_id, vector in self.vectors.items():
            try:
                similarity = self._calculate_similarity(query_vector, vector)
                similarities.append((vector_id, similarity))
            except Exception as e:
                logger.info(f"计算相似度失败: {e}")

        # 按相似度排序
        similarities.sort(key=lambda x: x[1], reverse=True)

        return similarities[:top_k]

    def search_with_metadata(
        self, query_vector: List[float], top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """搜索相似向量并返回元数据"""
        results = []
        similar_vectors = self.search(query_vector, top_k)

        for vector_id, similarity in similar_vectors:
            item = {
                "vector_id": vector_id,
                "similarity": similarity,
                "vector": self.vectors.get(vector_id),
                "metadata": self.metadata.get(vector_id, {}),
            }
            results.append(item)

        return results

    def _calculate_similarity(self, vector1: List[float], vector2: List[float]) -> float:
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

    def _update_index(self, vector_id: str, vector: List[float]):
        """更新索引"""
        # 简单的索引实现，实际应用中可以使用更高效的索引结构
        self.index[vector_id] = vector

    def get_stats(self) -> Dict[str, Any]:
        """获取数据库统计信息"""
        return {
            "vector_count": len(self.vectors),
            "metadata_count": len(self.metadata),
            "index_size": len(self.index),
            "db_path": self.db_path,
        }

    def clear(self):
        """清空数据库"""
        self.vectors.clear()
        self.metadata.clear()
        self.index.clear()
        self._save_data()


class RerankDatabase:
    """重排序数据库 - 用于存储和管理重排序模型和结果"""

    def __init__(self, db_path: str = "rerank_db"):
        self.db_path = db_path
        self.rerank_results = {}
        self.model_configs = {}
        self._initialize_db()

    def _initialize_db(self):
        """初始化数据库"""
        # 创建数据库目录
        Path(self.db_path).mkdir(parents=True, exist_ok=True)

        # 加载现有数据
        self._load_data()

    def _load_data(self):
        """加载现有数据"""
        results_file = os.path.join(self.db_path, "rerank_results.pkl")
        configs_file = os.path.join(self.db_path, "model_configs.pkl")

        if os.path.exists(results_file):
            try:
                with open(results_file, "rb") as f:
                    self.rerank_results = pickle.load(f)
            except Exception as e:
                logger.info(f"加载重排序结果失败: {e}")

        if os.path.exists(configs_file):
            try:
                with open(configs_file, "rb") as f:
                    self.model_configs = pickle.load(f)
            except Exception as e:
                logger.info(f"加载模型配置失败: {e}")

    def _save_data(self):
        """保存数据"""
        results_file = os.path.join(self.db_path, "rerank_results.pkl")
        configs_file = os.path.join(self.db_path, "model_configs.pkl")

        try:
            with open(results_file, "wb") as f:
                pickle.dump(self.rerank_results, f)
        except Exception as e:
            logger.info(f"保存重排序结果失败: {e}")

        try:
            with open(configs_file, "wb") as f:
                pickle.dump(self.model_configs, f)
        except Exception as e:
            logger.info(f"保存模型配置失败: {e}")

    def save_rerank_result(
        self, query: str, results: List[Tuple[str, float]], model_name: str = "default"
    ):
        """保存重排序结果"""
        result_id = self._generate_result_id(query, model_name)
        self.rerank_results[result_id] = {
            "query": query,
            "results": results,
            "model_name": model_name,
            "timestamp": time.time(),
        }
        self._save_data()
        return result_id

    def get_rerank_result(self, result_id: str) -> Optional[Dict[str, Any]]:
        """获取重排序结果"""
        return self.rerank_results.get(result_id)

    def get_rerank_results_by_query(
        self, query: str, model_name: str = "default"
    ) -> List[Dict[str, Any]]:
        """根据查询获取重排序结果"""
        results = []
        for result_id, data in self.rerank_results.items():
            if data.get("query") == query and data.get("model_name") == model_name:
                results.append(data)
        # 按时间排序
        results.sort(key=lambda x: x.get("timestamp", 0), reverse=True)
        return results

    def save_model_config(self, model_name: str, config: Dict[str, Any]):
        """保存模型配置"""
        self.model_configs[model_name] = {"config": config, "timestamp": time.time()}
        self._save_data()

    def get_model_config(self, model_name: str) -> Optional[Dict[str, Any]]:
        """获取模型配置"""
        config_data = self.model_configs.get(model_name)
        if config_data:
            return config_data.get("config")
        return None

    def delete_rerank_result(self, result_id: str):
        """删除重排序结果"""
        if result_id in self.rerank_results:
            del self.rerank_results[result_id]
            self._save_data()

    def delete_model_config(self, model_name: str):
        """删除模型配置"""
        if model_name in self.model_configs:
            del self.model_configs[model_name]
            self._save_data()

    def _generate_result_id(self, query: str, model_name: str) -> str:
        """生成结果ID"""
        import hashlib

        hash_input = f"{query}_{model_name}_{time.time()}"
        return hashlib.md5(hash_input.encode()).hexdigest()

    def get_stats(self) -> Dict[str, Any]:
        """获取数据库统计信息"""
        return {
            "rerank_result_count": len(self.rerank_results),
            "model_config_count": len(self.model_configs),
            "db_path": self.db_path,
        }

    def clear(self):
        """清空数据库"""
        self.rerank_results.clear()
        self.model_configs.clear()
        self._save_data()


class VectorRerankManager:
    """向量和重排序管理器"""

    def __init__(self, vector_db_path: str = "vector_db", rerank_db_path: str = "rerank_db"):
        self.vector_db = VectorDatabase(vector_db_path)
        self.rerank_db = RerankDatabase(rerank_db_path)

    def add_vector(
        self, vector_id: str, vector: List[float], metadata: Optional[Dict[str, Any]] = None
    ):
        """添加向量"""
        return self.vector_db.add_vector(vector_id, vector, metadata)

    def add_vectors(
        self, vectors: Dict[str, List[float]], metadata: Optional[Dict[str, Dict[str, Any]]] = None
    ):
        """批量添加向量"""
        return self.vector_db.add_vectors(vectors, metadata)

    def search_vectors(self, query_vector: List[float], top_k: int = 5) -> List[Dict[str, Any]]:
        """搜索相似向量"""
        return self.vector_db.search_with_metadata(query_vector, top_k)

    def save_rerank_result(
        self, query: str, results: List[Tuple[str, float]], model_name: str = "default"
    ):
        """保存重排序结果"""
        return self.rerank_db.save_rerank_result(query, results, model_name)

    def get_rerank_result(self, result_id: str) -> Optional[Dict[str, Any]]:
        """获取重排序结果"""
        return self.rerank_db.get_rerank_result(result_id)

    def save_model_config(self, model_name: str, config: Dict[str, Any]):
        """保存模型配置"""
        return self.rerank_db.save_model_config(model_name, config)

    def get_model_config(self, model_name: str) -> Optional[Dict[str, Any]]:
        """获取模型配置"""
        return self.rerank_db.get_model_config(model_name)

    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        return {"vector_db": self.vector_db.get_stats(), "rerank_db": self.rerank_db.get_stats()}

    def clear(self):
        """清空所有数据"""
        self.vector_db.clear()
        self.rerank_db.clear()


# 全局向量和重排序管理器实例
vector_rerank_manager = VectorRerankManager()
