"""
FAISS向量索引服务
实现知识的向量嵌入和相似度检索
"""

import os
import json
import pickle
from typing import List, Dict, Any, Optional, Tuple
from pathlib import Path
import numpy as np
import faiss
from sentence_transformers import SentenceTransformer
from app.core.logger import logger
from app.core.vector_config import get_vector_config


class VectorIndexConfig:
    """向量索引配置"""

    def __init__(self):
        # 使用统一的向量配置
        vector_config = get_vector_config()

        self.VECTOR_DIM = vector_config.VECTOR_DIM
        self.EMBEDDING_MODEL_TYPE = vector_config.EMBEDDING_MODEL_TYPE
        self.EMBEDDING_MODEL_NAME = vector_config.EMBEDDING_MODEL_NAME

        # FAISS索引参数
        self.NLIST = vector_config.FAISS_NLIST
        self.NPROBE = vector_config.FAISS_NPROBE

        # 索引文件路径
        self.INDEX_DIR = Path(vector_config.INDEX_DIR)
        self.INDEX_FILE = vector_config.INDEX_FILE
        self.ID_MAP_FILE = vector_config.ID_MAP_FILE
        self.METADATA_FILE = vector_config.METADATA_FILE

        # 嵌入模型
        if self.EMBEDDING_MODEL_TYPE == "sentence-transformers":
            self.EMBEDDING_MODEL = vector_config.SENTENCE_TRANSFORMER_MODEL
        else:
            self.EMBEDDING_MODEL = self.EMBEDDING_MODEL_NAME


class FAISSVectorIndex:
    """FAISS向量索引管理器"""

    def __init__(self, config: Optional[VectorIndexConfig] = None):
        self.config = config or VectorIndexConfig()
        self.index: Optional[faiss.Index] = None
        self.id_map: Dict[str, int] = {}  # knowledge_id -> index_id
        self.reverse_map: Dict[int, str] = {}  # index_id -> knowledge_id
        self.embedding_model: Optional[SentenceTransformer] = None
        self._initialized = False

    async def initialize(self):
        """初始化向量索引"""
        logger.info("开始初始化FAISS向量索引...")

        # 创建索引目录
        self.config.INDEX_DIR.mkdir(parents=True, exist_ok=True)

        # 加载或创建索引
        index_path = self.config.INDEX_DIR / self.config.INDEX_FILE
        if index_path.exists():
            await self._load_index()
        else:
            await self._create_index()

        # 加载ID映射
        await self._load_id_map()

        # 延迟加载嵌入模型
        self._initialized = True
        logger.info(
            f"FAISS向量索引初始化完成，当前向量数量: {self.index.ntotal if self.index else 0}"
        )

    async def _create_index(self):
        """创建新的FAISS索引"""
        logger.info("创建新的FAISS索引...")

        # 创建量化器
        quantizer = faiss.IndexFlatL2(self.config.VECTOR_DIM)

        # 创建IVF索引
        self.index = faiss.IndexIVFFlat(
            quantizer, self.config.VECTOR_DIM, self.config.NLIST, faiss.METRIC_L2
        )

        # 保存空索引
        await self._save_index()
        logger.info("FAISS索引创建成功")

    async def _load_index(self):
        """加载已有的FAISS索引"""
        logger.info("加载已有的FAISS索引...")

        index_path = self.config.INDEX_DIR / self.config.INDEX_FILE
        self.index = faiss.read_index(str(index_path))

        logger.info(f"FAISS索引加载成功，向量数量: {self.index.ntotal}")

    async def _save_index(self):
        """保存FAISS索引"""
        if self.index is None:
            return

        index_path = self.config.INDEX_DIR / self.config.INDEX_FILE
        faiss.write_index(self.index, str(index_path))

        logger.debug(f"FAISS索引已保存: {index_path}")

    async def _load_id_map(self):
        """加载ID映射"""
        id_map_path = self.config.INDEX_DIR / self.config.ID_MAP_FILE

        if id_map_path.exists():
            with open(id_map_path, "rb") as f:
                data = pickle.load(f)
                self.id_map = data.get("id_map", {})
                self.reverse_map = data.get("reverse_map", {})

            logger.info(f"ID映射加载成功，映射数量: {len(self.id_map)}")

    async def _save_id_map(self):
        """保存ID映射"""
        id_map_path = self.config.INDEX_DIR / self.config.ID_MAP_FILE

        with open(id_map_path, "wb") as f:
            pickle.dump({"id_map": self.id_map, "reverse_map": self.reverse_map}, f)

        logger.debug(f"ID映射已保存: {id_map_path}")

    def _load_embedding_model(self):
        """延迟加载嵌入模型"""
        if self.embedding_model is None:
            if self.config.EMBEDDING_MODEL_TYPE == "ollama":
                # 使用Ollama进行嵌入，不需要加载本地模型
                logger.info(f"使用Ollama嵌入模型: {self.config.EMBEDDING_MODEL}")
            else:
                logger.info(
                    f"加载SentenceTransformer嵌入模型: {self.config.EMBEDDING_MODEL}"
                )
                self.embedding_model = SentenceTransformer(self.config.EMBEDDING_MODEL)
                logger.info("嵌入模型加载成功")

    async def generate_embedding(self, text: str) -> np.ndarray:
        """
        生成文本的向量嵌入

        Args:
            text: 输入文本

        Returns:
            向量嵌入
        """
        self._load_embedding_model()

        if self.config.EMBEDDING_MODEL_TYPE == "ollama":
            # 使用Ollama API生成嵌入
            import requests

            try:
                response = requests.post(
                    f"{self.config.OLLAMA_BASE_URL}/api/embeddings",
                    json={"model": self.config.EMBEDDING_MODEL, "prompt": text},
                    timeout=30,
                )
                response.raise_for_status()
                embedding = response.json()["embedding"]
                return np.array(embedding, dtype=np.float32)
            except Exception as e:
                logger.error(f"Ollama嵌入生成失败: {e}")
                # 返回零向量作为降级
                return np.zeros(self.config.VECTOR_DIM, dtype=np.float32)
        else:
            # 使用SentenceTransformer生成嵌入
            embedding = self.embedding_model.encode(text, convert_to_numpy=True)
            return embedding

    async def add_vector(
        self, knowledge_id: str, text: str, metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        添加向量到索引

        Args:
            knowledge_id: 知识ID
            text: 知识文本
            metadata: 元数据（可选）

        Returns:
            是否添加成功
        """
        if not self._initialized:
            await self.initialize()

        # 检查是否已存在
        if knowledge_id in self.id_map:
            logger.warning(f"知识ID {knowledge_id} 已存在，跳过添加")
            return False

        try:
            # 生成嵌入
            embedding = await self.generate_embedding(text)

            # 如果索引未训练，先训练
            if not self.index.is_trained:
                logger.info("索引未训练，开始训练...")
                # 需要至少NLIST个向量才能训练
                if self.index.ntotal < self.config.NLIST:
                    # 添加临时向量用于训练
                    temp_vectors = np.random.randn(
                        self.config.NLIST, self.config.VECTOR_DIM
                    ).astype("float32")
                    self.index.train(temp_vectors)
                else:
                    # 使用现有向量训练
                    self.index.train(embedding.reshape(1, -1))

            # 添加向量
            index_id = self.index.ntotal
            self.index.add(embedding.reshape(1, -1))

            # 更新ID映射
            self.id_map[knowledge_id] = index_id
            self.reverse_map[index_id] = knowledge_id

            # 保存索引和映射
            await self._save_index()
            await self._save_id_map()

            logger.info(f"向量添加成功: {knowledge_id}, index_id: {index_id}")
            return True

        except Exception as e:
            logger.error(f"添加向量失败: {e}")
            return False

    async def update_vector(
        self, knowledge_id: str, text: str, metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        更新向量（删除旧的，添加新的）

        Args:
            knowledge_id: 知识ID
            text: 新的知识文本
            metadata: 新的元数据

        Returns:
            是否更新成功
        """
        # FAISS不支持直接更新，需要删除后重新添加
        await self.delete_vector(knowledge_id)
        return await self.add_vector(knowledge_id, text, metadata)

    async def delete_vector(self, knowledge_id: str) -> bool:
        """
        删除向量（标记删除，不实际删除）

        Args:
            knowledge_id: 知识ID

        Returns:
            是否删除成功
        """
        if knowledge_id not in self.id_map:
            logger.warning(f"知识ID {knowledge_id} 不存在")
            return False

        # 从映射中删除
        index_id = self.id_map.pop(knowledge_id)
        self.reverse_map.pop(index_id, None)

        # 保存映射
        await self._save_id_map()

        logger.info(f"向量删除成功: {knowledge_id}")
        return True

    async def search(
        self, query: str, top_k: int = 10, min_similarity: float = 0.0
    ) -> List[Dict[str, Any]]:
        """
        搜索相似向量

        Args:
            query: 查询文本
            top_k: 返回数量
            min_similarity: 最小相似度阈值

        Returns:
            搜索结果列表
        """
        if not self._initialized:
            await self.initialize()

        if self.index.ntotal == 0:
            logger.warning("索引为空，无法搜索")
            return []

        try:
            # 生成查询向量
            query_embedding = await self.generate_embedding(query)

            # 设置搜索参数
            self.index.nprobe = self.config.NPROBE

            # 搜索
            distances, indices = self.index.search(
                query_embedding.reshape(1, -1), top_k
            )

            # 处理结果
            results = []
            for i, (distance, index_id) in enumerate(zip(distances[0], indices[0])):
                # 跳过无效索引
                if index_id == -1:
                    continue

                # 获取knowledge_id
                knowledge_id = self.reverse_map.get(int(index_id))
                if knowledge_id is None:
                    continue

                # 计算相似度（将L2距离转换为相似度）
                similarity = 1.0 / (1.0 + distance)

                # 过滤低相似度结果
                if similarity < min_similarity:
                    continue

                results.append(
                    {
                        "knowledge_id": knowledge_id,
                        "similarity": float(similarity),
                        "distance": float(distance),
                        "rank": i + 1,
                    }
                )

            logger.info(f"搜索完成，返回 {len(results)} 个结果")
            return results

        except Exception as e:
            logger.error(f"搜索失败: {e}")
            return []

    async def search_by_vector(
        self, embedding: np.ndarray, top_k: int = 10, min_similarity: float = 0.0
    ) -> List[Dict[str, Any]]:
        """
        通过向量搜索相似向量

        Args:
            embedding: 查询向量
            top_k: 返回数量
            min_similarity: 最小相似度阈值

        Returns:
            搜索结果列表
        """
        if not self._initialized:
            await self.initialize()

        if self.index.ntotal == 0:
            logger.warning("索引为空，无法搜索")
            return []

        try:
            # 设置搜索参数
            self.index.nprobe = self.config.NPROBE

            # 搜索
            distances, indices = self.index.search(embedding.reshape(1, -1), top_k)

            # 处理结果
            results = []
            for i, (distance, index_id) in enumerate(zip(distances[0], indices[0])):
                if index_id == -1:
                    continue

                knowledge_id = self.reverse_map.get(int(index_id))
                if knowledge_id is None:
                    continue

                similarity = 1.0 / (1.0 + distance)

                if similarity < min_similarity:
                    continue

                results.append(
                    {
                        "knowledge_id": knowledge_id,
                        "similarity": float(similarity),
                        "distance": float(distance),
                        "rank": i + 1,
                    }
                )

            return results

        except Exception as e:
            logger.error(f"向量搜索失败: {e}")
            return []

    async def get_stats(self) -> Dict[str, Any]:
        """获取索引统计信息"""
        if not self._initialized:
            await self.initialize()

        return {
            "total_vectors": self.index.ntotal if self.index else 0,
            "vector_dim": self.config.VECTOR_DIM,
            "is_trained": self.index.is_trained if self.index else False,
            "nlist": self.config.NLIST,
            "nprobe": self.config.NPROBE,
            "id_map_size": len(self.id_map),
        }

    async def clear(self):
        """清空索引"""
        logger.warning("清空FAISS索引...")

        # 重新创建索引
        await self._create_index()

        # 清空映射
        self.id_map.clear()
        self.reverse_map.clear()
        await self._save_id_map()

        logger.info("FAISS索引已清空")


# 全局向量索引实例
_vector_index: Optional[FAISSVectorIndex] = None


async def get_vector_index() -> FAISSVectorIndex:
    """获取向量索引实例"""
    global _vector_index

    if _vector_index is None:
        _vector_index = FAISSVectorIndex()
        await _vector_index.initialize()

    return _vector_index


if __name__ == "__main__":
    import asyncio

    async def test_vector_index():
        """测试向量索引功能"""
        index = await get_vector_index()

        # 测试添加向量
        await index.add_vector("test-1", "这是一个测试文本，用于验证向量索引功能")
        await index.add_vector("test-2", "另一个测试文本，内容不同")

        # 测试搜索
        results = await index.search("测试文本", top_k=5)
        logger.info(f"搜索结果: {results}")

        # 测试统计
        stats = await index.get_stats()
        logger.info(f"索引统计: {stats}")

    asyncio.run(test_vector_index())
