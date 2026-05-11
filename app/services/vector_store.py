"""
ChromaDB向量存储实现
生产级向量数据库,支持持久化、高性能检索

v5.0.0 新增模块
"""

import os
from app.core.logger import logger
from typing import List, Dict, Any, Optional
from pathlib import Path
import chromadb
from chromadb.config import Settings

# logger migrated to app.core.logger
class ChromaVectorStore):
    """
    ChromaDB向量存储实现

    设计原则:
    1. 自动处理向量维度(4096维)
    2. 使用HNSW索引提升检索性能
    3. 持久化存储,重启不丢数据
    4. 提供批量操作接口
    """

    def __init__(self, persist_dir: str = None):
        """
        初始化ChromaDB向量存储

        Args:
            persist_dir: 持久化目录
        """
        if persist_dir is None:
            project_root = Path(__file__).resolve().parent.parent.parent
            persist_dir = project_root / "vector_db" / "chroma"

        self.persist_dir = Path(persist_dir)

        try:
            self.persist_dir.mkdir(parents=True, exist_ok=True)
            logger.info(f"向量数据库目录: {self.persist_dir}")
        except Exception as e:
            logger.error(f"创建向量数据库目录失败: {e}")
            raise
        
        # 初始化ChromaDB客户端
        self.client = chromadb.PersistentClient(
            path=str(self.persist_dir),
            settings=Settings(
                anonymized_telemetry=False,
                allow_reset=True
            )
        )
        
        # 创建或获取集合
        self.collection = self.client.get_or_create_collection(
            name="audit_knowledge",
            metadata={
                "hnsw:space": "cosine",  # 余弦相似度
                "hnsw:M": 16,            # HNSW参数
                "hnsw:ef_construct": 200
            }
        )
        
        logger.info(f"ChromaDB向量数据库初始化完成,当前向量数: {self.collection.count()}")
    
    async def add_vectors(
        self,
        ids: List[str],
        embeddings: List[List[float]],
        documents: List[str],
        metadatas: List[dict]
    ) -> int:
        """
        批量添加向量
        
        Args:
            ids: 向量ID列表
            embeddings: 向量列表(4096维)
            documents: 文档内容列表
            metadatas: 元数据列表
            
        Returns:
            添加的向量数量
        """
        # 维度验证
        expected_dim = 4096
        for i, emb in enumerate(embeddings):
            if len(emb) != expected_dim:
                raise ValueError(f"向量{i}维度错误: 期望{expected_dim},实际{len(emb)}")
        
        # 批量添加
        try:
            self.collection.add(
                ids=ids,
                embeddings=embeddings,
                documents=documents,
                metadatas=metadatas
            )
            
            logger.info(f"成功添加{len(ids)}条向量")
            return len(ids)
            
        except Exception as e:
            logger.error(f"添加向量失败: {e}")
            raise
    
    async def search(
        self,
        query_embedding: List[float],
        top_k: int = 5,
        filters: dict = None
    ) -> List[dict]:
        """
        向量检索
        
        Args:
            query_embedding: 查询向量(4096维)
            top_k: 返回结果数量
            filters: 元数据过滤条件
            
        Returns:
            检索结果列表
        """
        try:
            results = self.collection.query(
                query_embeddings=[query_embedding],
                n_results=top_k,
                where=filters
            )
            
            # 格式化结果
            formatted = []
            if results['ids'] and results['ids'][0]:
                for i in range(len(results['ids'][0])):
                    formatted.append({
                        'id': results['ids'][0][i],
                        'document': results['documents'][0][i] if results['documents'] else None,
                        'metadata': results['metadatas'][0][i] if results['metadatas'] else {},
                        'distance': results['distances'][0][i] if results['distances'] else 0.0
                    })
            
            return formatted
            
        except Exception as e:
            logger.error(f"向量检索失败: {e}")
            raise
    
    async def delete_vectors(self, ids: List[str]) -> int:
        """
        删除向量
        
        Args:
            ids: 要删除的向量ID列表
            
        Returns:
            删除的向量数量
        """
        try:
            self.collection.delete(ids=ids)
            logger.info(f"成功删除{len(ids)}条向量")
            return len(ids)
            
        except Exception as e:
            logger.error(f"删除向量失败: {e}")
            raise
    
    async def get_by_id(self, id: str) -> Optional[dict]:
        """
        根据ID获取向量
        
        Args:
            id: 向量ID
            
        Returns:
            向量数据
        """
        try:
            results = self.collection.get(ids=[id])
            
            if results['ids']:
                return {
                    'id': results['ids'][0],
                    'document': results['documents'][0] if results['documents'] else None,
                    'metadata': results['metadatas'][0] if results['metadatas'] else {},
                    'embedding': results['embeddings'][0] if results['embeddings'] else None
                }
            
            return None
            
        except Exception as e:
            logger.error(f"获取向量失败: {e}")
            raise
    
    def count(self) -> int:
        """
        获取向量总数
        
        Returns:
            向量数量
        """
        return self.collection.count()
    
    async def update_vector(
        self,
        id: str,
        embedding: List[float],
        document: str,
        metadata: dict
    ) -> bool:
        """
        更新向量
        
        Args:
            id: 向量ID
            embedding: 新向量(4096维)
            document: 新文档内容
            metadata: 新元数据
            
        Returns:
            是否更新成功
        """
        try:
            # ChromaDB的update方法
            self.collection.update(
                ids=[id],
                embeddings=[embedding],
                documents=[document],
                metadatas=[metadata]
            )
            
            logger.info(f"成功更新向量: {id}")
            return True
            
        except Exception as e:
            logger.error(f"更新向量失败: {e}")
            raise


# 全局向量存储实例
_vector_store: Optional[ChromaVectorStore] = None


def get_vector_store() -> ChromaVectorStore:
    """
    获取全局向量存储实例(单例模式)

    Returns:
        ChromaVectorStore实例
    """
    global _vector_store

    if _vector_store is None:
        persist_dir = os.getenv("VECTOR_DB_PATH")
        if persist_dir is None:
            project_root = Path(__file__).resolve().parent.parent.parent
            persist_dir = str(project_root / "vector_db" / "chroma")
        _vector_store = ChromaVectorStore(persist_dir=persist_dir)

    return _vector_store
