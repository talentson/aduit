import json
import os
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import faiss
import numpy as np


class KnowledgeBase:
    """知识库管理"""

    def __init__(self, index_path: str = None):
        self.index_path = index_path or os.path.join(
            os.path.dirname(__file__), "../data", "knowledge_index"
        )
        self.vector_dim = 768  # 默认向量维度
        self.index = None
        self.documents = []
        self.categories = {
            "法规条文": {
                "子分类": ["国家法律法规", "部门规章", "行业规范"]
            },
            "审计案例": {
                "子分类": ["政府审计案例", "企业审计案例", "社会审计案例"]
            },
            "审计方法": {
                "子分类": ["财务审计方法", "合规审计方法", "绩效审计方法"]
            },
            "审计标准": {
                "子分类": ["审计准则", "评价标准", "质量控制标准"]
            },
            "行业知识": {
                "子分类": ["金融行业", "政府部门", "企业管理"]
            },
            "技术指南": {
                "子分类": ["审计软件使用", "数据分析技术", "取证技术"]
            }
        }
        self._initialize_index()

    def _initialize_index(self):
        """初始化索引"""
        os.makedirs(os.path.dirname(self.index_path), exist_ok=True)

        if os.path.exists(self.index_path):
            try:
                self.index = faiss.read_index(self.index_path)
                # 加载文档数据
                docs_path = self.index_path + ".json"
                if os.path.exists(docs_path):
                    with open(docs_path, "r", encoding="utf-8") as f:
                        self.documents = json.load(f)
            except Exception as e:
                logger.info(f"加载索引失败: {e}")
                self._create_new_index()
        else:
            self._create_new_index()

    def _create_new_index(self):
        """创建新索引"""
        self.index = faiss.IndexFlatL2(self.vector_dim)
        self.documents = []

    def add_document(self, content: str, metadata: Dict[str, Any], vector: List[float]):
        """添加文档"""
        if len(vector) != self.vector_dim:
            raise ValueError(f"向量维度不匹配，期望{self.vector_dim}，实际{len(vector)}")

        # 确保元数据包含必要字段
        if "type" not in metadata:
            metadata["type"] = "通用"
        if "subtype" not in metadata:
            metadata["subtype"] = "通用"
        if "category" not in metadata:
            metadata["category"] = "未分类"
        if "tags" not in metadata:
            metadata["tags"] = []
        if "created_at" not in metadata:
            metadata["created_at"] = datetime.now().isoformat()
        if "updated_at" not in metadata:
            metadata["updated_at"] = datetime.now().isoformat()
        if "version" not in metadata:
            metadata["version"] = "1.0"

        # 添加到索引
        vector_np = np.array([vector], dtype=np.float32)
        self.index.add(vector_np)

        # 添加到文档列表
        doc = {
            "id": len(self.documents),
            "title": metadata.get("title", f"文档{len(self.documents) + 1}"),
            "content": content,
            "metadata": metadata,
            "relations": [],
            "vector": vector,
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
        }
        self.documents.append(doc)

    def search(self, query_vector: List[float], top_k: int = 5) -> List[Dict[str, Any]]:
        """搜索文档"""
        if len(query_vector) != self.vector_dim:
            raise ValueError(f"向量维度不匹配，期望{self.vector_dim}，实际{len(query_vector)}")

        query_np = np.array([query_vector], dtype=np.float32)
        distances, indices = self.index.search(query_np, top_k)

        results = []
        for i, idx in enumerate(indices[0]):
            if idx >= 0 and idx < len(self.documents):
                doc = self.documents[idx]
                results.append({"document": doc, "score": float(distances[0][i])})

        return results

    def search_by_category(self, category: str, subtype: str = None, top_k: int = 10) -> List[Dict[str, Any]]:
        """按分类搜索文档"""
        results = []
        for doc in self.documents:
            doc_category = doc.get("metadata", {}).get("category")
            doc_subtype = doc.get("metadata", {}).get("subtype")
            if doc_category == category and (subtype is None or doc_subtype == subtype):
                results.append(doc)
                if len(results) >= top_k:
                    break
        return results

    def search_by_tags(self, tags: List[str], top_k: int = 10) -> List[Dict[str, Any]]:
        """按标签搜索文档"""
        results = []
        for doc in self.documents:
            doc_tags = doc.get("metadata", {}).get("tags", [])
            if any(tag in doc_tags for tag in tags):
                results.append(doc)
                if len(results) >= top_k:
                    break
        return results

    def add_relation(self, doc_id: int, related_doc_id: int, relation_type: str, strength: float = 1.0):
        """添加文档关联"""
        if doc_id >= 0 and doc_id < len(self.documents):
            relation = {
                "id": related_doc_id,
                "type": relation_type,
                "strength": strength
            }
            # 检查是否已存在关联
            existing_relations = [r for r in self.documents[doc_id].get("relations", []) if r["id"] == related_doc_id]
            if not existing_relations:
                self.documents[doc_id].setdefault("relations", []).append(relation)
                # 同时在相关文档中添加反向关联
                if related_doc_id >= 0 and related_doc_id < len(self.documents):
                    reverse_relation = {
                        "id": doc_id,
                        "type": f"reverse_{relation_type}",
                        "strength": strength
                    }
                    existing_reverse = [r for r in self.documents[related_doc_id].get("relations", []) if r["id"] == doc_id]
                    if not existing_reverse:
                        self.documents[related_doc_id].setdefault("relations", []).append(reverse_relation)

    def get_related_documents(self, doc_id: int, relation_type: str = None, top_k: int = 5) -> List[Dict[str, Any]]:
        """获取相关文档"""
        if doc_id < 0 or doc_id >= len(self.documents):
            return []
        
        relations = self.documents[doc_id].get("relations", [])
        if relation_type:
            relations = [r for r in relations if r["type"] == relation_type]
        
        # 按关联强度排序
        relations.sort(key=lambda x: x["strength"], reverse=True)
        
        results = []
        for relation in relations[:top_k]:
            related_id = relation["id"]
            if related_id >= 0 and related_id < len(self.documents):
                results.append({
                    "document": self.documents[related_id],
                    "relation": relation
                })
        return results

    def update_document(self, doc_id: int, updates: Dict[str, Any]):
        """更新文档"""
        if doc_id >= 0 and doc_id < len(self.documents):
            if "content" in updates:
                self.documents[doc_id]["content"] = updates["content"]
            if "metadata" in updates:
                self.documents[doc_id]["metadata"].update(updates["metadata"])
            self.documents[doc_id]["updated_at"] = datetime.now().isoformat()
            return True
        return False

    def delete_document(self, doc_id: int):
        """删除文档"""
        if doc_id >= 0 and doc_id < len(self.documents):
            # 移除关联
            for doc in self.documents:
                doc["relations"] = [r for r in doc.get("relations", []) if r["id"] != doc_id]
            # 从文档列表中移除
            self.documents.pop(doc_id)
            # 重新创建索引
            self._rebuild_index()
            return True
        return False

    def _rebuild_index(self):
        """重建索引"""
        old_index = self.index
        self.index = faiss.IndexFlatL2(self.vector_dim)
        for doc in self.documents:
            vector = doc.get("vector", [])
            if vector:
                vector_np = np.array([vector], dtype=np.float32)
                self.index.add(vector_np)

    def get_categories(self) -> Dict[str, Any]:
        """获取分类体系"""
        return self.categories

    def add_category(self, category: str, subcategories: List[str]):
        """添加分类"""
        self.categories[category] = {"子分类": subcategories}

    def get_document_count_by_category(self, category: str) -> int:
        """按分类获取文档数量"""
        count = 0
        for doc in self.documents:
            if doc.get("metadata", {}).get("category") == category:
                count += 1
        return count

    def save(self):
        """保存索引"""
        faiss.write_index(self.index, self.index_path)
        # 保存文档数据
        docs_path = self.index_path + ".json"
        with open(docs_path, "w", encoding="utf-8") as f:
            json.dump(self.documents, f, ensure_ascii=False, indent=2)
        # 保存分类体系
        categories_path = self.index_path + "_categories.json"
        with open(categories_path, "w", encoding="utf-8") as f:
            json.dump(self.categories, f, ensure_ascii=False, indent=2)

    def load_categories(self):
        """加载分类体系"""
        categories_path = self.index_path + "_categories.json"
        if os.path.exists(categories_path):
            try:
                with open(categories_path, "r", encoding="utf-8") as f:
                    self.categories = json.load(f)
            except Exception as e:
                logger.info(f"加载分类体系失败: {e}")

    def clear(self):
        """清空知识库"""
        self._create_new_index()
        self.save()

    def get_document_count(self) -> int:
        """获取文档数量"""
        return len(self.documents)

    def get_documents_by_metadata(self, key: str, value: Any) -> List[Dict[str, Any]]:
        """根据元数据获取文档"""
        return [doc for doc in self.documents if doc.get("metadata", {}).get(key) == value]

    def export_knowledge(self, output_path: str, format: str = "json") -> bool:
        """导出知识库"""
        try:
            if format == "json":
                with open(output_path, "w", encoding="utf-8") as f:
                    json.dump(self.documents, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            logger.info(f"导出失败: {e}")
            return False

    def import_knowledge(self, input_path: str, vectorizer) -> int:
        """导入知识库"""
        try:
            with open(input_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            imported_count = 0
            for item in data:
                content = item.get("content", "")
                metadata = item.get("metadata", {})
                vector = item.get("vector", [])
                
                if not vector and vectorizer:
                    vector = vectorizer.embed(content)
                
                if vector:
                    self.add_document(content, metadata, vector)
                    imported_count += 1
            
            if imported_count > 0:
                self.save()
            
            return imported_count
        except Exception as e:
            logger.info(f"导入失败: {e}")
            return 0


class KnowledgeImporter:
    """知识导入器"""

    def __init__(self, knowledge_base: KnowledgeBase):
        self.knowledge_base = knowledge_base

    def import_from_json(self, json_path: str, vectorizer):
        """从JSON文件导入知识"""
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            for item in data:
                content = item.get("content", "")
                metadata = item.get("metadata", {})

                # 生成向量
                vector = vectorizer.embed(content)
                if vector:
                    self.knowledge_base.add_document(content, metadata, vector)

            self.knowledge_base.save()
            return True
        except Exception as e:
            logger.info(f"导入失败: {e}")
            return False

    def import_from_directory(
        self, directory: str, vectorizer, extensions: List[str] = [".txt", ".md", ".json"]
    ):
        """从目录导入知识"""
        imported_count = 0

        for root, _, files in os.walk(directory):
            for file in files:
                if any(file.endswith(ext) for ext in extensions):
                    file_path = os.path.join(root, file)
                    try:
                        with open(file_path, "r", encoding="utf-8") as f:
                            content = f.read()

                        metadata = {
                            "source": file_path,
                            "filename": file,
                            "imported_at": datetime.now().isoformat(),
                        }

                        # 生成向量
                        vector = vectorizer.embed(content)
                        if vector:
                            self.knowledge_base.add_document(content, metadata, vector)
                            imported_count += 1
                    except Exception as e:
                        logger.info(f"导入文件失败 {file_path}: {e}")

        if imported_count > 0:
            self.knowledge_base.save()

        return imported_count

    def import_audit_rules(self, rules_path: str, vectorizer):
        """导入审计规则"""
        try:
            with open(rules_path, "r", encoding="utf-8") as f:
                rules = json.load(f)

            for rule in rules:
                content = json.dumps(rule, ensure_ascii=False)
                metadata = {
                    "type": "audit_rule",
                    "rule_id": rule.get("id"),
                    "category": rule.get("category"),
                    "severity": rule.get("severity"),
                }

                # 生成向量
                vector = vectorizer.embed(content)
                if vector:
                    self.knowledge_base.add_document(content, metadata, vector)

            self.knowledge_base.save()
            return True
        except Exception as e:
            logger.info(f"导入审计规则失败: {e}")
            return False


class AuditRulesDatabase:
    """审计规则数据库"""

    def __init__(self, rules_path: str = None):
        self.rules_path = rules_path or os.path.join(
            os.path.dirname(__file__), "../data", "audit_rules.json"
        )
        self.rules = []
        self._load_rules()

    def _load_rules(self):
        """加载规则"""
        if os.path.exists(self.rules_path):
            try:
                with open(self.rules_path, "r", encoding="utf-8") as f:
                    self.rules = json.load(f)
            except Exception as e:
                logger.info(f"加载规则失败: {e}")
                self.rules = []

    def get_rules(self) -> List[Dict[str, Any]]:
        """获取所有规则"""
        return self.rules

    def get_rules_by_category(self, category: str) -> List[Dict[str, Any]]:
        """根据类别获取规则"""
        return [rule for rule in self.rules if rule.get("category") == category]

    def get_rules_by_severity(self, severity: str) -> List[Dict[str, Any]]:
        """根据严重程度获取规则"""
        return [rule for rule in self.rules if rule.get("severity") == severity]

    def add_rule(self, rule: Dict[str, Any]):
        """添加规则"""
        # 确保规则有ID
        if "id" not in rule:
            rule["id"] = f"R{len(self.rules) + 1:03d}"

        self.rules.append(rule)
        self.save()

    def update_rule(self, rule_id: str, updates: Dict[str, Any]):
        """更新规则"""
        for rule in self.rules:
            if rule.get("id") == rule_id:
                rule.update(updates)
                self.save()
                return True
        return False

    def delete_rule(self, rule_id: str):
        """删除规则"""
        self.rules = [rule for rule in self.rules if rule.get("id") != rule_id]
        self.save()

    def save(self):
        """保存规则"""
        os.makedirs(os.path.dirname(self.rules_path), exist_ok=True)
        with open(self.rules_path, "w", encoding="utf-8") as f:
            json.dump(self.rules, f, ensure_ascii=False, indent=2)

    def import_rules(self, rules: List[Dict[str, Any]]):
        """导入规则"""
        self.rules = rules
        self.save()

    def export_rules(self, output_path: str):
        """导出规则"""
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(self.rules, f, ensure_ascii=False, indent=2)


class KnowledgeManager:
    """知识管理器 - 统一管理知识库和规则"""

    def __init__(self):
        self.knowledge_base = KnowledgeBase()
        self.rules_database = AuditRulesDatabase()
        self.knowledge_importer = KnowledgeImporter(self.knowledge_base)
        # 加载分类体系
        self.knowledge_base.load_categories()

    def add_document(self, content: str, metadata: Dict[str, Any], vector: List[float]):
        """添加文档"""
        self.knowledge_base.add_document(content, metadata, vector)
        self.knowledge_base.save()

    def search_knowledge(self, query_vector: List[float], top_k: int = 5) -> List[Dict[str, Any]]:
        """搜索知识"""
        return self.knowledge_base.search(query_vector, top_k)

    def search_by_category(self, category: str, subtype: str = None, top_k: int = 10) -> List[Dict[str, Any]]:
        """按分类搜索知识"""
        return self.knowledge_base.search_by_category(category, subtype, top_k)

    def search_by_tags(self, tags: List[str], top_k: int = 10) -> List[Dict[str, Any]]:
        """按标签搜索知识"""
        return self.knowledge_base.search_by_tags(tags, top_k)

    def add_relation(self, doc_id: int, related_doc_id: int, relation_type: str, strength: float = 1.0):
        """添加文档关联"""
        self.knowledge_base.add_relation(doc_id, related_doc_id, relation_type, strength)
        self.knowledge_base.save()

    def get_related_documents(self, doc_id: int, relation_type: str = None, top_k: int = 5) -> List[Dict[str, Any]]:
        """获取相关文档"""
        return self.knowledge_base.get_related_documents(doc_id, relation_type, top_k)

    def update_document(self, doc_id: int, updates: Dict[str, Any]):
        """更新文档"""
        success = self.knowledge_base.update_document(doc_id, updates)
        if success:
            self.knowledge_base.save()
        return success

    def delete_document(self, doc_id: int):
        """删除文档"""
        success = self.knowledge_base.delete_document(doc_id)
        if success:
            self.knowledge_base.save()
        return success

    def import_knowledge(self, source: str, vectorizer, source_type: str = "file"):
        """导入知识"""
        if source_type == "file":
            if source.endswith(".json"):
                return self.knowledge_importer.import_from_json(source, vectorizer)
            else:
                return False
        elif source_type == "directory":
            return self.knowledge_importer.import_from_directory(source, vectorizer)
        elif source_type == "rules":
            return self.knowledge_importer.import_audit_rules(source, vectorizer)
        else:
            return False

    def export_knowledge(self, output_path: str, format: str = "json") -> bool:
        """导出知识库"""
        return self.knowledge_base.export_knowledge(output_path, format)

    def get_audit_rules(self, category: str = None, severity: str = None) -> List[Dict[str, Any]]:
        """获取审计规则"""
        if category:
            return self.rules_database.get_rules_by_category(category)
        elif severity:
            return self.rules_database.get_rules_by_severity(severity)
        else:
            return self.rules_database.get_rules()

    def add_audit_rule(self, rule: Dict[str, Any]):
        """添加审计规则"""
        self.rules_database.add_rule(rule)

    def update_audit_rule(self, rule_id: str, updates: Dict[str, Any]):
        """更新审计规则"""
        return self.rules_database.update_rule(rule_id, updates)

    def delete_audit_rule(self, rule_id: str):
        """删除审计规则"""
        self.rules_database.delete_rule(rule_id)

    def get_categories(self) -> Dict[str, Any]:
        """获取分类体系"""
        return self.knowledge_base.get_categories()

    def add_category(self, category: str, subcategories: List[str]):
        """添加分类"""
        self.knowledge_base.add_category(category, subcategories)
        self.knowledge_base.save()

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
        return len(self.rules_database.get_rules())

    def get_statistics(self) -> Dict[str, Any]:
        """获取知识库统计信息"""
        statistics = {
            "total_documents": self.get_document_count(),
            "total_rules": self.get_rule_count(),
            "categories": {}
        }
        
        # 按分类统计文档数量
        for category in self.knowledge_base.categories:
            count = self.get_document_count_by_category(category)
            statistics["categories"][category] = count
        
        return statistics


# 全局知识管理器实例
knowledge_manager = KnowledgeManager()
