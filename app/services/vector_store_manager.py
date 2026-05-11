"""
向量存储管理器 - FAISS统一接口
统一使用FAISS向量存储，提供统一接口
"""

import os
from typing import Any, Dict, List, Optional

import numpy as np
from app.core.logger import logger

from app.core.vector_config import get_vector_config


class VectorStoreManager:
    """向量存储管理器 - FAISS统一接口"""

    _instance = None
    _lock = __import__('threading').Lock()

    def __init__(self, engine: str = "faiss"):
        """
        初始化向量存储管理器

        Args:
            engine: 向量存储引擎类型（已废弃，统一使用FAISS）
        """
        self.engine = "faiss"
        self._store = None
        self._config = get_vector_config()
        self._init_store()

    def _init_store(self):
        """初始化底层向量存储"""
        try:
            from app.services.vector_store import FAISSVectorStore
from app.core.logger import logger
# logger migrated to app.core.logger
            persist_dir = os.path.join(self._config.INDEX_DIR, "faiss_store")
            self._store = FAISSVectorStore(persist_dir=persist_dir)
            logger.info(f"VectorStoreManager: 使用FAISS引擎(FAISSVectorStore), 维度={self._config.VECTOR_DIM}")
        except Exception as e:
            logger.error(f"FAISS向量存储初始化失败: {e}")
            self._store = None

    @property
    def dimension(self) -> int:
        """获取向量维度"""
        return self._config.VECTOR_DIM

    async def add_vectors(
        self,
        ids: List[str],
        vectors: np.ndarray,
        metadata: Optional[List[Dict[str, Any]]] = None,
    ) -> bool:
        """添加向量到索引"""
        if self._store is None:
            logger.error("向量存储未初始化")
            return False

        if vectors.ndim == 2 and vectors.shape[1] != self._config.VECTOR_DIM:
            raise ValueError(
                f"向量维度不匹配: 期望{self._config.VECTOR_DIM}维, "
                f"实际{vectors.shape[1]}维"
            )

        try:
            documents = [meta.get("document", "") if meta else "" for meta in (metadata or [])]
            metadatas = metadata or [{}] * len(ids)
            embeddings = [vec.tolist() for vec in vectors]
            await self._store.add_vectors(ids, embeddings, documents, metadatas)
            return True
        except Exception as e:
            logger.error(f"添加向量失败: {e}")
            return False

    async def search(
        self,
        query_vector: np.ndarray,
        top_k: int = 10,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """向量相似度搜索"""
        if self._store is None:
            return []

        if query_vector.ndim == 1 and len(query_vector) != self._config.VECTOR_DIM:
            raise ValueError(
                f"查询向量维度不匹配: 期望{self._config.VECTOR_DIM}维, "
                f"实际{len(query_vector)}维"
            )

        try:
            results = await self._store.search(query_vector.tolist(), top_k, filters)
            return results or []
        except Exception as e:
            logger.error(f"向量搜索失败: {e}")
            return []

    async def delete(self, ids: List[str]) -> bool:
        """删除向量"""
        if self._store is None:
            return False

        try:
            await self._store.delete_vectors(ids)
            return True
        except Exception as e:
            logger.error(f"删除向量失败: {e}")
            return False

    def get_stats(self) -> Dict[str, Any]:
        """获取向量存储统计信息"""
        if self._store is None:
            return {"engine": "faiss", "status": "not_initialized"}

        stats = {
            "engine": "faiss",
            "dimension": self._config.VECTOR_DIM,
            "status": "ready",
        }

        try:
            stats["total_vectors"] = self._store.count()
        except Exception as exc:
            logger.warning(f"[services.vector_store_manager] Unhandled Exception: {exc}", exc_info=True)
            pass

        return stats

    @classmethod
    def get_instance(cls, engine: str = "faiss") -> "VectorStoreManager":
        """获取单例实例（忽略engine参数，统一使用FAISS）"""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls("faiss")
        return cls._instance
