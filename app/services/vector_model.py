import os
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Union

import faiss
import numpy as np


@dataclass
class VectorModelConfig:
    """向量模型配置"""

    model_name: str
    dimension: int
    batch_size: int = 32
    index_type: str = "flat"  # flat, ivfflat, hnsw
    nlist: int = 100
    m: int = 16


class VectorStore(ABC):
    """向量存储抽象基类"""

    @abstractmethod
    def add_vectors(self, vectors: List[List[float]], metadatas: List[Dict[str, Any]]):
        """添加向量"""
        pass

    @abstractmethod
    def search(self, query_vector: List[float], k: int = 5) -> List[Dict[str, Any]]:
        """搜索向量"""
        pass

    @abstractmethod
    def get_size(self) -> int:
        """获取向量数量"""
        pass

    @abstractmethod
    def clear(self):
        """清空向量"""
        pass


class FAISSVectorStore(VectorStore):
    """FAISS向量存储"""

    def __init__(self, config: VectorModelConfig):
        self.config = config
        self.dimension = config.dimension
        self.vectors = []
        self.metadatas = []
        self.index = None
        self._create_index()
        self.lock = threading.RLock()

    def _create_index(self):
        """创建FAISS索引"""
        if self.config.index_type == "flat":
            self.index = faiss.IndexFlatL2(self.dimension)
        elif self.config.index_type == "ivfflat":
            quantizer = faiss.IndexFlatL2(self.dimension)
            self.index = faiss.IndexIVFFlat(quantizer, self.dimension, self.config.nlist)
        elif self.config.index_type == "hnsw":
            self.index = faiss.IndexHNSWFlat(self.dimension, self.config.m)
        else:
            raise Exception(f"Unknown index type: {self.config.index_type}")

    def add_vectors(self, vectors: List[List[float]], metadatas: List[Dict[str, Any]]):
        """添加向量"""
        with self.lock:
            if not vectors:
                return

            self.vectors.extend(vectors)
            self.metadatas.extend(metadatas)

            vectors_np = np.array(vectors, dtype=np.float32)

            if self.config.index_type == "ivfflat" and not self.index.is_trained:
                self.index.train(vectors_np)

            self.index.add(vectors_np)

    def search(self, query_vector: List[float], k: int = 5) -> List[Dict[str, Any]]:
        """搜索向量"""
        with self.lock:
            if self.get_size() == 0:
                return []

            query_np = np.array([query_vector], dtype=np.float32)
            distances, indices = self.index.search(query_np, min(k, self.get_size()))

            results = []
            for i, idx in enumerate(indices[0]):
                if idx >= 0:
                    results.append(
                        {
                            "metadata": self.metadatas[idx],
                            "distance": float(distances[0][i]),
                            "similarity": 1.0 / (1.0 + float(distances[0][i])),
                        }
                    )

            return results

    def get_size(self) -> int:
        """获取向量数量"""
        return len(self.vectors)

    def clear(self):
        """清空向量"""
        with self.lock:
            self.vectors = []
            self.metadatas = []
            self._create_index()


class VectorModel(ABC):
    """向量模型抽象基类"""

    @abstractmethod
    def embed(self, text: str) -> List[float]:
        """文本嵌入"""
        pass

    @abstractmethod
    def batch_embed(self, texts: List[str]) -> List[List[float]]:
        """批量文本嵌入"""
        pass

    @abstractmethod
    def get_dimension(self) -> int:
        """获取向量维度"""
        pass


class OpenAIEmbedModel(VectorModel):
    """OpenAI嵌入模型"""

    def __init__(self, api_key: str, model_name: str = "text-embedding-3-small"):
        from app.services.llm_service import ModelConfig, OpenAIService

        config = ModelConfig(
            model_name=model_name, api_key=api_key, base_url="https://api.openai.com/v1"
        )
        self.service = OpenAIService(config)
        self.dimension = 1536 if model_name.endswith("small") else 3072

    def embed(self, text: str) -> List[float]:
        return self.service.embed(text)

    def batch_embed(self, texts: List[str]) -> List[List[float]]:
        return [self.embed(text) for text in texts]

    def get_dimension(self) -> int:
        return self.dimension


class OllamaEmbedModel(VectorModel):
    """Ollama嵌入模型"""

    def __init__(self, model_name: str = "llama3", base_url: str = "http://localhost:11434"):
        from app.services.llm_service import ModelConfig, OllamaService

        config = ModelConfig(model_name=model_name, api_key="", base_url=base_url)
        self.service = OllamaService(config)
        self.dimension = 4096  # 默认维度

    def embed(self, text: str) -> List[float]:
        return self.service.embed(text)

    def batch_embed(self, texts: List[str]) -> List[List[float]]:
        return [self.embed(text) for text in texts]

    def get_dimension(self) -> int:
        return self.dimension


class SentenceTransformersModel(VectorModel):
    """SentenceTransformers模型"""

    def __init__(self, model_name: str = "paraphrase-multilingual-MiniLM-L12-v2"):
        try:
            from sentence_transformers import SentenceTransformer

            self.model = SentenceTransformer(model_name)
            self.dimension = self.model.get_sentence_embedding_dimension()
        except ImportError:
            raise Exception(
                "sentence-transformers not installed. Please run: pip install sentence-transformers"
            )

    def embed(self, text: str) -> List[float]:
        return self.model.encode(text).tolist()

    def batch_embed(self, texts: List[str]) -> List[List[float]]:
        embeddings = self.model.encode(texts)
        return embeddings.tolist()

    def get_dimension(self) -> int:
        return self.dimension


class VectorStoreManager:
    """向量存储管理器"""

    def __init__(self):
        self.stores = {}
        self.models = {}
        self.lock = threading.RLock()

    def create_vector_store(self, name: str, model: VectorModel, config: VectorModelConfig = None):
        """创建向量存储"""
        with self.lock:
            if config is None:
                config = VectorModelConfig(
                    model_name=model.__class__.__name__, dimension=model.get_dimension()
                )

            store = FAISSVectorStore(config)
            self.stores[name] = store
            self.models[name] = model
            return store

    def get_vector_store(self, name: str) -> Optional[FAISSVectorStore]:
        """获取向量存储"""
        with self.lock:
            return self.stores.get(name)

    def get_model(self, name: str) -> Optional[VectorModel]:
        """获取向量模型"""
        with self.lock:
            return self.models.get(name)

    def add_documents(self, store_name: str, documents: List[Dict[str, Any]]):
        """添加文档"""
        store = self.get_vector_store(store_name)
        model = self.get_model(store_name)

        if not store or not model:
            raise Exception(f"Vector store {store_name} not found")

        texts = [doc.get("text", "") for doc in documents]
        embeddings = model.batch_embed(texts)
        store.add_vectors(embeddings, documents)

    def search(self, store_name: str, query: str, k: int = 5) -> List[Dict[str, Any]]:
        """搜索文档"""
        store = self.get_vector_store(store_name)
        model = self.get_model(store_name)

        if not store or not model:
            raise Exception(f"Vector store {store_name} not found")

        query_embedding = model.embed(query)
        return store.search(query_embedding, k)

    def list_stores(self) -> List[str]:
        """列出所有向量存储"""
        with self.lock:
            return list(self.stores.keys())

    def clear_store(self, name: str):
        """清空向量存储"""
        store = self.get_vector_store(name)
        if store:
            store.clear()


class EmbeddingPipeline:
    """嵌入流水线"""

    def __init__(self, model: VectorModel, batch_size: int = 32):
        self.model = model
        self.batch_size = batch_size

    def process_documents(self, documents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """处理文档，添加嵌入"""
        texts = [doc.get("text", "") for doc in documents]

        # 批量处理
        embeddings = []
        for i in range(0, len(texts), self.batch_size):
            batch_texts = texts[i : i + self.batch_size]
            batch_embeddings = self.model.batch_embed(batch_texts)
            embeddings.extend(batch_embeddings)

        # 添加嵌入到文档
        for doc, embedding in zip(documents, embeddings):
            doc["embedding"] = embedding
            doc["embedding_dim"] = len(embedding)

        return documents

    def process_query(self, query: str) -> List[float]:
        """处理查询"""
        return self.model.embed(query)


# 全局向量存储管理器
vector_store_manager = VectorStoreManager()

# 全局嵌入流水线
embedding_pipeline = None


def init_embedding_pipeline(model_name: str = None) -> EmbeddingPipeline:
    """初始化嵌入流水线"""
    global embedding_pipeline

    if model_name is None:
        ollama_host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
        model_name = os.environ.get("EMBEDDING_MODEL", "ollama")

    if model_name == "openai":
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise Exception("OPENAI_API_KEY not set")
        model = OpenAIEmbedModel(api_key)
    elif model_name == "ollama":
        ollama_host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
        ollama_embed_model = os.environ.get("OLLAMA_EMBED_MODEL", "nomic-embed-text")
        model = OllamaEmbedModel(model_name=ollama_embed_model, base_url=ollama_host)
    else:
        model = SentenceTransformersModel(model_name)

    embedding_pipeline = EmbeddingPipeline(model)
    return embedding_pipeline


def get_embedding_pipeline() -> EmbeddingPipeline:
    """获取嵌入流水线"""
    global embedding_pipeline
    if embedding_pipeline is None:
        embedding_pipeline = init_embedding_pipeline()
    return embedding_pipeline
