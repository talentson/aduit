"""
CrossEncoder集成脚本
实现重排序功能
"""

import os
from typing import List, Tuple
from loguru import logger
from pathlib import Path


class CrossEncoderReranker:
    """CrossEncoder重排序器"""
    
    def __init__(self, model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"):
        self.model_name = model_name
        self.model = None
        self._initialized = False
    
    def initialize(self):
        """初始化CrossEncoder模型"""
        if self._initialized:
            return
        
        logger.info(f"初始化CrossEncoder模型: {self.model_name}")
        
        try:
            from sentence_transformers import CrossEncoder
            self.model = CrossEncoder(self.model_name)
            self._initialized = True
            logger.info("CrossEncoder模型加载成功")
        except ImportError:
            logger.warning("sentence-transformers未安装,使用降级方案")
            self.model = None
            self._initialized = True
        except Exception as e:
            logger.error(f"CrossEncoder模型加载失败: {e}")
            self.model = None
            self._initialized = True
    
    def rerank(
        self,
        query: str,
        documents: List[str],
        top_k: int = 10
    ) -> List[Tuple[int, float]]:
        """
        重排序文档
        
        Args:
            query: 查询文本
            documents: 文档列表
            top_k: 返回前k个结果
        
        Returns:
            重排序后的(文档索引, 分数)列表
        """
        if not self._initialized:
            self.initialize()
        
        if self.model is None:
            # 降级方案: 使用简单的关键词匹配
            return self._fallback_rerank(query, documents, top_k)
        
        # 使用CrossEncoder计算分数
        pairs = [(query, doc) for doc in documents]
        scores = self.model.predict(pairs)
        
        # 排序
        ranked_indices = sorted(
            range(len(scores)),
            key=lambda i: scores[i],
            reverse=True
        )
        
        # 返回top_k结果
        results = [(idx, float(scores[idx])) for idx in ranked_indices[:top_k]]
        
        return results
    
    def _fallback_rerank(
        self,
        query: str,
        documents: List[str],
        top_k: int
    ) -> List[Tuple[int, float]]:
        """降级重排序方案"""
        logger.warning("使用降级重排序方案")
        
        # 简单的关键词匹配
        query_words = set(query.lower().split())
        scores = []
        
        for doc in documents:
            doc_words = set(doc.lower().split())
            # Jaccard相似度
            intersection = len(query_words & doc_words)
            union = len(query_words | doc_words)
            score = intersection / union if union > 0 else 0
            scores.append(score)
        
        # 排序
        ranked_indices = sorted(
            range(len(scores)),
            key=lambda i: scores[i],
            reverse=True
        )
        
        return [(idx, scores[idx]) for idx in ranked_indices[:top_k]]
    
    def is_available(self) -> bool:
        """检查CrossEncoder是否可用"""
        if not self._initialized:
            self.initialize()
        return self.model is not None


class HybridSearchPipeline:
    """混合搜索管道"""
    
    def __init__(self):
        self.reranker = CrossEncoderReranker()
    
    async def search(
        self,
        query: str,
        vector_search_func,
        top_k: int = 20,
        rerank_top_k: int = 10
    ) -> List[dict]:
        """
        混合搜索
        
        Args:
            query: 查询文本
            vector_search_func: 向量搜索函数
            top_k: 向量搜索返回数量
            rerank_top_k: 重排序后返回数量
        
        Returns:
            搜索结果列表
        """
        logger.info(f"执行混合搜索: query='{query}'")
        
        # 1. 向量检索
        vector_results = await vector_search_func(query, top_k)
        
        if not vector_results:
            return []
        
        # 2. 提取文档文本
        documents = [result.get('content', '') for result in vector_results]
        
        # 3. 重排序
        reranked = self.reranker.rerank(query, documents, rerank_top_k)
        
        # 4. 组合结果
        final_results = []
        for idx, score in reranked:
            result = vector_results[idx].copy()
            result['rerank_score'] = score
            final_results.append(result)
        
        logger.info(f"搜索完成,返回{len(final_results)}个结果")
        
        return final_results


def download_crossencoder_model(model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"):
    """下载CrossEncoder模型"""
    logger.info(f"下载CrossEncoder模型: {model_name}")
    
    try:
        from sentence_transformers import CrossEncoder
        
        # 设置模型缓存目录
        cache_dir = Path("models/crossencoder")
        cache_dir.mkdir(parents=True, exist_ok=True)
        
        os.environ['SENTENCE_TRANSFORMERS_HOME'] = str(cache_dir)
        
        # 下载模型
        model = CrossEncoder(model_name)
        
        logger.info(f"模型已下载到: {cache_dir}")
        
        # 测试模型
        test_score = model.predict([("测试查询", "测试文档")])
        logger.info(f"模型测试成功,分数: {test_score}")
        
        return True
    except Exception as e:
        logger.error(f"模型下载失败: {e}")
        return False


def main():
    """主函数"""
    print("=" * 60)
    print("CrossEncoder集成")
    print("=" * 60)
    
    # 1. 下载模型
    success = download_crossencoder_model()
    
    if success:
        print("\n✅ CrossEncoder模型下载成功")
        
        # 2. 测试重排序
        reranker = CrossEncoderReranker()
        reranker.initialize()
        
        query = "审计发现问题"
        documents = [
            "审计过程中发现了财务违规问题",
            "预算管理存在不足",
            "采购流程符合规定",
            "发现违反八项规定的问题",
        ]
        
        results = reranker.rerank(query, documents, top_k=3)
        
        print("\n重排序结果:")
        for idx, score in results:
            print(f"  [{idx}] 分数: {score:.4f} - {documents[idx][:50]}")
    else:
        print("\n❌ CrossEncoder模型下载失败")
        print("将使用降级方案(关键词匹配)")


if __name__ == "__main__":
    main()
