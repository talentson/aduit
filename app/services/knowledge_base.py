import json
import threading
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any

# Import the unified knowledge base for backward compatibility
try:
    from app.services.unified_knowledge_base import (
        unified_knowledge_base as _unified_kb,
    )
    from app.services.unified_knowledge_base import UnifiedKnowledgeBase
except ImportError:
    # Fallback if unified_knowledge_base is not available yet
    _unified_kb = None
    UnifiedKnowledgeBase = None

from app.core.container import injectable


class SimpleKnowledgeBase:
    """简化的知识库实现 - 直接从JSON文件加载"""

    def __init__(self):
        self.data_path = Path("app/data/knowledge_index.json")
        self.knowledge_data = []
        self._load_data()

    def _load_data(self):
        """加载知识库数据"""
        try:
            if self.data_path.exists():
                with open(self.data_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if isinstance(data, dict) and "audit_regulations" in data:
                        self._convert_new_format(data)
                    elif isinstance(data, list):
                        self.knowledge_data = data
        except Exception as e:
            logger.info(f"加载知识库数据失败: {e}")
            self.knowledge_data = []

    def _convert_new_format(self, data: Dict):
        """转换新格式知识库为旧格式以保持兼容"""
        self.knowledge_data = []

        for reg in data.get("audit_regulations", []):
            self.knowledge_data.append({
                "id": reg.get("id", ""),
                "content": reg.get("content", ""),
                "metadata": {
                    "type": "法规条文",
                    "title": reg.get("name", ""),
                    "category": reg.get("category", ""),
                    "keywords": reg.get("key_points", []),
                    "tags": reg.get("key_points", []),
                    "version": reg.get("version", ""),
                    "severity": ""
                }
            })

        for issue in data.get("audit_issues", []):
            self.knowledge_data.append({
                "id": issue.get("id", ""),
                "content": issue.get("description", ""),
                "metadata": {
                    "type": "审计问题",
                    "title": issue.get("category", ""),
                    "category": issue.get("category", ""),
                    "keywords": issue.get("keywords", []),
                    "tags": issue.get("keywords", []),
                    "severity": issue.get("severity", "重要"),
                    "regulations": issue.get("regulations", []),
                    "suggestion": issue.get("suggestion", "")
                }
            })

        for case in data.get("audit_cases", []):
            self.knowledge_data.append({
                "id": case.get("id", ""),
                "content": case.get("summary", ""),
                "metadata": {
                    "type": "审计案例",
                    "title": case.get("title", ""),
                    "category": case.get("category", ""),
                    "keywords": case.get("key_facts", []),
                    "tags": [case.get("category", ""), case.get("case_type", "")],
                    "severity": "",
                    "legal_basis": case.get("legal_basis", []),
                    "handling_result": case.get("handling_result", "")
                }
            })

        logger.info(f"知识库转换完成: {len(self.knowledge_data)} 条记录")

    def search_knowledge(self, query: str = "", top_k: int = 10, category: Optional[str] = None) -> List[Dict]:
        """搜索知识"""
        results = []

        for item in self.knowledge_data:
            item_category = item.get("metadata", {}).get("type", "general")

            if category:
                if category == "法规条文" and item_category != "法规条文":
                    continue
                elif category == "审计问题" and item_category != "审计问题":
                    continue
                elif category == "审计案例" and item_category != "审计案例":
                    continue

            if query:
                content = item.get("content", "")
                keywords = item.get("metadata", {}).get("keywords", [])
                title = item.get("metadata", {}).get("title", "")
                query_lower = query.lower()

                if query_lower not in content.lower() and \
                   query_lower not in title.lower() and \
                   query_lower not in " ".join(keywords).lower():
                    continue

            results.append({
                "id": str(item.get("id", "")),
                "title": item.get("metadata", {}).get("title", "未命名"),
                "content": item.get("content", ""),
                "category": item.get("metadata", {}).get("type", "general"),
                "tags": item.get("metadata", {}).get("keywords", []),
                "metadata": item.get("metadata", {})
            })

            if len(results) >= top_k:
                break

        return results

    def get_all_knowledge(self) -> List[Dict]:
        """获取所有知识"""
        return self.knowledge_data

    def get_regulations(self) -> List[Dict]:
        """获取所有法规"""
        return [item for item in self.knowledge_data
                if item.get("metadata", {}).get("type") == "法规条文"]

    def get_issues(self) -> List[Dict]:
        """获取所有问题"""
        return [item for item in self.knowledge_data
                if item.get("metadata", {}).get("type") == "审计问题"]

    def get_cases(self) -> List[Dict]:
        """获取所有案例"""
        return [item for item in self.knowledge_data
                if item.get("metadata", {}).get("type") == "审计案例"]

    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        categories = {}
        for item in self.knowledge_data:
            category = item.get("metadata", {}).get("type", "general")
            categories[category] = categories.get(category, 0) + 1

        return {
            "total_documents": len(self.knowledge_data),
            "categories": categories,
            "documents_by_category": categories
        }


# 创建简化的知识库实例
_simple_kb = SimpleKnowledgeBase()


class AuditKnowledgeBase:
    """审计知识库 - 包含法规库、问题库、案例库（单例模式）

    这个类保持向后兼容性，但内部使用统一知识库实现
    """

    _instance: Optional["AuditKnowledgeBase"] = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        # 不再在这里初始化，而是使用统一知识库
        # 统一知识库已经是单例且已经初始化
        # 初始化时不需要执行任何操作，因为统一知识库已经是单例

        # 向后兼容属性 - 从统一知识库加载数据
        self._load_compatibility_data()

    def _load_compatibility_data(self):
        """加载向后兼容数据"""
        # 使用简化的知识库
        try:
            # 从简化知识库加载法规
            reg_results = _simple_kb.search_knowledge("", top_k=1000, category="法规条文")
            self.regulation_db = [
                {"id": doc["id"], "name": doc["title"], "content": doc["content"]}
                for doc in reg_results
            ]
        except Exception:
            self.regulation_db = []

        try:
            # 从简化知识库加载问题
            issue_results = _simple_kb.search_knowledge("", top_k=1000, category="审计问题")
            self.issue_db = [
                {"id": doc["id"], "name": doc["title"], "description": doc["content"]}
                for doc in issue_results
            ]
        except Exception:
            self.issue_db = []

        try:
            # 从简化知识库加载案例
            case_results = _simple_kb.search_knowledge("", top_k=1000, category="审计案例")
            self.case_db = [
                {"id": doc["id"], "name": doc["title"], "summary": doc["content"]}
                for doc in case_results
            ]
        except Exception:
            self.case_db = []

    def search(self, query: str = "", category: Optional[str] = None, limit: int = 10) -> List[Dict]:
        """搜索知识 - 通用搜索方法

        这个方法提供与 SimpleKnowledgeBase.search_knowledge 类似的接口，
        用于兼容 API 端点。
        """
        results = _simple_kb.search_knowledge(
            query=query,
            top_k=limit,
            category=category,
        )
        return results

    def search_issues(
        self, keyword: str = "", category: str = "", severity: str = ""
    ) -> List[Dict]:
        """搜索问题库 - 使用简化知识库"""
        # 将问题搜索映射到简化知识库的类别搜索
        results = _simple_kb.search_knowledge(
            query=keyword,
            top_k=100,  # 获取足够多的结果
            category="审计问题" if not category else None,
        )
        # 转换为旧格式
        converted_results = []
        for doc in results:
            if category and doc.get("category") != category:
                continue
            converted_results.append(
                {
                    "id": doc["id"],
                    "category": doc.get("category", "财务违规"),
                    "name": doc["title"],
                    "keywords": doc.get("tags", []),
                    "description": doc["content"],
                    "severity": doc.get("metadata", {}).get("severity", "重要"),
                    "regulations": [],  # 简化处理
                    "handling": "",  # 简化处理
                    "suggestion": "",  # 简化处理
                }
            )
        return converted_results

    def search_regulations(self, keyword: str = "", category: str = "") -> List[Dict]:
        """搜索法规库 - 使用简化知识库"""
        # 将法规搜索映射到简化知识库的类别搜索
        results = _simple_kb.search_knowledge(
            query=keyword,
            top_k=100,  # 获取足够多的结果
            category="法规条文" if not category else None,
        )
        # 转换为旧格式
        converted_results = []
        for doc in results:
            if category and doc.get("category") != category:
                continue
            converted_results.append(
                {
                    "id": doc["id"],
                    "name": doc["title"],
                    "type": doc.get("category", "法律"),
                    "content": doc["content"],
                    "key_points": [],  # 简化处理
                    "related_issues": [],  # 简化处理
                }
            )
        return converted_results

    def search_cases(self, keyword: str = "", category: str = "") -> List[Dict]:
        """搜索案例库 - 使用简化知识库"""
        # 将案例搜索映射到简化知识库的类别搜索
        results = _simple_kb.search_knowledge(
            query=keyword,
            top_k=100,  # 获取足够多的结果
            category="审计案例" if not category else None,
        )
        # 转换为旧格式
        converted_results = []
        for doc in results:
            if category and doc.get("category") != category:
                continue
            converted_results.append(
                {
                    "id": doc["id"],
                    "name": doc["title"],
                    "category": doc.get("category", "财务违规"),
                    "case_type": "典型案例",
                    "summary": doc["content"],
                    "key_facts": [],  # 简化处理
                    "legal_basis": [],  # 简化处理
                    "handling_result": "",  # 简化处理
                    "lessons": "",  # 简化处理
                }
            )
        return converted_results

    def search_industry_knowledge(
        self, keyword: str = "", industry: str = "", category: str = ""
    ) -> List[Dict]:
        """搜索行业知识库 - 使用统一知识库"""
        # 处理统一知识库不可用的情况
        if _unified_kb is None:
            return []

        # 将行业知识搜索映射到统一知识库的类别搜索
        results = _unified_kb.search_knowledge(
            query=keyword,
            top_k=100,  # 获取足够多的结果
            category="行业知识" if not category else None,
        )
        # 转换为旧格式
        converted_results = []
        for doc in results:
            if industry and doc.get("industry") != industry:
                continue
            if category and doc.get("category") != category:
                continue
            converted_results.append(
                {
                    "id": doc["id"],
                    "industry": doc.get("metadata", {}).get("industry", "政府部门"),
                    "category": doc.get("category", "预算管理"),
                    "title": doc["title"],
                    "content": doc["content"],
                    "key_points": [],  # 简化处理
                    "common_issues": [],  # 简化处理
                    "audit_focus": [],  # 简化处理
                    "related_regulations": [],  # 简化处理
                }
            )
        return converted_results

    def get_issue_by_keywords(self, keywords: List[str]) -> List[Dict]:
        """根据关键词匹配问题 - 使用统一知识库"""
        # 处理统一知识库不可用的情况
        if _unified_kb is None:
            return []

        # 构建查询字符串
        query = " ".join(keywords)
        results = _unified_kb.search_knowledge(
            query=query,
            top_k=100,  # 获取足够多的结果
            category="审计问题",
        )
        # 转换为旧格式并添加匹配分数
        converted_results = []
        for doc in results:
            converted_results.append(
                {
                    "id": doc["id"],
                    "category": doc.get("category", "财务违规"),
                    "name": doc["title"],
                    "keywords": doc.get("tags", []),
                    "description": doc["content"],
                    "severity": doc.get("metadata", {}).get("severity", "重要"),
                    "regulations": [],  # 简化处理
                    "handling": "",  # 简化处理
                    "suggestion": "",  # 简化处理
                    "match_score": len(
                        [kw for kw in keywords if kw.lower() in doc["content"].lower()]
                    ),  # 简单匹配分数
                }
            )
        # 按匹配分数排序
        converted_results.sort(key=lambda x: x.get("match_score", 0), reverse=True)
        return converted_results

    def get_regulation_by_issue(self, issue_category: str) -> List[Dict]:
        """根据问题类别查找相关法规 - 简化实现"""
        # 在这个简化实现中，我们返回空列表
        # 实际项目中可能需要建立问题和法规之间的关联
        return []

    def get_all_categories(self) -> Dict[str, List[str]]:
        """获取所有分类 - 使用统一知识库"""
        # 处理统一知识库不可用的情况
        if _unified_kb is None:
            # 返回默认分类
            return {
                "regulation_types": ["法律", "行政法规", "部门规章", "党内法规"],
                "issue_categories": ["财务违规", "其他问题"],
                "issue_severities": ["重大", "重要", "一般"],
                "case_categories": ["典型案例", "行业案例", "专项案例", "大案要案"],
                "industries": [
                    "政府部门",
                    "事业单位",
                    "国有企业",
                    "金融机构",
                    "医疗机构",
                    "教育机构",
                ],
                "industry_categories": [
                    "预算管理",
                    "科研经费管理",
                    "国有资产管理",
                    "信贷风险管理",
                    "医保资金管理",
                    "教育收费管理",
                ],
            }

        stats = _unified_kb.get_statistics()
        return {
            "regulation_types": ["法律", "行政法规", "部门规章", "党内法规"],
            "issue_categories": list(stats.get("categories", {}).keys()),
            "issue_severities": ["重大", "重要", "一般"],
            "case_categories": ["典型案例", "行业案例", "专项案例", "大案要案"],
            "industries": [
                "政府部门",
                "事业单位",
                "国有企业",
                "金融机构",
                "医疗机构",
                "教育机构",
            ],
            "industry_categories": [
                "预算管理",
                "科研经费管理",
                "国有资产管理",
                "信贷风险管理",
                "医保资金管理",
                "教育收费管理",
            ],
        }

    def export_knowledge(self, knowledge_type: str = "all") -> Dict:
        """导出知识库 - 使用统一知识库"""
        # 处理统一知识库不可用的情况
        if _unified_kb is None:
            return {}

        # 根据类型过滤统一知识库的内容
        category_map = {
            "regulations": "法规条文",
            "issues": "审计问题",
            "cases": "审计案例",
            "industry": "行业知识",
        }

        if knowledge_type in ["all", "regulations"]:
            regulations = _unified_kb.search_knowledge(
                "", top_k=1000, category="法规条文"
            )
            regulations_data = []
            for doc in regulations:
                regulations_data.append(
                    {
                        "id": doc["id"],
                        "name": doc["title"],
                        "type": doc.get("category", "法律"),
                        "content": doc["content"],
                        "key_points": [],
                        "related_issues": [],
                    }
                )
        else:
            regulations_data = []

        if knowledge_type in ["all", "issues"]:
            issues = _unified_kb.search_knowledge("", top_k=1000, category="审计问题")
            issues_data = []
            for doc in issues:
                issues_data.append(
                    {
                        "id": doc["id"],
                        "category": doc.get("category", "财务违规"),
                        "name": doc["title"],
                        "keywords": doc.get("tags", []),
                        "description": doc["content"],
                        "severity": doc.get("metadata", {}).get("severity", "重要"),
                        "regulations": [],
                        "handling": "",
                        "suggestion": "",
                    }
                )
        else:
            issues_data = []

        if knowledge_type in ["all", "cases"]:
            cases = _unified_kb.search_knowledge("", top_k=1000, category="审计案例")
            cases_data = []
            for doc in cases:
                cases_data.append(
                    {
                        "id": doc["id"],
                        "title": doc["title"],
                        "category": doc.get("category", "财务违规"),
                        "case_type": "典型案例",
                        "summary": doc["content"],
                        "key_facts": [],
                        "legal_basis": [],
                        "handling_result": "",
                        "lessons": "",
                    }
                )
        else:
            cases_data = []

        if knowledge_type in ["all", "industry"]:
            industry = _unified_kb.search_knowledge("", top_k=1000, category="行业知识")
            industry_data = []
            for doc in industry:
                industry_data.append(
                    {
                        "id": doc["id"],
                        "industry": doc.get("metadata", {}).get("industry", "政府部门"),
                        "category": doc.get("category", "预算管理"),
                        "title": doc["title"],
                        "content": doc["content"],
                        "key_points": [],
                        "common_issues": [],
                        "audit_focus": [],
                        "related_regulations": [],
                    }
                )
        else:
            industry_data = []

        data = {}
        if knowledge_type in ["all", "regulations"]:
            data["regulations"] = regulations_data
        if knowledge_type in ["all", "issues"]:
            data["issues"] = issues_data
        if knowledge_type in ["all", "cases"]:
            data["cases"] = cases_data
        if knowledge_type in ["all", "industry"]:
            data["industry"] = industry_data
        if knowledge_type == "all":
            data["categories"] = self.get_all_categories()

        return data

    def build_knowledge_graph(self) -> Dict:
        """构建知识图谱 - 简化实现"""
        # 处理统一知识库不可用的情况
        if _unified_kb is None:
            return {"nodes": [], "links": []}

        # 在这个简化实现中，我们返回一个基本的结构
        # 实际项目中应该从统一知识库中构建真实的知识图谱
        return {"nodes": [], "links": []}

    def get_related_knowledge(self, item_id: str, item_type: str) -> Dict:
        """获取相关知识，支持智能关联推荐 - 简化实现"""
        # 处理统一知识库不可用的情况
        if _unified_kb is None:
            # 在这个简化实现中，我们返回空结果
            # 实际项目中应该从统一知识库中获取相关知识
            return {
                "regulations": [],
                "issues": [],
                "cases": [],
                "industry": [],
                "recommendations": [],
            }

        # 在这个简化实现中，我们返回空结果
        # 实际项目中应该从统一知识库中获取相关知识
        return {
            "regulations": [],
            "issues": [],
            "cases": [],
            "industry": [],
            "recommendations": [],
        }

    def intelligent_search(self, query: str, limit: int = 20) -> Dict:
        """智能搜索，支持跨库搜索和语义理解 - 使用统一知识库"""
        # 处理统一知识库不可用的情况
        if _unified_kb is None:
            return {
                "regulations": [],
                "issues": [],
                "cases": [],
                "industry": [],
                "total": 0,
            }

        results = _unified_kb.search_knowledge(query=query, top_k=limit)
        # 转换为旧格式
        converted_results = {
            "regulations": [],
            "issues": [],
            "cases": [],
            "industry": [],
            "total": 0,
        }

        for doc in results:
            category = doc.get("category", "")
            if category == "法规条文":
                converted_results["regulations"].append(
                    {
                        "id": doc["id"],
                        "name": doc["title"],
                        "type": doc.get("category", "法律"),
                        "content": doc["content"],
                        "key_points": [],
                        "related_issues": [],
                    }
                )
            elif category == "审计问题":
                converted_results["issues"].append(
                    {
                        "id": doc["id"],
                        "category": doc.get("category", "财务违规"),
                        "name": doc["title"],
                        "keywords": doc.get("tags", []),
                        "description": doc["content"],
                        "severity": doc.get("metadata", {}).get("severity", "重要"),
                        "regulations": [],
                        "handling": "",
                        "suggestion": "",
                    }
                )
            elif category == "审计案例":
                converted_results["cases"].append(
                    {
                        "id": doc["id"],
                        "title": doc["title"],
                        "category": doc.get("category", "财务违规"),
                        "case_type": "典型案例",
                        "summary": doc["content"],
                        "key_facts": [],
                        "legal_basis": [],
                        "handling_result": "",
                        "lessons": "",
                    }
                )
            elif category == "行业知识":
                converted_results["industry"].append(
                    {
                        "id": doc["id"],
                        "industry": doc.get("metadata", {}).get("industry", "政府部门"),
                        "category": doc.get("category", "预算管理"),
                        "title": doc["title"],
                        "content": doc["content"],
                        "key_points": [],
                        "common_issues": [],
                        "audit_focus": [],
                        "related_regulations": [],
                    }
                )

        converted_results["total"] = (
            len(converted_results["regulations"])
            + len(converted_results["issues"])
            + len(converted_results["cases"])
            + len(converted_results["industry"])
        )

        # 限制结果数量
        converted_results["regulations"] = converted_results["regulations"][:limit]
        converted_results["issues"] = converted_results["issues"][:limit]
        converted_results["cases"] = converted_results["cases"][:limit]
        converted_results["industry"] = converted_results["industry"][:limit]

        return converted_results


# 兼容测试的别名
KnowledgeBase = AuditKnowledgeBase

# 全局实例
knowledge_base = AuditKnowledgeBase()
