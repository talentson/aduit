"""
混合检索系统
结合BM25关键词检索和向量语义检索，提供更准确的搜索结果
支持reranking重排序
"""

import math
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import numpy as np

logger = None


def _get_logger():
    """延迟初始化logger"""
    global logger
    if logger is None:
        try:
            from loguru import logger as _logger
            logger = _logger
        except ImportError:
            import logging
            logger = logging.getLogger(__name__)
    return logger


@dataclass
class BM25Score:
    """BM25评分结果"""
    doc_id: str
    score: float
    terms_matched: int


class BM25Index:
    """
    BM25关键词索引
    
    BM25是一种基于词频的检索算法，比纯向量检索更适合精确关键词匹配
    """
    
    def __init__(self, k1: float = 1.5, b: float = 0.75):
        """
        初始化BM25索引
        
        Args:
            k1: 词频饱和参数 (通常1.2-2.0)
            b: 文档长度归一化参数 (通常0.75)
        """
        self.k1 = k1
        self.b = b
        self.documents: Dict[str, str] = {}  # doc_id -> content
        self.doc_lengths: Dict[str, float] = {}  # doc_id -> length
        self.avg_doc_length: float = 0
        self.term_doc_freq: Dict[str, int] = defaultdict(int)  # term -> doc frequency
        self.term_freq: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))  # term -> {doc_id -> freq}
        self.num_docs: int = 0
        self._initialized = False
        
    def add_document(self, doc_id: str, content: str):
        """添加文档到索引"""
        # 分词
        terms = self._tokenize(content)
        
        self.documents[doc_id] = content
        self.doc_lengths[doc_id] = len(terms)
        
        # 统计词频
        term_counts = Counter(terms)
        for term, count in term_counts.items():
            self.term_freq[term][doc_id] = count
            self.term_doc_freq[term] += 1
        
        self.num_docs += 1
        self._initialized = False
    
    def _tokenize(self, text: str) -> List[str]:
        """简单分词"""
        # 转小写
        text = text.lower()
        # 提取字母和数字
        words = re.findall(r'\b[a-z0-9]+\b', text)
        # 过滤短词
        return [w for w in words if len(w) > 1]
    
    def _calculate_idf(self, term: str) -> float:
        """计算IDF"""
        if self.num_docs == 0:
            return 0
        df = self.term_doc_freq.get(term, 0)
        if df == 0:
            return 0
        return math.log((self.num_docs - df + 0.5) / (df + 0.5) + 1)
    
    def build(self):
        """构建索引"""
        if self.num_docs == 0:
            return
        
        # 计算平均文档长度
        self.avg_doc_length = sum(self.doc_lengths.values()) / self.num_docs
        self._initialized = True
        _get_logger().info(f"BM25索引构建完成，文档数: {self.num_docs}")
    
    def search(self, query: str, top_k: int = 10) -> List[BM25Score]:
        """
        搜索文档
        
        Args:
            query: 查询文本
            top_k: 返回前k个结果
            
        Returns:
            评分结果列表
        """
        if not self._initialized:
            self.build()
        
        # 分词查询
        query_terms = self._tokenize(query)
        
        if not query_terms:
            return []
        
        scores: Dict[str, float] = defaultdict(float)
        matched_terms: Dict[str, int] = defaultdict(int)
        
        for term in query_terms:
            idf = self._calculate_idf(term)
            
            if idf == 0:
                continue
            
            matched_terms[term] += 1
            
            # 对每个包含该词的文档计算BM25分数
            for doc_id, tf in self.term_freq[term].items():
                doc_len = self.doc_lengths.get(doc_id, self.avg_doc_length)
                
                # BM25公式
                numerator = tf * (self.k1 + 1)
                denominator = tf + self.k1 * (1 - self.b + self.b * doc_len / self.avg_doc_length)
                
                scores[doc_id] += idf * (numerator / denominator)
        
        # 排序并返回top_k
        results = [
            BM25Score(doc_id=doc_id, score=score, terms_matched=sum(
                1 for t in query_terms if doc_id in self.term_freq[t]
            ))
            for doc_id, score in scores.items()
        ]
        
        results.sort(key=lambda x: x.score, reverse=True)
        return results[:top_k]
    
    def save(self, path: Path):
        """保存索引"""
        import pickle
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, 'wb') as f:
            pickle.dump({
                'k1': self.k1,
                'b': self.b,
                'documents': self.documents,
                'doc_lengths': self.doc_lengths,
                'avg_doc_length': self.avg_doc_length,
                'term_doc_freq': dict(self.term_doc_freq),
                'term_freq': {k: dict(v) for k, v in self.term_freq.items()},
                'num_docs': self.num_docs,
                '_initialized': self._initialized
            }, f)
        _get_logger().info(f"BM25索引已保存到: {path}")
    
    @classmethod
    def load(cls, path: Path) -> 'BM25Index':
        """加载索引"""
        import pickle
        with open(path, 'rb') as f:
            data = pickle.load(f)
        
        index = cls(k1=data['k1'], b=data['b'])
        index.documents = data['documents']
        index.doc_lengths = data['doc_lengths']
        index.avg_doc_length = data['avg_doc_length']
        index.term_doc_freq = defaultdict(int, data['term_doc_freq'])
        index.term_freq = defaultdict(lambda: defaultdict(int), {
            k: defaultdict(int, v) for k, v in data['term_freq'].items()
        })
        index.num_docs = data['num_docs']
        index._initialized = data['_initialized']
        
        _get_logger().info(f"BM25索引已加载，文档数: {index.num_docs}")
        return index


class HybridSearcher:
    """
    混合搜索器
    
    结合BM25关键词检索和向量语义检索的优势:
    - BM25: 精确关键词匹配，适合专业术语
    - 向量检索: 语义理解能力强
    - Reranking: 多轮筛选提升准确率
    """
    
    def __init__(
        self,
        vector_weight: float = 0.6,
        bm25_weight: float = 0.4,
        rerank: bool = True,
        rerank_model: Optional[str] = None
    ):
        """
        初始化混合搜索器
        
        Args:
            vector_weight: 向量检索权重
            bm25_weight: BM25检索权重
            rerank: 是否启用reranking
            rerank_model: reranking模型名称
        """
        self.vector_weight = vector_weight
        self.bm25_weight = bm25_weight
        self.rerank = rerank
        self.rerank_model = rerank_model
        self.bm25_index: Optional[BM25Index] = None
        self._vector_searcher = None
        
    def set_bm25_index(self, bm25_index: BM25Index):
        """设置BM25索引"""
        self.bm25_index = bm25_index
    
    def set_vector_searcher(self, vector_searcher):
        """设置向量搜索器"""
        self._vector_searcher = vector_searcher
    
    async def search(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_k: int = 10,
        min_similarity: float = 0.0
    ) -> List[Dict[str, Any]]:
        """
        执行混合搜索
        
        Args:
            query: 查询文本
            documents: 文档列表 [{id, title, content, ...}, ...]
            top_k: 返回数量
            min_similarity: 最小相似度
            
        Returns:
            排序后的结果列表
        """
        if not documents:
            return []
        
        _get_logger().info(f"执行混合搜索: {query[:50]}..., 文档数: {len(documents)}")
        
        # 1. BM25检索
        bm25_results = self._bm25_search(query, documents)
        
        # 2. 向量检索
        vector_results = await self._vector_search(query, documents) if self._vector_searcher else {}
        
        # 3. 分数融合
        fused_scores = self._fuse_scores(bm25_results, vector_results, documents)
        
        # 4. Reranking
        if self.rerank and len(fused_scores) > top_k:
            fused_scores = await self._rerank(query, fused_scores, documents)
        
        # 5. 返回top_k
        results = []
        for doc_id, score in sorted(fused_scores.items(), key=lambda x: x[1], reverse=True)[:top_k]:
            doc = next((d for d in documents if d.get('id') == doc_id), None)
            if doc:
                results.append({
                    **doc,
                    'hybrid_score': score,
                    'bm25_score': bm25_results.get(doc_id, 0),
                    'vector_score': vector_results.get(doc_id, 0)
                })
        
        _get_logger().info(f"混合搜索完成，返回 {len(results)} 个结果")
        return results
    
    def _bm25_search(
        self,
        query: str,
        documents: List[Dict[str, Any]]
    ) -> Dict[str, float]:
        """BM25搜索"""
        # 动态构建BM25索引
        bm25 = BM25Index()
        for doc in documents:
            content = f"{doc.get('title', '')} {doc.get('content', '')}"
            bm25.add_document(doc.get('id', doc.get('knowledge_id', '')), content)
        bm25.build()
        
        results = bm25.search(query, top_k=len(documents))
        
        # 归一化分数
        max_score = max((r.score for r in results), default=1)
        return {
            r.doc_id: r.score / max_score if max_score > 0 else 0
            for r in results
        }
    
    async def _vector_search(
        self,
        query: str,
        documents: List[Dict[str, Any]]
    ) -> Dict[str, float]:
        """向量搜索"""
        if not self._vector_searcher:
            # 如果没有向量搜索器，返回均匀分布的低分
            return {doc.get('id', doc.get('knowledge_id', '')): 0.1 for doc in documents}
        
        try:
            # 使用向量搜索器
            results = await self._vector_searcher.search(query, top_k=len(documents))
            
            # 转换为dict
            scores = {}
            max_sim = 0
            min_sim = float('inf')
            for r in results:
                doc_id = r.get('knowledge_id', r.get('id', ''))
                sim = r.get('similarity', 0)
                scores[doc_id] = sim
                max_sim = max(max_sim, sim)
                min_sim = min(min_sim, sim)
            
            # 如果只有单一结果，设为1.0
            if max_sim == min_sim and len(scores) == 1:
                return {k: 1.0 for k in scores}
            
            # 归一化到0-1范围
            if max_sim > min_sim:
                scores = {k: (v - min_sim) / (max_sim - min_sim) if max_sim != min_sim else 1.0 for k, v in scores.items()}
            
            return scores
        except Exception as e:
            _get_logger().error(f"向量搜索失败: {e}")
            # 返回均匀分数
            return {doc.get('id', doc.get('knowledge_id', '')): 0.1 for doc in documents}
    
    def _fuse_scores(
        self,
        bm25_scores: Dict[str, float],
        vector_scores: Dict[str, float],
        documents: List[Dict[str, Any]]
    ) -> Dict[str, float]:
        """融合分数"""
        fused = {}
        
        for doc in documents:
            doc_id = doc.get('id', doc.get('knowledge_id', ''))
            bm25 = bm25_scores.get(doc_id, 0)
            vector = vector_scores.get(doc_id, 0)
            
            # 线性组合
            fused[doc_id] = self.bm25_weight * bm25 + self.vector_weight * vector
        
        return fused
    
    async def _rerank(
        self,
        query: str,
        scores: Dict[str, float],
        documents: List[Dict[str, Any]]
    ) -> Dict[str, float]:
        """
        Reranking重排序
        
        使用交叉编码器对top结果进行精细排序
        """
        # 获取top结果
        top_docs = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:20]
        
        try:
            # 尝试使用sentence-transformers的CrossEncoder
            from sentence_transformers import CrossEncoder
            
            if not hasattr(self, '_cross_encoder') or self._cross_encoder is None:
                model_name = self.rerank_model or "cross-encoder/ms-marco-MiniLM-L-6-v2"
                self._cross_encoder = CrossEncoder(model_name)
            
            # 准备cross-encoder输入
            cross_inputs = [
                (query, f"{doc.get('title', '')} {doc.get('content', '')}")
                for doc_id, _ in top_docs
                for doc in documents if doc.get('id', doc.get('knowledge_id', '')) == doc_id
            ]
            
            if cross_inputs:
                # 获取cross-encoder分数
                cross_scores = self._cross_encoder.predict(cross_inputs)
                
                # 更新分数
                for i, (doc_id, _) in enumerate(top_docs):
                    if i < len(cross_scores):
                        # 融合原始分数和cross-encoder分数
                        original_score = scores[doc_id]
                        cross_score = (cross_scores[i] + 1) / 2  # 归一化到0-1
                        scores[doc_id] = 0.3 * original_score + 0.7 * cross_score
            
        except ImportError:
            _get_logger().warning("sentence-transformers未安装，跳过reranking")
        except Exception as e:
            _get_logger().error(f"Reranking失败: {e}")
        
        return scores


# 便捷函数
def create_hybrid_searcher(
    vector_weight: float = 0.6,
    bm25_weight: float = 0.4,
    enable_rerank: bool = True
) -> HybridSearcher:
    """创建混合搜索器"""
    return HybridSearcher(
        vector_weight=vector_weight,
        bm25_weight=bm25_weight,
        rerank=enable_rerank
    )
