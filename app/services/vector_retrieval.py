import os
from typing import Dict, List, Any, Optional

from app.services.vector_model import (
    vector_store_manager,
    get_embedding_pipeline,
    SentenceTransformersModel,
    FAISSVectorStore,
    VectorModelConfig
)
from app.services.interfaces.retrieval import IVectorRetrieval
from app.core.container import injectable


DEFAULT_VECTOR_STORE = "audit_knowledge"


@injectable()
class VectorRetrievalService(IVectorRetrieval):
    """向量语义检索服务"""

    def __init__(self, store_name: str = DEFAULT_VECTOR_STORE):
        self.store_name = store_name
        self._embedding_pipeline = None
        self._initialized = False

    def _ensure_initialized(self):
        if self._initialized:
            return

        try:
            self._embedding_pipeline = get_embedding_pipeline()
            model = self._embedding_pipeline.model

            if self.store_name not in vector_store_manager.list_stores():
                config = VectorModelConfig(
                    model_name=model.__class__.__name__,
                    dimension=model.get_dimension(),
                    index_type="hnsw"
                )
                vector_store_manager.create_vector_store(self.store_name, model, config)

            self._initialized = True
        except Exception as e:
            logger.info(f"向量检索初始化失败: {e}")

    def add_documents(self, documents: List[Dict[str, Any]]) -> bool:
        try:
            self._ensure_initialized()
            if not documents:
                return True

            texts = [doc.get("text", doc.get("content", "")) for doc in documents]
            embeddings = self._embedding_pipeline.model.batch_embed(texts)

            vector_store_manager.add_documents(self.store_name, documents)
            return True
        except Exception as e:
            logger.info(f"添加文档到向量库失败: {e}")
            return False

    def search(
        self,
        query: str,
        top_k: int = 10,
        category: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        try:
            self._ensure_initialized()
            results = vector_store_manager.search(self.store_name, query, top_k * 2)

            filtered_results = []
            for result in results:
                metadata = result.get("metadata", {})
                doc_category = metadata.get("category", metadata.get("type", ""))

                if category and doc_category != category:
                    continue

                filtered_results.append({
                    "id": metadata.get("id", ""),
                    "text": metadata.get("text", metadata.get("content", "")),
                    "category": doc_category,
                    "score": result.get("similarity", 0),
                    "rank": len(filtered_results) + 1,
                    "metadata": metadata
                })

                if len(filtered_results) >= top_k:
                    break

            return filtered_results

        except Exception as e:
            logger.info(f"向量检索失败: {e}")
            return []

    def rebuild_index(self) -> bool:
        try:
            vector_store_manager.clear_store(self.store_name)
            self._initialized = False
            return True
        except Exception as e:
            logger.info(f"重建向量索引失败: {e}")
            return False


_vector_service: Optional[VectorRetrievalService] = None


def get_vector_service() -> VectorRetrievalService:
    global _vector_service
    if _vector_service is None:
        _vector_service = VectorRetrievalService()
    return _vector_service