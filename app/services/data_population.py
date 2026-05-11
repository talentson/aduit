"""
数据填充服务
实现向量库数据填充功能
"""

import json
from app.core.logger import logger
from pathlib import Path
from typing import List, Dict, Any

from app.core.logger import logger
from app.services.vector_store import get_vector_store


class DataPopulationService:
    """
    数据填充服务
    负责从知识库提取数据并填充到向量库
    """

    def __init__(self):
        """
        初始化数据填充服务
        """
        self.vector_store = get_vector_store()
        self.knowledge_base_path = Path("app/data/knowledge_index.json")

    def populate_vector_store(self) -> Dict[str, Any]:
        """
        填充向量库

        Returns:
            Dict[str, Any]: 填充结果统计信息
        """
        try:
            # 加载知识库数据
            knowledge_data = self._load_knowledge_base()
            if not knowledge_data:
                return {"success": False, "error": "知识库数据加载失败"}

            # 提取文本内容
            documents = self._extract_documents(knowledge_data)
            logger.info(f"提取到 {len(documents)} 个文档")

            # 生成向量并导入
            result = self._import_to_vector_store(documents)
            
            return {
                "success": True,
                "total_documents": len(documents),
                "imported_documents": result.get("imported", 0),
                "failed_documents": result.get("failed", 0)
            }

        except Exception as e:
            logger.error(f"填充向量库失败: {str(e)}")
            return {"success": False, "error": str(e)}

    def _load_knowledge_base(self) -> Dict[str, Any]:
        """
        加载知识库数据

        Returns:
            Dict[str, Any]: 知识库数据
        """
        try:
            if not self.knowledge_base_path.exists():
                logger.error(f"知识库文件不存在: {self.knowledge_base_path}")
                return {}

            with open(self.knowledge_base_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            logger.info("知识库数据加载成功")
            return data
        except Exception as e:
            logger.error(f"加载知识库失败: {str(e)}")
            return {}

    def _extract_documents(self, knowledge_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        从知识库数据中提取文档

        Args:
            knowledge_data: 知识库数据

        Returns:
            List[Dict[str, Any]]: 文档列表
        """
        documents = []

        # 提取法规条文
        if "audit_regulations" in knowledge_data:
            for reg in knowledge_data["audit_regulations"]:
                document = {
                    "id": f"reg_{reg.get('id', '')}",
                    "content": reg.get("content", ""),
                    "metadata": {
                        "type": "法规条文",
                        "title": reg.get("name", ""),
                        "category": reg.get("category", ""),
                        "version": reg.get("version", ""),
                        "key_points": ", ".join(reg.get("key_points", []))
                    }
                }
                documents.append(document)

        # 提取审计问题
        if "audit_issues" in knowledge_data:
            for issue in knowledge_data["audit_issues"]:
                document = {
                    "id": f"issue_{issue.get('id', '')}",
                    "content": issue.get("description", ""),
                    "metadata": {
                        "type": "审计问题",
                        "category": issue.get("category", ""),
                        "severity": issue.get("severity", ""),
                        "keywords": ", ".join(issue.get("keywords", [])),
                        "regulations": ", ".join(issue.get("regulations", []))
                    }
                }
                documents.append(document)

        # 提取审计案例
        if "audit_cases" in knowledge_data:
            for case in knowledge_data["audit_cases"]:
                document = {
                    "id": f"case_{case.get('id', '')}",
                    "content": case.get("summary", ""),
                    "metadata": {
                        "type": "审计案例",
                        "title": case.get("title", ""),
                        "category": case.get("category", ""),
                        "case_type": case.get("case_type", ""),
                        "key_facts": ", ".join(case.get("key_facts", [])),
                        "legal_basis": ", ".join(case.get("legal_basis", []))
                    }
                }
                documents.append(document)

        # 提取行业知识
        if "industry_knowledge" in knowledge_data:
            for industry, knowledge in knowledge_data["industry_knowledge"].items():
                document = {
                    "id": f"industry_{industry}",
                    "content": f"行业: {industry}\n审计重点: {', '.join(knowledge.get('audit_focus', []))}\n常见问题: {', '.join(knowledge.get('common_issues', []))}",
                    "metadata": {
                        "type": "行业知识",
                        "industry": industry,
                        "audit_focus": ", ".join(knowledge.get("audit_focus", [])),
                        "common_issues": ", ".join(knowledge.get("common_issues", [])),
                        "regulations": ", ".join(knowledge.get("regulations", []))
                    }
                }
                documents.append(document)

        return documents

    def _import_to_vector_store(self, documents: List[Dict[str, Any]]) -> Dict[str, int]:
        """
        将文档导入向量库

        Args:
            documents: 文档列表

        Returns:
            Dict[str, int]: 导入结果统计
        """
        imported = 0
        failed = 0

        # 批量处理，每次处理10个文档
        batch_size = 10
        for i in range(0, len(documents), batch_size):
            batch = documents[i:i + batch_size]
            try:
                # 生成向量嵌入（这里使用模拟数据，实际应该调用模型）
                ids = [doc["id"] for doc in batch]
                embeddings = self._generate_embeddings([doc["content"] for doc in batch])
                contents = [doc["content"] for doc in batch]
                metadatas = [doc["metadata"] for doc in batch]

                # 导入向量库
                import asyncio
                count = asyncio.run(self.vector_store.add_vectors(
                    ids=ids,
                    embeddings=embeddings,
                    documents=contents,
                    metadatas=metadatas
                ))
                imported += count
                logger.info(f"批量导入成功，导入 {count} 个文档")
            except Exception as e:
                logger.error(f"批量导入失败: {str(e)}")
                failed += len(batch)

        return {"imported": imported, "failed": failed}

    def _generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        """
        生成文本的向量嵌入

        Args:
            texts: 文本列表

        Returns:
            List[List[float]]: 向量嵌入列表
        """
        if not texts:
            return []

        try:
            from app.services.vector_model import get_embedding_model
            model = get_embedding_model()
            if model:
                embeddings = model.encode(texts)
                return embeddings.tolist() if hasattr(embeddings, 'tolist') else embeddings
        except Exception as e:
            logger.warning(f"嵌入模型不可用: {e}, 降级为placeholder向量")

        import random
        embeddings = []
        for text in texts:
            import hashlib
            seed = int(hashlib.md5(text.encode()).hexdigest()[:8], 16)
            random.seed(seed)
            embedding = [random.random() for _ in range(768)]
            embeddings.append(embedding)
        return embeddings

    def get_vector_store_stats(self) -> Dict[str, Any]:
        """
        获取向量库统计信息

        Returns:
            Dict[str, Any]: 统计信息
        """
        try:
            count = self.vector_store.count()
            return {
                "success": True,
                "vector_count": count
            }
        except Exception as e:
            logger.error(f"获取向量库统计信息失败: {str(e)}")
            return {
                "success": False,
                "error": str(e)
            }


# 全局数据填充服务实例
_data_population_service = None


def get_data_population_service() -> DataPopulationService:
    """
    获取数据填充服务实例

    Returns:
        DataPopulationService: 数据填充服务实例
    """
    global _data_population_service
    if _data_population_service is None:
        _data_population_service = DataPopulationService()
    return _data_population_service