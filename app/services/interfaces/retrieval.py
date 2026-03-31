from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional


class IBM25Retrieval(ABC):
    """BM25关键词检索接口"""

    @abstractmethod
    def search(self, query: str, top_k: int = 10, category: Optional[str] = None) -> List[Dict[str, Any]]:
        """BM25关键词检索"""
        pass

    @abstractmethod
    def index_documents(self, documents: List[Dict[str, Any]]) -> bool:
        """索引文档"""
        pass

    @abstractmethod
    def get_statistics(self) -> Dict[str, Any]:
        """获取索引统计信息"""
        pass


class IVectorRetrieval(ABC):
    """向量语义检索接口"""

    @abstractmethod
    def search(self, query: str, top_k: int = 10, category: Optional[str] = None) -> List[Dict[str, Any]]:
        """向量语义检索"""
        pass

    @abstractmethod
    def add_documents(self, documents: List[Dict[str, Any]]) -> bool:
        """添加文档到向量库"""
        pass

    @abstractmethod
    def rebuild_index(self) -> bool:
        """重建向量索引"""
        pass


class IKnowledgeGraphStorage(ABC):
    """知识图谱存储接口"""

    @abstractmethod
    def add_entity(self, entity: Dict[str, Any]) -> bool:
        """添加实体"""
        pass

    @abstractmethod
    def add_relation(self, relation: Dict[str, Any]) -> bool:
        """添加关系"""
        pass

    @abstractmethod
    def query_entity(self, name: str) -> List[Dict[str, Any]]:
        """查询实体"""
        pass

    @abstractmethod
    def query_path(self, source: str, target: str, max_depth: int = 3) -> List[List[Dict[str, Any]]]:
        """查询路径"""
        pass

    @abstractmethod
    def get_related_entities(self, entity_id: str, max_hops: int = 2) -> List[Dict[str, Any]]:
        """获取相关实体"""
        pass


class IHybridRetrieval(ABC):
    """混合检索接口"""

    @abstractmethod
    def search(
        self,
        query: str,
        top_k: int = 10,
        category: Optional[str] = None,
        use_bm25: bool = True,
        use_vector: bool = True,
        use_kg: bool = False,
        rerank: bool = True
    ) -> List[Dict[str, Any]]:
        """混合检索"""
        pass

    @abstractmethod
    def get_retrieval_sources(self) -> Dict[str, bool]:
        """获取检索源状态"""
        pass