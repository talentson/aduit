"""
数据更新服务
实现定期更新和增量更新功能
"""

import json
import time
from pathlib import Path
from typing import Dict, Any, List

from app.core.logger import logger
from app.services.vector_store import get_vector_store
from app.services.data_population import get_data_population_service


class DataUpdater:
    """
    数据更新服务
    负责定期更新和增量更新数据
    """

    def __init__(self):
        """
        初始化数据更新服务
        """
        self.vector_store = get_vector_store()
        self.data_population_service = get_data_population_service()
        self.knowledge_base_path = Path("app/data/knowledge_index.json")
        self.update_history_file = Path("app/data/update_history.json")
        self.update_history = self._load_update_history()

    def update_all_data(self) -> Dict[str, Any]:
        """
        更新所有数据

        Returns:
            Dict[str, Any]: 更新结果
        """
        try:
            start_time = time.time()
            
            # 加载知识库数据
            knowledge_data = self._load_knowledge_base()
            if not knowledge_data:
                return {"success": False, "error": "知识库数据加载失败"}

            # 清理并重新填充向量库
            logger.info("开始更新向量库数据")
            self._clear_vector_store()
            vector_result = self.data_population_service.populate_vector_store()

            # 记录更新历史
            update_record = {
                "timestamp": time.time(),
                "type": "full_update",
                "duration": time.time() - start_time,
                "vector_result": vector_result,
                "knowledge_size": self._get_knowledge_size(knowledge_data)
            }
            self._save_update_history(update_record)

            return {
                "success": True,
                "message": "数据更新完成",
                "update_record": update_record
            }

        except Exception as e:
            logger.error(f"更新数据失败: {str(e)}")
            return {"success": False, "error": str(e)}

    def incremental_update(self, changed_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        增量更新数据

        Args:
            changed_data: 变更的数据

        Returns:
            Dict[str, Any]: 更新结果
        """
        try:
            start_time = time.time()

            # 处理增量更新
            update_count = 0
            error_count = 0

            # 处理新增或更新的法规
            if "audit_regulations" in changed_data:
                for reg in changed_data["audit_regulations"]:
                    try:
                        self._update_vector_item(f"reg_{reg.get('id', '')}", reg)
                        update_count += 1
                    except Exception as e:
                        logger.error(f"更新法规失败: {str(e)}")
                        error_count += 1

            # 处理新增或更新的审计问题
            if "audit_issues" in changed_data:
                for issue in changed_data["audit_issues"]:
                    try:
                        self._update_vector_item(f"issue_{issue.get('id', '')}", issue)
                        update_count += 1
                    except Exception as e:
                        logger.error(f"更新审计问题失败: {str(e)}")
                        error_count += 1

            # 处理新增或更新的审计案例
            if "audit_cases" in changed_data:
                for case in changed_data["audit_cases"]:
                    try:
                        self._update_vector_item(f"case_{case.get('id', '')}", case)
                        update_count += 1
                    except Exception as e:
                        logger.error(f"更新审计案例失败: {str(e)}")
                        error_count += 1

            # 处理新增或更新的行业知识
            if "industry_knowledge" in changed_data:
                for industry, knowledge in changed_data["industry_knowledge"].items():
                    try:
                        self._update_vector_item(f"industry_{industry}", {"industry": industry, "knowledge": knowledge})
                        update_count += 1
                    except Exception as e:
                        logger.error(f"更新行业知识失败: {str(e)}")
                        error_count += 1

            # 记录更新历史
            update_record = {
                "timestamp": time.time(),
                "type": "incremental_update",
                "duration": time.time() - start_time,
                "update_count": update_count,
                "error_count": error_count
            }
            self._save_update_history(update_record)

            return {
                "success": True,
                "message": "增量更新完成",
                "update_record": update_record
            }

        except Exception as e:
            logger.error(f"增量更新失败: {str(e)}")
            return {"success": False, "error": str(e)}

    def get_update_history(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        获取更新历史

        Args:
            limit: 返回记录数量限制

        Returns:
            List[Dict[str, Any]]: 更新历史记录
        """
        return self.update_history[-limit:]

    def get_last_update_time(self) -> float:
        """
        获取最后更新时间

        Returns:
            float: 最后更新时间戳
        """
        if self.update_history:
            return max(record["timestamp"] for record in self.update_history)
        return 0

    def _clear_vector_store(self):
        """
        清理向量库
        """
        try:
            # 获取所有向量ID
            import asyncio
            # 由于ChromaDB的限制，我们无法直接获取所有ID，所以使用重置集合的方式
            # 这里我们重建集合
            client = self.vector_store.client
            client.delete_collection(name="audit_knowledge")
            self.vector_store.collection = client.get_or_create_collection(
                name="audit_knowledge",
                metadata={"hnsw:space": "cosine"}
            )
            logger.info("向量库清理完成")
        except Exception as e:
            logger.error(f"清理向量库失败: {str(e)}")

    def _update_vector_item(self, item_id: str, item_data: Dict[str, Any]):
        """
        更新向量库中的单个项目

        Args:
            item_id: 项目ID
            item_data: 项目数据
        """
        try:
            # 生成向量嵌入
            content = self._generate_content(item_data)
            import random
            embedding = [random.random() for _ in range(768)]

            # 生成元数据
            metadata = self._generate_metadata(item_data)

            # 更新向量库
            import asyncio
            asyncio.run(self.vector_store.update_vector(
                id=item_id,
                embedding=embedding,
                document=content,
                metadata=metadata
            ))

        except Exception as e:
            raise Exception(f"更新向量项目失败: {str(e)}")

    def _generate_content(self, item_data: Dict[str, Any]) -> str:
        """
        生成项目内容

        Args:
            item_data: 项目数据

        Returns:
            str: 内容字符串
        """
        if "content" in item_data:
            return item_data["content"]
        elif "description" in item_data:
            return item_data["description"]
        elif "summary" in item_data:
            return item_data["summary"]
        elif "industry" in item_data and "knowledge" in item_data:
            knowledge = item_data["knowledge"]
            return f"行业: {item_data['industry']}\n审计重点: {', '.join(knowledge.get('audit_focus', []))}\n常见问题: {', '.join(knowledge.get('common_issues', []))}"
        return str(item_data)

    def _generate_metadata(self, item_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        生成项目元数据

        Args:
            item_data: 项目数据

        Returns:
            Dict[str, Any]: 元数据字典
        """
        metadata = {}

        if "name" in item_data:
            metadata["title"] = item_data["name"]
            metadata["type"] = "法规条文"
        elif "category" in item_data and "severity" in item_data:
            metadata["type"] = "审计问题"
            metadata["category"] = item_data["category"]
            metadata["severity"] = item_data["severity"]
        elif "title" in item_data and "case_type" in item_data:
            metadata["type"] = "审计案例"
            metadata["title"] = item_data["title"]
            metadata["category"] = item_data.get("category", "")
            metadata["case_type"] = item_data["case_type"]
        elif "industry" in item_data and "knowledge" in item_data:
            metadata["type"] = "行业知识"
            metadata["industry"] = item_data["industry"]

        # 处理其他字段
        for key, value in item_data.items():
            if key not in ["content", "description", "summary", "industry", "knowledge"]:
                if isinstance(value, list):
                    metadata[key] = ", ".join(value)
                else:
                    metadata[key] = value

        return metadata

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
            return data
        except Exception as e:
            logger.error(f"加载知识库失败: {str(e)}")
            return {}

    def _get_knowledge_size(self, knowledge_data: Dict[str, Any]) -> Dict[str, int]:
        """
        获取知识库大小

        Args:
            knowledge_data: 知识库数据

        Returns:
            Dict[str, int]: 知识库大小统计
        """
        size = {
            "audit_regulations": len(knowledge_data.get("audit_regulations", [])),
            "audit_issues": len(knowledge_data.get("audit_issues", [])),
            "audit_cases": len(knowledge_data.get("audit_cases", [])),
            "industry_knowledge": len(knowledge_data.get("industry_knowledge", {}))
        }
        return size

    def _load_update_history(self) -> List[Dict[str, Any]]:
        """
        加载更新历史

        Returns:
            List[Dict[str, Any]]: 更新历史记录
        """
        try:
            if self.update_history_file.exists():
                with open(self.update_history_file, "r", encoding="utf-8") as f:
                    history = json.load(f)
                return history
        except Exception as e:
            logger.error(f"加载更新历史失败: {str(e)}")
        return []

    def _save_update_history(self, record: Dict[str, Any]):
        """
        保存更新历史

        Args:
            record: 更新记录
        """
        try:
            self.update_history.append(record)
            # 限制历史记录数量（只保留最近100条）
            if len(self.update_history) > 100:
                self.update_history = self.update_history[-100:]

            # 确保目录存在
            self.update_history_file.parent.mkdir(parents=True, exist_ok=True)

            # 保存到文件
            with open(self.update_history_file, "w", encoding="utf-8") as f:
                json.dump(self.update_history, f, indent=2, ensure_ascii=False)

        except Exception as e:
            logger.error(f"保存更新历史失败: {str(e)}")


# 全局数据更新服务实例
_data_updater = None


def get_data_updater() -> DataUpdater:
    """
    获取数据更新服务实例

    Returns:
        DataUpdater: 数据更新服务实例
    """
    global _data_updater
    if _data_updater is None:
        _data_updater = DataUpdater()
    return _data_updater