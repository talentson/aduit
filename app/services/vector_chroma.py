"""
ChromaDB向量存储
提供更强大的向量检索能力，支持元数据过滤和分布式部署
"""

import os
import threading
from typing import Any, Dict, List, Optional, Callable
from app.core.logger import logger


class ChromaVectorStore:
    """ChromaDB向量存储实现"""

    def __init__(
        self,
        collection_name: str = "audit_knowledge",
        persist_directory: Optional[str] = None,
        embedding_function: Optional[Callable] = None
    ):
        self.collection_name = collection_name
        self.persist_directory = persist_directory or "./data/chroma"
        self.embedding_function = embedding_function
        self._client = None
        self._collection = None
        self._initialized = False
        self._lock = threading.RLock()

        os.makedirs(self.persist_directory, exist_ok=True)

    def _ensure_initialized(self):
        """确保ChromaDB已初始化"""
        if self._initialized:
            return

        with self._lock:
            if self._initialized:
                return

            try:
                import chromadb
                from chromadb.config import Settings

                self._client = chromadb.PersistentClient(
                    path=self.persist_directory,
                    settings=Settings(anonymized_telemetry=False)
                )

                self._collection = self._client.get_or_create_collection(
                    name=self.collection_name,
                    metadata={"description": "Audit knowledge base collection"}
                )

                self._initialized = True
                logger.info(f"ChromaDB collection '{self.collection_name}' initialized")

            except ImportError:
                logger.warning("ChromaDB not installed. Run: pip install chromadb")
                raise

    def add_vectors(
        self,
        vectors: List[List[float]],
        metadatas: List[Dict[str, Any]],
        ids: Optional[List[str]] = None
    ):
        """添加向量到ChromaDB"""
        self._ensure_initialized()

        if not vectors:
            return

        with self._lock:
            if ids is None:
                ids = [f"doc_{i}" for i in range(len(vectors))]

            self._collection.add(
                embeddings=vectors,
                documents=[m.get("text", "") for m in metadatas],
                metadatas=metadatas,
                ids=ids
            )

            logger.debug(f"Added {len(vectors)} vectors to ChromaDB")

    def search(
        self,
        query_vector: List[float],
        k: int = 5,
        where_filter: Optional[Dict[str, Any]] = None,
        where_document_filter: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """搜索向量"""
        self._ensure_initialized()

        with self._lock:
            results = self._collection.query(
                query_embeddings=[query_vector],
                n_results=k,
                where=where_filter,
                where_document=where_document_filter
            )

            search_results = []
            if results and results.get("ids") and len(results["ids"]) > 0:
                for i in range(len(results["ids"][0])):
                    search_results.append({
                        "id": results["ids"][0][i],
                        "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                        "document": results["documents"][0][i] if results["documents"] else "",
                        "distance": results["distances"][0][i] if results.get("distances") else 0.0,
                        "similarity": 1.0 / (1.0 + results["distances"][0][i]) if results.get("distances") else 1.0
                    })

            return search_results

    def search_by_text(
        self,
        query_text: str,
        k: int = 5,
        where_filter: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """通过文本搜索（需要embedding_function）"""
        self._ensure_initialized()

        if self.embedding_function is None:
            raise ValueError("embedding_function is required for text search")

        with self._lock:
            query_vector = self.embedding_function(query_text)

            return self.search(
                query_vector=query_vector,
                k=k,
                where_filter=where_filter
            )

    def get_size(self) -> int:
        """获取向量数量"""
        self._ensure_initialized()
        return self._collection.count()

    def get_by_id(self, doc_id: str) -> Optional[Dict[str, Any]]:
        """通过ID获取文档"""
        self._ensure_initialized()

        with self._lock:
            result = self._collection.get(ids=[doc_id])

            if result and result.get("ids") and len(result["ids"]) > 0:
                return {
                    "id": result["ids"][0],
                    "metadata": result["metadatas"][0] if result.get("metadatas") else {},
                    "document": result["documents"][0] if result.get("documents") else ""
                }

            return None

    def update_vector(
        self,
        doc_id: str,
        vector: List[float],
        metadata: Dict[str, Any],
        document: str = ""
    ):
        """更新向量"""
        self._ensure_initialized()

        with self._lock:
            self._collection.update(
                ids=[doc_id],
                embeddings=[vector],
                documents=[document],
                metadatas=[metadata]
            )

            logger.debug(f"Updated document {doc_id} in ChromaDB")

    def delete_by_id(self, doc_id: str):
        """删除向量"""
        self._ensure_initialized()

        with self._lock:
            self._collection.delete(ids=[doc_id])
            logger.debug(f"Deleted document {doc_id} from ChromaDB")

    def clear(self):
        """清空集合"""
        self._ensure_initialized()

        with self._lock:
            self._client.delete_collection(name=self.collection_name)
            self._collection = self._client.get_or_create_collection(
                name=self.collection_name
            )
            logger.info(f"Cleared ChromaDB collection '{self.collection_name}'")

    def peek(self, limit: int = 10) -> List[Dict[str, Any]]:
        """获取前N条记录"""
        self._ensure_initialized()

        with self._lock:
            result = self._collection.peek(limit=limit)

            documents = []
            if result and result.get("ids"):
                for i in range(len(result["ids"])):
                    documents.append({
                        "id": result["ids"][i],
                        "metadata": result["metadatas"][i] if result.get("metadatas") else {},
                        "document": result["documents"][i] if result.get("documents") else ""
                    })

            return documents

    def get_collection_info(self) -> Dict[str, Any]:
        """获取集合信息"""
        self._ensure_initialized()

        return {
            "name": self.collection_name,
            "count": self._collection.count(),
            "persist_directory": self.persist_directory
        }


class ChromaVectorStoreManager:
    """ChromaDB向量存储管理器"""

    def __init__(self):
        self._stores: Dict[str, ChromaVectorStore] = {}
        self._lock = threading.RLock()

    def create_store(
        self,
        name: str,
        persist_directory: Optional[str] = None,
        embedding_function: Optional[Callable] = None
    ) -> ChromaVectorStore:
        """创建ChromaDB存储"""
        with self._lock:
            if name in self._stores:
                return self._stores[name]

            store = ChromaVectorStore(
                collection_name=name,
                persist_directory=persist_directory,
                embedding_function=embedding_function
            )
            self._stores[name] = store
            return store

    def get_store(self, name: str) -> Optional[ChromaVectorStore]:
        """获取存储"""
        with self._lock:
            return self._stores.get(name)

    def list_stores(self) -> List[str]:
        """列出所有存储"""
        with self._lock:
            return list(self._stores.keys())

    def delete_store(self, name: str):
        """删除存储"""
        with self._lock:
            if name in self._stores:
                self._stores[name].clear()
                del self._stores[name]


chroma_store_manager = ChromaVectorStoreManager()
