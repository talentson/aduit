#!/usr/bin/env python3
"""
向量索引功能测试
验证向量维度修复后的检索功能
"""

import asyncio
import sys
from pathlib import Path

# 添加项目根目录到Python路径
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import numpy as np
import faiss
from sentence_transformers import SentenceTransformer
from app.services.vector_index import VectorIndexConfig, FAISSVectorIndex
from app.core.logger import logger

class VectorIndexTestSuite:
    """向量索引测试套件"""
    
    def __init__(self):
        self.config = VectorIndexConfig()
        self.vector_index = FAISSVectorIndex(self.config)
        
    def test_configuration(self):
        """测试配置正确性"""
        logger.info("测试向量索引配置...")
        
        issues = []
        
        # 1. 检查向量维度
        expected_dim = 384  # sentence-transformers/all-MiniLM-L6-v2 输出维度
        actual_dim = self.config.VECTOR_DIM
        
        if actual_dim != expected_dim:
            issues.append(f"向量维度配置错误: 期望={expected_dim}, 实际={actual_dim}")
        else:
            logger.success(f"向量维度配置正确: {actual_dim}")
        
        # 2. 检查模型路径
        model_name = self.config.EMBEDDING_MODEL
        if not model_name:
            issues.append("模型名称未配置")
        else:
            logger.success(f"模型配置: {model_name}")
        
        # 3. 检查索引路径
        index_dir = self.config.INDEX_DIR
        if not index_dir.exists():
            logger.warning(f"索引目录不存在: {index_dir}")
        else:
            logger.success(f"索引目录: {index_dir}")
        
        return issues
    
    async def test_embedding_model(self):
        """测试嵌入模型"""
        logger.info("测试嵌入模型...")
        
        try:
            # 加载模型
            model = SentenceTransformer(self.config.EMBEDDING_MODEL)
            
            # 测试样本
            test_texts = [
                "这是一段测试文本",
                "审计工作流程",
                "财务违规行为",
                "采购合规性检查"
            ]
            
            # 生成嵌入
            embeddings = model.encode(test_texts, normalize_embeddings=True)
            
            # 检查维度
            actual_dim = embeddings.shape[1]
            expected_dim = self.config.VECTOR_DIM
            
            if actual_dim != expected_dim:
                logger.error(f"嵌入维度不匹配: 模型输出={actual_dim}, 配置={expected_dim}")
                return False
            
            # 检查嵌入质量
            norms = np.linalg.norm(embeddings, axis=1)
            avg_norm = np.mean(norms)
            
            # 归一化后的嵌入应该接近1
            if abs(avg_norm - 1.0) > 0.1:
                logger.warning(f"嵌入归一化可能有问题: 平均范数={avg_norm:.4f}")
            
            # 检查相似度计算
            similarity = np.dot(embeddings[0], embeddings[1])
            logger.info(f"样本相似度: {similarity:.4f}")
            
            logger.success(f"模型加载成功，输出维度: {actual_dim}")
            logger.success(f"测试文本嵌入完成: {len(test_texts)} 条")
            
            return True
            
        except Exception as e:
            logger.error(f"模型测试失败: {e}")
            return False
    
    async def test_index_creation(self):
        """测试索引创建"""
        logger.info("测试索引创建...")
        
        try:
            # 创建测试数据
            test_texts = [
                "财务违规审计程序", "采购合规性要求", "资金管理规范",
                "审计工作底稿模板", "内部控制评价", "风险评估方法",
                "合规性检查清单", "审计证据收集", "问题分类标准",
                "报告生成规范"
            ]
            
            test_ids = [f"test_{i}" for i in range(len(test_texts))]
            
            # 加载模型
            model = SentenceTransformer(self.config.EMBEDDING_MODEL)
            embeddings = model.encode(test_texts, normalize_embeddings=True)
            
            # 创建索引
            if len(test_texts) > 5:
                # 使用IVF索引
                quantizer = faiss.IndexFlatIP(self.config.VECTOR_DIM)
                index = faiss.IndexIVFFlat(
                    quantizer, 
                    self.config.VECTOR_DIM, 
                    min(10, len(test_texts)//2),
                    faiss.METRIC_INNER_PRODUCT
                )
                
                # 训练索引
                index.train(embeddings.astype(np.float32))
                index.add(embeddings.astype(np.float32))
            else:
                # 简单索引
                index = faiss.IndexFlatIP(self.config.VECTOR_DIM)
                index.add(embeddings.astype(np.float32))
            
            # 测试搜索
            test_query = "财务审计"
            query_embedding = model.encode([test_query], normalize_embeddings=True)
            
            k = min(3, index.ntotal)
            distances, indices = index.search(
                query_embedding.astype(np.float32), k
            )
            
            logger.success(f"索引创建成功，包含 {index.ntotal} 个向量")
            logger.info(f"查询: '{test_query}'")
            
            for i in range(k):
                idx = indices[0][i]
                if 0 <= idx < len(test_texts):
                    logger.info(f"  结果 {i+1}: {test_texts[idx]} (距离: {distances[0][i]:.4f})")
            
            return True
            
        except Exception as e:
            logger.error(f"索引创建测试失败: {e}")
            return False
    
    async def test_hybrid_search_integration(self):
        """测试混合搜索集成"""
        logger.info("测试混合搜索集成...")
        
        try:
            # 导入相关模块
            from app.services.unified_knowledge_base import UnifiedKnowledgeBase
            
            # 创建知识库实例
            kb = UnifiedKnowledgeBase()
            
            # 获取知识库状态
            status = await kb.get_status()
            
            if status.get("use_simple_mode", False):
                logger.warning("知识库处于简化模式，无法测试向量搜索")
                return False
            
            # 测试搜索功能
            test_queries = [
                ("财务违规", 5),
                ("采购", 3),
                ("审计程序", 5),
            ]
            
            for query, top_k in test_queries:
                logger.info(f"测试查询: '{query}' (top_k={top_k})")
                
                try:
                    results = await kb.search(query, top_k=top_k)
                    
                    if results and len(results) > 0:
                        logger.success(f"  找到 {len(results)} 个结果")
                        for i, result in enumerate(results[:3]):
                            logger.info(f"    {i+1}. {result.get('title', '无标题')}")
                    else:
                        logger.warning("  未找到结果")
                        
                except Exception as e:
                    logger.error(f"  搜索失败: {e}")
            
            return True
            
        except Exception as e:
            logger.error(f"混合搜索测试失败: {e}")
            return False
    
    async def run_all_tests(self):
        """运行所有测试"""
        logger.info("开始向量索引功能测试")
        logger.info("=" * 50)
        
        test_results = {}
        
        # 1. 配置测试
        config_issues = self.test_configuration()
        if config_issues:
            logger.error("配置测试失败:")
            for issue in config_issues:
                logger.error(f"  - {issue}")
            test_results["configuration"] = False
        else:
            test_results["configuration"] = True
        
        # 2. 模型测试
        model_test = await self.test_embedding_model()
        test_results["embedding_model"] = model_test
        
        # 3. 索引创建测试
        index_test = await self.test_index_creation()
        test_results["index_creation"] = index_test
        
        # 4. 混合搜索测试
        hybrid_test = await self.test_hybrid_search_integration()
        test_results["hybrid_search"] = hybrid_test
        
        # 汇总结果
        logger.info("\n" + "=" * 50)
        logger.info("测试结果汇总")
        logger.info("=" * 50)
        
        total_tests = len(test_results)
        passed_tests = sum(1 for result in test_results.values() if result)
        
        for test_name, result in test_results.items():
            status = "✅ 通过" if result else "❌ 失败"
            logger.info(f"{test_name:20} {status}")
        
        logger.info("-" * 50)
        logger.info(f"总计: {passed_tests}/{total_tests} 通过")
        
        return passed_tests == total_tests

async def main():
    """主函数"""
    print("向量索引功能测试工具")
    print("=" * 50)
    
    # 创建测试套件
    test_suite = VectorIndexTestSuite()
    
    # 运行测试
    success = await test_suite.run_all_tests()
    
    if success:
        print("\n" + "=" * 50)
        print("✅ 所有测试通过！向量索引功能正常")
        print("=" * 50)
    else:
        print("\n" + "=" * 50)
        print("❌ 测试失败，请检查问题并修复")
        print("=" * 50)
    
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    asyncio.run(main())