import json
import os
import time
import threading
from datetime import datetime
from typing import Dict, List, Optional, Any, Tuple
import uuid

try:
    from app.services.unified_knowledge_base import UnifiedKnowledgeBase as _UnifiedKB
except ImportError:
    _UnifiedKB = None

_unified_kb = _UnifiedKB if _UnifiedKB else None


# 为了向后兼容，保留原有的类名和接口
class KnowledgeBase:
    """知识库管理 - 向后兼容包装器"""

    def __init__(self, index_path: str = None):
        # 为了向后兼容，我们接受index_path参数但实际使用统一知识库
        # 统一知识库使用单例模式，所以这里我们不创建新实例
        pass

    def _initialize_index(self):
        """为了向后兼容保留此方法，但实际操作在统一知识库中处理"""
        pass

    def _create_new_index(self):
        """为了向后兼容保留此方法，但实际操作在统一知识库中处理"""
        pass

    def add_document(self, content: str, metadata: Dict[str, Any], vector: List[float]):
        """添加文档 - 向后兼容接口

        注意：在新实现中，我们忽略传入的vector参数，
        而是自动生成嵌入向量以确保一致性
        """
        # 构建知识数据
        knowledge_data = {
            "title": metadata.get("title", f"文档{int(time.time())}"),
            "content": content,
            "category": metadata.get("category", "未分类"),
            "subcategory": metadata.get("subtype", "未分类"),
            "tags": metadata.get("tags", []),
            "metadata": metadata,
        }

        # 使用统一知识库添加知识（会自动生成向量）
        return _unified_kb.add_knowledge(knowledge_data)

    def search(self, query_vector: List[float], top_k: int = 5) -> List[Dict[str, Any]]:
        """搜索文档 - 向后兼容接口

        注意：在新实现中，我们忽略传入的query_vector参数，
        因为我们需要文本查询来生成向量
        为了向后兼容，我们需要一个不同的方法，但这里我们保留接口
        实际使用时应该调用search_knowledge方法
        """
        # 这个方法在新实现中无法直接使用，因为我们需要文本而不是向量
        # 为了向后兼容，我们返回空结果并记录警告
        import logging

        logger = logging.getLogger(__name__)
        logger.warning("使用了过时的search方法，请使用带文本查询的search_knowledge方法")
        return []

    def search_by_category(
        self, category: str, subtype: str = None, top_k: int = 10
    ) -> List[Dict[str, Any]]:
        """按分类搜索文档 - 向后兼容接口"""
        results = _unified_kb.search_knowledge(
            "", top_k=top_k, category=category, subcategory=subtype
        )
        # 转换为旧格式
        return [{"document": doc} for doc in results]

    def search_by_tags(self, tags: List[str], top_k: int = 10) -> List[Dict[str, Any]]:
        """按标签搜索文档 - 向后兼容接口"""
        # 暂时实现为搜索所有知识然后过滤
        all_results = _unified_kb.search_knowledge("", top_k=1000)  # 获取足够多的结果
        filtered_results = []
        for doc in all_results:
            doc_tags = set(doc.get("tags", []))
            if any(tag in doc_tags for tag in tags):
                filtered_results.append(doc)
                if len(filtered_results) >= top_k:
                    break
        # 转换为旧格式
        return [{"document": doc} for doc in filtered_results]

    def add_relation(
        self,
        doc_id: int,
        related_doc_id: int,
        relation_type: str,
        strength: float = 1.0,
    ):
        """添加文档关联 - 向后兼容接口

        注意：统一知识库使用字符串ID，而这里使用整数ID
        我们需要进行转换
        """
        # 转换整数ID为字符串ID以匹配统一知识库
        str_doc_id = str(doc_id)
        str_related_doc_id = str(related_doc_id)

        # 使用统一知识库的add_relation方法
        return _unified_kb.add_relation(
            str_doc_id, str_related_doc_id, relation_type, strength
        )

    def get_related_documents(
        self, doc_id: int, relation_type: str = None, top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """获取相关文档 - 向后兼容接口

        注意：统一知识库使用字符串ID，而这里使用整数ID
        我们需要进行转换
        """
        # 转换整数ID为字符串ID以匹配统一知识库
        str_doc_id = str(doc_id)

        # 使用统一知识库的get_related_documents方法
        related_docs = _unified_kb.get_related_documents(
            str_doc_id, relation_type, top_k
        )

        # 转换回旧格式以保持向后兼容
        return [{"document": doc} for doc in related_docs]

    def update_document(self, doc_id: int, updates: Dict[str, Any]) -> bool:
        """更新文档 - 向后兼容接口"""
        import logging

        logger = logging.getLogger(__name__)
        logger.warning(
            "update_document方法在新实现中未完全实现，请使用统一知识库的update_knowledge方法"
        )
        return False

    def delete_document(self, doc_id: int) -> bool:
        """删除文档 - 向后兼容接口"""
        import logging

        logger = logging.getLogger(__name__)
        logger.warning(
            "delete_document方法在新实现中未完全实现，请使用统一知识库的delete_knowledge方法"
        )
        return False

    def _rebuild_index(self):
        """重建索引 - 向后兼容接口"""
        # 在统一知识库中，这由add_knowledge和update_knowledge自动处理
        pass

    def get_categories(self) -> Dict[str, Any]:
        """获取分类体系"""
        return _unified_kb.categories

    def add_category(self, category: str, subcategories: List[str]):
        """添加分类"""
        if category not in _unified_kb.categories:
            _unified_kb.categories[category] = {"子分类": subcategories}
        else:
            # 合并子分类
            existing_subcats = set(_unified_kb.categories[category].get("子分类", []))
            new_subcats = set(subcategories)
            _unified_kb.categories[category]["子分类"] = list(
                existing_subcats.union(new_subcats)
            )
        _unified_kb.save()

    def get_document_count_by_category(self, category: str) -> int:
        """按分类获取文档数量"""
        count = 0
        for doc in _unified_kb.documents:
            if doc.get("category") == category:
                count += 1
        return count

    def save(self):
        """保存索引"""
        _unified_kb.save()

    def load_categories(self):
        """加载分类体系"""
        _unified_kb.load_categories()

    def clear(self):
        """清空知识库"""
        # 重新初始化统一知识库实例
        global _unified_kb
        from app.services.unified_knowledge_base import UnifiedKnowledgeBase

        _unified_kb = UnifiedKnowledgeBase()

    def get_document_count(self) -> int:
        """获取文档数量"""
        return _unified_kb.get_document_count()

    def get_documents_by_metadata(self, key: str, value: Any) -> List[Dict[str, Any]]:
        """根据元数据获取文档"""
        results = []
        for doc in _unified_kb.documents:
            if doc.get("metadata", {}).get(key) == value:
                results.append(doc)
        return results

    def export_knowledge(self, output_path: str, format: str = "json") -> bool:
        """导出知识库"""
        return _unified_kb.export_knowledge(output_path, format)

    def import_knowledge(self, input_path: str, vectorizer) -> int:
        """导入知识库"""
        # 在新实现中，我们不需要外部vectorizer，因为我们使用内置的嵌入模型
        return _unified_kb.import_knowledge(input_path, format="json")


# 保持向后兼容的全局实例
knowledge_manager = _unified_kb


# 为了完全向后兼容，我们也提供一个KnowledgeManager类
class KnowledgeManager:
    """知识管理器 - 统一管理知识库和规则（向后兼容包装器）"""

    def __init__(self):
        # 直接使用统一知识库
        self.knowledge_base = _unified_kb
        # 为了向后兼容，我们保留这个属性但不使用它
        self.rules_database = None
        self.knowledge_importer = None

    def add_document(self, content: str, metadata: Dict[str, Any], vector: List[float]):
        """添加文档"""
        return self.knowledge_base.add_document(content, metadata, vector)

    def search_knowledge(
        self, query_vector: List[float], top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """搜索知识"""
        return self.knowledge_base.search(query_vector, top_k)

    def search_by_category(
        self, category: str, subtype: str = None, top_k: int = 10
    ) -> List[Dict[str, Any]]:
        """按分类搜索知识"""
        return self.knowledge_base.search_by_category(category, subtype, top_k)

    def search_by_tags(self, tags: List[str], top_k: int = 10) -> List[Dict[str, Any]]:
        """按标签搜索知识"""
        return self.knowledge_base.search_by_tags(tags, top_k)

    def add_relation(
        self,
        doc_id: int,
        related_doc_id: int,
        relation_type: str,
        strength: float = 1.0,
    ):
        """添加文档关联"""
        self.knowledge_base.add_relation(
            doc_id, related_doc_id, relation_type, strength
        )

    def get_related_documents(
        self, doc_id: int, relation_type: str = None, top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """获取相关文档"""
        return self.knowledge_base.get_related_documents(doc_id, relation_type, top_k)

    def update_document(self, doc_id: int, updates: Dict[str, Any]) -> bool:
        """更新文档"""
        success = self.knowledge_base.update_document(doc_id, updates)
        return success

    def delete_document(self, doc_id: int) -> bool:
        """删除文档"""
        success = self.knowledge_base.delete_document(doc_id)
        return success

    def import_knowledge(self, source: str, vectorizer, source_type: str = "file"):
        """导入知识"""
        return self.knowledge_base.import_knowledge(
            source, vectorizer=vectorizer, source_type=source_type
        )

    def export_knowledge(self, output_path: str, format: str = "json") -> bool:
        """导出知识库"""
        return self.knowledge_base.export_knowledge(output_path, format)

    def get_audit_rules(
        self, category: str = None, severity: str = None
    ) -> List[Dict[str, Any]]:
        """获取审计规则"""
        # 在这个简化实现中，我们返回空列表
        # 实际项目中可能需要单独的规则数据库或从知识库中筛选
        return []

    def add_audit_rule(self, rule: Dict[str, Any]):
        """添加审计规则"""
        # 将规则作为知识添加到知识库
        knowledge_data = {
            "title": rule.get("name", f"规则{int(time.time())}"),
            "content": json.dumps(rule, ensure_ascii=False),
            "category": "审计规则",
            "subcategory": rule.get("category", "未分类"),
            "tags": ["审计规则"]
            + ([rule.get("category")] if rule.get("category") else []),
            "metadata": rule,
        }
        return self.knowledge_base.add_knowledge(knowledge_data)

    def update_audit_rule(self, rule_id: str, updates: Dict[str, Any]) -> bool:
        """更新审计规则"""
        # 在知识库中查找并更新对应的知识
        # 这里简化实现，实际项目中需要更复杂的逻辑
        return self.knowledge_base.update_knowledge(rule_id, updates)

    def delete_audit_rule(self, rule_id: str) -> bool:
        """删除审计规则"""
        return self.knowledge_base.delete_knowledge(rule_id)

    def get_categories(self) -> Dict[str, Any]:
        """获取分类体系"""
        return self.knowledge_base.get_categories()

    def add_category(self, category: str, subcategories: List[str]):
        """添加分类"""
        self.knowledge_base.add_category(category, subcategories)

    def get_document_count_by_category(self, category: str) -> int:
        """按分类获取文档数量"""
        return self.knowledge_base.get_document_count_by_category(category)

    def clear_knowledge_base(self):
        """清空知识库"""
        self.knowledge_base.clear()

    def get_document_count(self) -> int:
        """获取文档数量"""
        return self.knowledge_base.get_document_count()

    def get_rule_count(self) -> int:
        """获取规则数量"""
        # 简化实现：返回知识库中标记为审计规则的数量
        count = 0
        for doc in self.knowledge_base.documents:
            if doc.get("category") == "审计规则":
                count += 1
        return count

    def get_statistics(self) -> Dict[str, Any]:
        """获取知识库统计信息"""
        return self.knowledge_base.get_statistics()


# 保持向后兼容的全局知识管理器实例
knowledge_manager = KnowledgeManager()
