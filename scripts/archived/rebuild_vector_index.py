#!/usr/bin/env python3
"""
向量索引重建脚本
修复向量维度配置错误并重建FAISS索引
"""

import asyncio
import os
import sys
from pathlib import Path

# 添加项目根目录到Python路径
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.services.unified_knowledge_base import UnifiedKnowledgeBase
from app.services.vector_index import FAISSVectorIndex, VectorIndexConfig
from app.core.logger import logger

async def rebuild_vector_index():
    """重建向量索引"""
    try:
        logger.info("开始重建向量索引...")
        
        # 1. 初始化向量索引配置
        config = VectorIndexConfig()
        vector_index = FAISSVectorIndex(config)
        
        logger.info(f"使用向量维度: {config.VECTOR_DIM}")
        logger.info(f"使用模型: {config.EMBEDDING_MODEL}")
        
        # 2. 获取知识库数据
        knowledge_base = UnifiedKnowledgeBase()
        all_knowledge = await knowledge_base.get_knowledge_list(limit=1000)
        
        if not all_knowledge:
            logger.error("无法获取知识库数据")
            return False
            
        logger.info(f"获取到 {len(all_knowledge)} 条知识库数据")
        
        # 3. 清理旧索引
        index_dir = config.INDEX_DIR
        if index_dir.exists():
            # 备份旧索引
            backup_dir = Path("data/vector_index_backup")
            backup_dir.mkdir(parents=True, exist_ok=True)
            
            import shutil
            import datetime
            
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = backup_dir / f"vector_index_{timestamp}"
            
            if index_dir.exists():
                shutil.copytree(index_dir, backup_path)
                logger.info(f"已备份旧索引到: {backup_path}")
                
                # 清理旧索引
                for file in index_dir.glob("*"):
                    file.unlink()
                logger.info("已清理旧索引")
        
        # 4. 重建索引
        logger.info("开始生成向量嵌入...")
        
        # 准备知识内容
        knowledge_contents = []
        knowledge_ids = []
        
        for item in all_knowledge:
            if isinstance(item, dict):
                content = item.get("content", "")
                knowledge_id = item.get("knowledge_id", "")
            else:
                content = item.content if hasattr(item, "content") else ""
                knowledge_id = item.knowledge_id if hasattr(item, "knowledge_id") else ""
                
            if content and knowledge_id:
                knowledge_contents.append(content[:1000])  # 限制长度
                knowledge_ids.append(knowledge_id)
        
        logger.info(f"准备处理 {len(knowledge_contents)} 项知识")
        
        # 初始化模型
        if vector_index.embedding_model is None:
            from sentence_transformers import SentenceTransformer
            try:
                vector_index.embedding_model = SentenceTransformer(config.EMBEDDING_MODEL)
                logger.info("模型加载成功")
            except Exception as e:
                logger.error(f"模型加载失败: {e}")
                return False
        
        # 生成嵌入
        try:
            embeddings = vector_index.embedding_model.encode(
                knowledge_contents,
                show_progress_bar=True,
                normalize_embeddings=True,
                convert_to_numpy=True
            )
            logger.info(f"生成 {embeddings.shape[0]} 个嵌入向量")
            
            # 检查维度是否匹配
            if embeddings.shape[1] != config.VECTOR_DIM:
                logger.warning(f"嵌入维度不匹配: 实际={embeddings.shape[1]}, 配置={config.VECTOR_DIM}")
                # 更新配置中的维度
                config.VECTOR_DIM = embeddings.shape[1]
            
            # 创建索引目录
            os.makedirs(config.INDEX_DIR, exist_ok=True)
            
            # 构建索引
            if len(knowledge_contents) > 0:
                # 使用IVF索引提高检索效率
                if len(knowledge_contents) > 100:
                    quantizer = faiss.IndexFlatIP(config.VECTOR_DIM)
                    vector_index.index = faiss.IndexIVFFlat(
                        quantizer, 
                        config.VECTOR_DIM, 
                        min(100, len(knowledge_contents)//10),
                        faiss.METRIC_INNER_PRODUCT
                    )
                    
                    # 训练索引
                    vector_index.index.train(embeddings.astype(np.float32))
                    vector_index.index.add(embeddings.astype(np.float32))
                else:
                    # 数据量小，使用简单索引
                    vector_index.index = faiss.IndexFlatIP(config.VECTOR_DIM)
                    vector_index.index.add(embeddings.astype(np.float32))
                
                # 保存索引
                index_file = config.INDEX_DIR / config.INDEX_FILE
                faiss.write_index(vector_index.index, str(index_file))
                
                # 保存ID映射
                import pickle
                id_map_file = config.INDEX_DIR / config.ID_MAP_FILE
                with open(id_map_file, 'wb') as f:
                    pickle.dump({
                        "id_map": vector_index.id_map,
                        "reverse_map": vector_index.reverse_map,
                        "knowledge_ids": knowledge_ids
                    }, f)
                
                # 保存元数据
                metadata_file = config.INDEX_DIR / config.METADATA_FILE
                with open(metadata_file, 'w') as f:
                    json.dump({
                        "vector_dim": config.VECTOR_DIM,
                        "knowledge_count": len(knowledge_contents),
                        "embedding_model": config.EMBEDDING_MODEL,
                        "created_at": datetime.datetime.now().isoformat(),
                        "faiss_index_type": "IndexIVFFlat" if len(knowledge_contents) > 100 else "IndexFlatIP"

                    }, f, indent=2)
                
                logger.success(f"索引重建成功！保存到: {index_file}")
                logger.info(f"向量维度: {config.VECTOR_DIM}")
                logger.info(f"嵌入数量: {len(knowledge_contents)}")
                
                # 5. 验证索引
                logger.info("开始验证索引...")
                await validate_index(vector_index, knowledge_contents, knowledge_ids)
                
                return True
            else:
                logger.warning("没有生成嵌入数据")
                return False
                
        except Exception as e:
            logger.error(f"索引重建失败: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return False
            
    except Exception as e:
        logger.error(f"重建过程失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return False

async def validate_index(vector_index, test_contents, test_ids):
    """验证索引功能"""
    try:
        logger.info("验证索引功能...")
        
        # 选择几个测试查询
        test_queries = [
            "财务违规",
            "采购合规",
            "审计程序",
            "资金管理"
        ]
        
        for query in test_queries:
            # 使用相同的模型生成查询嵌入
            query_embedding = vector_index.embedding_model.encode(
                query,
                normalize_embeddings=True,
                convert_to_numpy=True
            )
            
            # 搜索
            if vector_index.index:
                k = min(5, vector_index.index.ntotal)
                distances, indices = vector_index.index.search(
                    query_embedding.astype(np.float32).reshape(1, -1),
                    k
                )
                
                logger.info(f"查询: '{query}'")
                logger.info(f"  前 {k} 个结果:")
                for i, (dist, idx) in enumerate(zip(distances[0], indices[0])):
                    result_idx = int(idx)
                    if 0 <= result_idx < len(test_contents):
                        snippet = test_contents[result_idx][:100]
                        logger.info(f"    {i+1}. 距离: {dist:.4f}")
                        logger.info(f"      内容: {snippet}...")
                    else:
                        logger.warning(f"    {i+1}. 索引超出范围: {result_idx}")
                        
        logger.success("索引验证完成")
        return True
        
    except Exception as e:
        logger.error(f"索引验证失败: {e}")
        return False

def main():
    """主函数"""
    print("=" * 60)
    print("向量索引重建工具")
    print("=" * 60)
    
    print("修复向量维度配置错误并重建FAISS索引")
    print("")
    
    # 检查是否要备份
    backup_dir = Path("data/vector_index_backup")
    if backup_dir.exists():
        import datetime
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        print(f"当前备份时间戳: {timestamp}")
    
    # 询问确认
    confirm = input("确定要重建向量索引吗？(y/n): ")
    if confirm.lower() != "y":
        print("操作已取消")
        return
        
    # 执行重建
    success = asyncio.run(rebuild_vector_index())
    
    if success:
        print("\n" + "=" * 60)
        print("✅ 向量索引重建成功！")
        print("=" * 60)
        print("\n下一步：")
        print("1. 重启审计系统服务")
        print("2. 运行验证测试")
        print("3. 检查知识库搜索功能")
    else:
        print("\n" + "=" * 60)
        print("❌ 向量索引重建失败")
        print("=" * 60)
        print("\n请检查错误信息并重试")
        
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()