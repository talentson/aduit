"""
知识库检索优化模块
实现FAISS索引优化、检索结果缓存和查询优化
"""

import hashlib
import json
import os
import time
import threading
from collections import OrderedDict
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from app.core.logger import logger


class OptimizedVectorIndex:
    """优化的向量索引管理器
    
    使用FAISS进行高效的向量检索
    """
    
    def __init__(self, dimension: int = 768, nlist: int = 100):
        """初始化向量索引
        
        Args:
            dimension: 向量维度
            nlist: IVF索引的聚类中心数
        """
        self.dimension = dimension
        self.nlist = nlist
        self.index = None
        self.id_map: Dict[int, str] = {}  # FAISS索引ID到文档ID的映射
        self.doc_metadata: Dict[str, Dict[str, Any]] = {}  # 文档元数据
        self._lock = threading.RLock()
        self._is_trained = False
        
        # 尝试初始化FAISS
        self._init_faiss()
    
    def _init_faiss(self):
        """初始化FAISS索引"""
        try:
            import faiss
            
            # 使用IVF索引提高检索效率
            quantizer = faiss.IndexFlatL2(self.dimension)
            self.index = faiss.IndexIVFFlat(quantizer, self.dimension, self.nlist)
            logger.info(f"FAISS IVF索引初始化成功，维度: {self.dimension}, 聚类数: {self.nlist}")
        except ImportError:
            logger.warning("FAISS未安装，使用降级方案（暴力搜索）")
            self.index = None
        except Exception as e:
            logger.error(f"FAISS初始化失败: {e}")
            self.index = None
    
    def add_vectors(self, vectors: List[List[float]], doc_ids: List[str], metadata: Optional[List[Dict[str, Any]]] = None):
        """添加向量到索引
        
        Args:
            vectors: 向量列表
            doc_ids: 文档ID列表
            metadata: 文档元数据列表
        """
        if not vectors:
            return
        
        with self._lock:
            vectors_np = np.array(vectors, dtype=np.float32)
            
            if self.index is not None:
                import faiss
                
                # 如果索引未训练，先训练
                if not self._is_trained and len(vectors) >= self.nlist:
                    self.index.train(vectors_np)
                    self._is_trained = True
                    logger.info(f"FAISS索引训练完成，使用 {len(vectors)} 个向量")
                
                # 添加向量
                start_id = len(self.id_map)
                self.index.add(vectors_np)
                
                # 更新ID映射
                for i, doc_id in enumerate(doc_ids):
                    self.id_map[start_id + i] = doc_id
            else:
                # 降级方案：存储向量用于暴力搜索
                if not hasattr(self, '_vectors'):
                    self._vectors = []
                    self._vector_ids = []
                
                self._vectors.extend(vectors)
                self._vector_ids.extend(doc_ids)
            
            # 存储元数据
            if metadata:
                for i, doc_id in enumerate(doc_ids):
                    self.doc_metadata[doc_id] = metadata[i] if i < len(metadata) else {}
    
    def search(self, query_vector: List[float], top_k: int = 10) -> List[Tuple[str, float, Dict[str, Any]]]:
        """搜索最相似的向量
        
        Args:
            query_vector: 查询向量
            top_k: 返回结果数量
            
        Returns:
            List of (doc_id, distance, metadata) tuples
        """
        with self._lock:
            if self.index is not None and self._is_trained:
                # 使用FAISS搜索
                query_np = np.array([query_vector], dtype=np.float32)
                distances, indices = self.index.search(query_np, top_k)
                
                results = []
                for i, idx in enumerate(indices[0]):
                    if idx >= 0 and idx in self.id_map:
                        doc_id = self.id_map[idx]
                        distance = float(distances[0][i])
                        metadata = self.doc_metadata.get(doc_id, {})
                        results.append((doc_id, distance, metadata))
                
                return results
            else:
                # 降级方案：暴力搜索
                if not hasattr(self, '_vectors') or not self._vectors:
                    return []
                
                query_np = np.array(query_vector)
                vectors_np = np.array(self._vectors)
                
                # 计算余弦相似度
                similarities = np.dot(vectors_np, query_np) / (
                    np.linalg.norm(vectors_np, axis=1) * np.linalg.norm(query_np)
                )
                
                # 获取top_k个最相似的
                top_indices = np.argsort(similarities)[::-1][:top_k]
                
                results = []
                for idx in top_indices:
                    doc_id = self._vector_ids[idx]
                    distance = 1 - similarities[idx]  # 转换为距离
                    metadata = self.doc_metadata.get(doc_id, {})
                    results.append((doc_id, distance, metadata))
                
                return results
    
    def remove_vector(self, doc_id: str) -> bool:
        """移除向量（标记删除）"""
        with self._lock:
            if doc_id in self.doc_metadata:
                del self.doc_metadata[doc_id]
                return True
            return False
    
    def get_stats(self) -> Dict[str, Any]:
        """获取索引统计信息"""
        with self._lock:
            return {
                "total_vectors": len(self.id_map) if self.index else len(getattr(self, '_vectors', [])),
                "dimension": self.dimension,
                "nlist": self.nlist,
                "is_trained": self._is_trained,
                "using_faiss": self.index is not None
            }


class SearchResultCache:
    """检索结果缓存
    
    使用LRU策略缓存检索结果
    """
    
    def __init__(self, max_size: int = 1000, ttl: int = 300):
        """初始化缓存
        
        Args:
            max_size: 最大缓存条目数
            ttl: 缓存过期时间（秒）
        """
        self.max_size = max_size
        self.ttl = ttl
        self._cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self._lock = threading.RLock()
        
        # 统计信息
        self._hits = 0
        self._misses = 0
    
    def _generate_key(self, query: str, top_k: int, filters: Optional[Dict[str, Any]] = None) -> str:
        """生成缓存键"""
        key_data = {
            "query": query,
            "top_k": top_k,
            "filters": filters or {}
        }
        key_str = json.dumps(key_data, sort_keys=True)
        return hashlib.md5(key_str.encode()).hexdigest()
    
    def get(self, query: str, top_k: int, filters: Optional[Dict[str, Any]] = None) -> Optional[List[Tuple[str, float, Dict[str, Any]]]]:
        """获取缓存结果"""
        key = self._generate_key(query, top_k, filters)
        
        with self._lock:
            if key not in self._cache:
                self._misses += 1
                return None
            
            entry = self._cache[key]
            
            # 检查是否过期
            if time.time() - entry["timestamp"] > self.ttl:
                del self._cache[key]
                self._misses += 1
                return None
            
            # 移动到末尾（LRU）
            self._cache.move_to_end(key)
            self._hits += 1
            
            return entry["results"]
    
    def set(self, query: str, top_k: int, results: List[Tuple[str, float, Dict[str, Any]]], filters: Optional[Dict[str, Any]] = None):
        """设置缓存结果"""
        key = self._generate_key(query, top_k, filters)
        
        with self._lock:
            # 如果已存在，更新并移到末尾
            if key in self._cache:
                self._cache[key] = {
                    "results": results,
                    "timestamp": time.time()
                }
                self._cache.move_to_end(key)
                return
            
            # 检查是否需要淘汰
            if len(self._cache) >= self.max_size:
                self._cache.popitem(last=False)
            
            # 添加新条目
            self._cache[key] = {
                "results": results,
                "timestamp": time.time()
            }
    
    def clear(self):
        """清空缓存"""
        with self._lock:
            self._cache.clear()
            self._hits = 0
            self._misses = 0
    
    def get_stats(self) -> Dict[str, Any]:
        """获取缓存统计"""
        with self._lock:
            total = self._hits + self._misses
            hit_rate = self._hits / total if total > 0 else 0
            
            return {
                "size": len(self._cache),
                "max_size": self.max_size,
                "hits": self._hits,
                "misses": self._misses,
                "hit_rate": round(hit_rate, 4),
                "ttl": self.ttl
            }


class QueryOptimizer:
    """查询优化器
    
    优化检索查询，提高检索效果
    """
    
    def __init__(self):
        # 同义词映射
        self.synonyms = {
            "审计": ["审查", "稽核", "检查"],
            "违规": ["违法", "不合规", "违纪"],
            "财务": ["会计", "账务", "资金"],
            "预算": ["计划", "概算", "经费"],
            "采购": ["购买", "购置", "招标"],
        }
        
        # 专业术语标准化
        self.term_normalization = {
            "三公经费": "三公经费",
            "三公": "三公经费",
            "差旅费": "差旅费",
            "差旅": "差旅费",
            "会议费": "会议费",
            "培训费": "培训费",
        }
    
    def optimize(self, query: str) -> Dict[str, Any]:
        """优化查询
        
        Args:
            query: 原始查询
            
        Returns:
            优化后的查询信息
        """
        # 1. 查询重写
        rewritten = self._rewrite_query(query)
        
        # 2. 查询扩展（同义词）
        expanded = self._expand_query(rewritten)
        
        # 3. 术语标准化
        normalized = self._normalize_terms(expanded)
        
        return {
            "original": query,
            "rewritten": rewritten,
            "expanded": expanded,
            "normalized": normalized,
            "terms": self._extract_terms(normalized)
        }
    
    def _rewrite_query(self, query: str) -> str:
        """重写查询"""
        # 移除多余的空格
        rewritten = " ".join(query.split())
        
        # 移除特殊字符
        rewritten = "".join(c for c in rewritten if c.isalnum() or c.isspace() or c in "，。、；：""''！？")
        
        return rewritten
    
    def _expand_query(self, query: str) -> List[str]:
        """扩展查询（添加同义词）"""
        queries = [query]
        
        for term, synonyms in self.synonyms.items():
            if term in query:
                for synonym in synonyms:
                    expanded = query.replace(term, synonym)
                    queries.append(expanded)
        
        return queries[:5]  # 最多返回5个扩展查询
    
    def _normalize_terms(self, queries: List[str]) -> List[str]:
        """标准化术语"""
        normalized = []
        
        for query in queries:
            for term, standard in self.term_normalization.items():
                if term in query:
                    query = query.replace(term, standard)
            normalized.append(query)
        
        return normalized
    
    def _extract_terms(self, queries: List[str]) -> List[str]:
        """提取关键词"""
        terms = set()
        
        for query in queries:
            # 简单的分词（按空格和标点）
            import re
            words = re.findall(r'[\w]+', query)
            terms.update(words)
        
        return list(terms)


class KnowledgeSearchEngine:
    """知识检索引擎
    
    集成向量索引、缓存和查询优化
    """
    
    def __init__(self, dimension: int = 768):
        """初始化检索引擎"""
        self.vector_index = OptimizedVectorIndex(dimension=dimension)
        self.cache = SearchResultCache()
        self.query_optimizer = QueryOptimizer()
        self._lock = threading.RLock()
    
    async def search(
        self,
        query: str,
        query_vector: List[float],
        top_k: int = 10,
        use_cache: bool = True,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """执行检索
        
        Args:
            query: 查询文本
            query_vector: 查询向量
            top_k: 返回结果数量
            use_cache: 是否使用缓存
            filters: 过滤条件
            
        Returns:
            检索结果列表
        """
        # 1. 检查缓存
        if use_cache:
            cached = self.cache.get(query, top_k, filters)
            if cached is not None:
                logger.debug(f"检索缓存命中: {query}")
                return self._format_results(cached)
        
        # 2. 优化查询
        optimized = self.query_optimizer.optimize(query)
        
        # 3. 执行向量检索
        results = self.vector_index.search(query_vector, top_k)
        
        # 4. 缓存结果
        if use_cache and results:
            self.cache.set(query, top_k, results, filters)
        
        return self._format_results(results)
    
    def _format_results(self, results: List[Tuple[str, float, Dict[str, Any]]]) -> List[Dict[str, Any]]:
        """格式化结果"""
        formatted = []
        
        for doc_id, distance, metadata in results:
            formatted.append({
                "doc_id": doc_id,
                "score": 1 / (1 + distance),  # 转换为相似度分数
                "distance": distance,
                "metadata": metadata
            })
        
        return formatted
    
    def add_documents(
        self,
        vectors: List[List[float]],
        doc_ids: List[str],
        metadata: Optional[List[Dict[str, Any]]] = None
    ):
        """添加文档"""
        self.vector_index.add_vectors(vectors, doc_ids, metadata)
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        return {
            "index": self.vector_index.get_stats(),
            "cache": self.cache.get_stats()
        }


# 全局检索引擎实例
knowledge_search_engine = KnowledgeSearchEngine()
