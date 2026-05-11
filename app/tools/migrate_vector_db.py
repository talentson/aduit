"""
向量数据库迁移工具
从旧的Pickle/FAISS存储迁移到ChromaDB

v5.0.0 新增模块
"""

import os
import pickle
from app.core.logger import logger
from pathlib import Path
from typing import List, Dict, Any
from app.services.vector_store import ChromaVectorStore

# logger migrated to app.core.logger
class VectorDBMigrator:
    """向量数据库迁移器"""
    
    def __init__(self, old_db_path: str = "vector_db", new_db_path: str = "vector_db/chroma"):
        """
        初始化迁移器
        
        Args:
            old_db_path: 旧数据库路径
            new_db_path: 新数据库路径
        """
        self.old_db_path = Path(old_db_path)
        self.new_db_path = new_db_path
        self.new_store = ChromaVectorStore(persist_dir=new_db_path)
    
    def migrate_from_pickle(self) -> Dict[str, Any]:
        """
        从Pickle存储迁移到ChromaDB
        
        Returns:
            迁移报告
        """
        logger.info("=" * 60)
        logger.info("开始向量数据库迁移...")
        logger.info("=" * 60)
        
        report = {
            'total': 0,
            'success': 0,
            'failed': 0,
            'errors': []
        }
        
        # 检查旧数据库文件
        vectors_file = self.old_db_path / "vectors.pkl"
        metadata_file = self.old_db_path / "metadata.pkl"
        
        if not vectors_file.exists():
            logger.warning(f"旧向量文件不存在: {vectors_file}")
            return report
        
        try:
            # 读取旧数据
            logger.info(f"读取旧向量数据: {vectors_file}")
            with open(vectors_file, 'rb') as f:
                old_vectors = pickle.load(f)
            
            logger.info(f"读取旧元数据: {metadata_file}")
            old_metadata = {}
            if metadata_file.exists():
                with open(metadata_file, 'rb') as f:
                    old_metadata = pickle.load(f)
            
            # 转换数据格式
            logger.info("转换数据格式...")
            
            ids = []
            embeddings = []
            documents = []
            metadatas = []
            
            for vector_id, vector_data in old_vectors.items():
                try:
                    # 提取向量和文档
                    if isinstance(vector_data, dict):
                        embedding = vector_data.get('embedding', vector_data.get('vector', []))
                        document = vector_data.get('text', vector_data.get('document', ''))
                    else:
                        # 假设是numpy数组或其他格式
                        embedding = list(vector_data) if hasattr(vector_data, '__iter__') else []
                        document = ''
                    
                    # 检查向量维度
                    if len(embedding) != 4096:
                        logger.warning(f"向量{vector_id}维度不正确: {len(embedding)},跳过")
                        report['failed'] += 1
                        continue
                    
                    ids.append(str(vector_id))
                    embeddings.append(embedding)
                    documents.append(document)
                    metadatas.append(old_metadata.get(str(vector_id), {}))
                    
                    report['total'] += 1
                    
                except Exception as e:
                    logger.error(f"处理向量{vector_id}失败: {e}")
                    report['failed'] += 1
                    report['errors'].append(f"向量{vector_id}: {str(e)}")
            
            # 批量写入新数据库
            if ids:
                logger.info(f"批量写入{len(ids)}条向量到ChromaDB...")
                import asyncio
                asyncio.run(self.new_store.add_vectors(ids, embeddings, documents, metadatas))
                report['success'] = len(ids)
            
            logger.info("=" * 60)
            logger.info("迁移完成!")
            logger.info(f"总计: {report['total']} 条")
            logger.info(f"成功: {report['success']} 条")
            logger.info(f"失败: {report['failed']} 条")
            logger.info("=" * 60)
            
            return report
            
        except Exception as e:
            logger.error(f"迁移失败: {e}")
            report['errors'].append(str(e))
            return report
    
    def migrate_from_faiss(self, index_file: str = "knowledge_vectors.index") -> Dict[str, Any]:
        """
        从FAISS索引迁移到ChromaDB
        
        Args:
            index_file: FAISS索引文件名
            
        Returns:
            迁移报告
        """
        logger.info("=" * 60)
        logger.info("开始FAISS索引迁移...")
        logger.info("=" * 60)
        
        report = {
            'total': 0,
            'success': 0,
            'failed': 0,
            'errors': []
        }
        
        try:
            import faiss
            import numpy as np
            
            # 加载FAISS索引
            index_path = self.old_db_path / index_file
            if not index_path.exists():
                logger.warning(f"FAISS索引文件不存在: {index_path}")
                return report
            
            logger.info(f"加载FAISS索引: {index_path}")
            index = faiss.read_index(str(index_path))
            
            # 加载ID映射
            id_map_file = self.old_db_path / "knowledge_vectors.id_map"
            id_map = {}
            reverse_map = {}
            
            if id_map_file.exists():
                with open(id_map_file, 'rb') as f:
                    data = pickle.load(f)
                    id_map = data.get('id_map', {})
                    reverse_map = data.get('reverse_map', {})
            
            # 提取向量
            logger.info(f"提取{index.ntotal}个向量...")
            vectors = index.reconstruct_n(0, index.ntotal)
            
            # 转换数据格式
            ids = []
            embeddings = []
            documents = []
            metadatas = []
            
            for i in range(index.ntotal):
                try:
                    # 获取向量ID
                    vector_id = reverse_map.get(i, f"vector_{i}")
                    embedding = vectors[i].tolist()
                    
                    # 检查向量维度
                    if len(embedding) != 4096:
                        logger.warning(f"向量{vector_id}维度不正确: {len(embedding)},跳过")
                        report['failed'] += 1
                        continue
                    
                    ids.append(str(vector_id))
                    embeddings.append(embedding)
                    documents.append(f"Document {vector_id}")  # FAISS不存储文档内容
                    metadatas.append({})
                    
                    report['total'] += 1
                    
                except Exception as e:
                    logger.error(f"处理向量{i}失败: {e}")
                    report['failed'] += 1
                    report['errors'].append(f"向量{i}: {str(e)}")
            
            # 批量写入新数据库
            if ids:
                logger.info(f"批量写入{len(ids)}条向量到ChromaDB...")
                import asyncio
                asyncio.run(self.new_store.add_vectors(ids, embeddings, documents, metadatas))
                report['success'] = len(ids)
            
            logger.info("=" * 60)
            logger.info("迁移完成!")
            logger.info(f"总计: {report['total']} 条")
            logger.info(f"成功: {report['success']} 条")
            logger.info(f"失败: {report['failed']} 条")
            logger.info("=" * 60)
            
            return report
            
        except ImportError:
            logger.error("FAISS未安装,无法迁移")
            report['errors'].append("FAISS未安装")
            return report
        except Exception as e:
            logger.error(f"迁移失败: {e}")
            report['errors'].append(str(e))
            return report


def run_migration(source_type: str = "pickle"):
    """
    执行迁移
    
    Args:
        source_type: 源数据库类型(pickle/faiss)
    """
    migrator = VectorDBMigrator()
    
    if source_type == "pickle":
        return migrator.migrate_from_pickle()
    elif source_type == "faiss":
        return migrator.migrate_from_faiss()
    else:
        raise ValueError(f"不支持的源数据库类型: {source_type}")


if __name__ == "__main__":
    # 命令行执行迁移
    import sys
    
    source_type = sys.argv[1] if len(sys.argv) > 1 else "pickle"
    
    logger.info(f"开始迁移,源类型: {source_type}")
    report = run_migration(source_type)
    
    logger.info("\n迁移报告:")
    logger.info(f"总计: {report['total']}")
    logger.info(f"成功: {report['success']}")
    logger.info(f"失败: {report['failed']}")
    
    if report['errors']:
        logger.info("\n错误列表:")
        for error in report['errors']:
            logger.info(f"  - {error}")
