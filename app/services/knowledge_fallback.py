"""
知识库降级策略模块
当核心组件（向量索引、数据库）不可用时，提供智能降级策略
"""

import re
import json
from app.core.logger import logger
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
from collections import defaultdict

from app.core.cache import get_cache_manager
from app.core.logger import logger


class KnowledgeFallbackManager:
    """知识库降级管理器"""
    
    def __init__(self):
        self.cache_manager = get_cache_manager()
        self.local_knowledge_store = {}
        self.keyword_index = defaultdict(list)
        self.fallback_mode = False
        self.fallback_reason = ""
        
        # 初始化本地关键词索引
        self._initialize_local_index()
    
    def _initialize_local_index(self):
        """初始化本地关键词索引"""
        # 预加载常见审计关键词
        common_audit_keywords = [
            # 财务审计
            "财务报表", "资产负债表", "利润表", "现金流量表", "审计报告",
            "内部控制", "风险管理", "合规", "审计意见", "审计证据",
            
            # 采购审计
            "招标", "投标", "采购", "供应商", "合同",
            "评标", "中标", "采购文件", "采购流程", "采购金额",
            
            # 工程审计
            "工程项目", "工程预算", "工程结算", "工程变更", "工程签证",
            "工程质量", "工程安全", "工程进度", "工程验收", "工程资料",
            
            # 合规审计
            "法律法规", "规章制度", "政策文件", "合规要求", "合规检查",
            "违规行为", "处罚决定", "整改措施", "合规风险", "合规报告",
            
            # 通用
            "问题", "风险", "建议", "整改", "跟踪",
            "监督", "检查", "评估", "分析", "报告"
        ]
        
        for keyword in common_audit_keywords:
            self.keyword_index[keyword.lower()].append({
                "type": "common_keyword",
                "keyword": keyword,
                "category": self._categorize_keyword(keyword)
            })
    
    def _categorize_keyword(self, keyword: str) -> str:
        """关键词分类"""
        financial_keywords = ["财务", "报表", "资产", "负债", "利润", "现金", "账务"]
        procurement_keywords = ["采购", "招标", "投标", "供应商", "合同"]
        engineering_keywords = ["工程", "项目", "预算", "结算", "质量", "安全"]
        compliance_keywords = ["合规", "法律", "法规", "规章", "政策", "违规"]
        
        if any(kw in keyword for kw in financial_keywords):
            return "财务审计"
        elif any(kw in keyword for kw in procurement_keywords):
            return "采购审计"
        elif any(kw in keyword for kw in engineering_keywords):
            return "工程审计"
        elif any(kw in keyword for kw in compliance_keywords):
            return "合规审计"
        else:
            return "通用审计"
    
    def enable_fallback(self, reason: str):
        """启用降级模式"""
        self.fallback_mode = True
        self.fallback_reason = reason
        logger.warning(f"知识库降级模式启用，原因: {reason}")
    
    def disable_fallback(self):
        """禁用降级模式"""
        self.fallback_mode = False
        self.fallback_reason = ""
        logger.info("知识库降级模式已禁用")
    
    def add_local_knowledge(self, knowledge_items: List[Dict[str, Any]]):
        """添加本地知识条目"""
        for item in knowledge_items:
            knowledge_id = item.get("knowledge_id", str(len(self.local_knowledge_store) + 1))
            self.local_knowledge_store[knowledge_id] = item
            
            # 更新关键词索引
            self._index_knowledge_item(knowledge_id, item)
    
    def _index_knowledge_item(self, knowledge_id: str, item: Dict[str, Any]):
        """索引知识条目"""
        title = item.get("title", "").lower()
        content = item.get("content", "").lower()
        tags = [tag.lower() for tag in item.get("tags", [])]
        
        # 提取所有文本
        all_text = f"{title} {content} {' '.join(tags)}"
        
        # 简单的关键词提取（实际应用中应使用更复杂的NLP技术）
        words = re.findall(r'\b[\u4e00-\u9fff]{2,6}\b', all_text)
        
        for word in words:
            if len(word) >= 2:  # 至少两个字符
                self.keyword_index[word].append({
                    "knowledge_id": knowledge_id,
                    "source": "local",
                    "match_type": "content_keyword",
                    "relevance": 1.0
                })
    
    def keyword_search(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """关键词搜索降级策略"""
        if not query:
            return []
        
        query_lower = query.lower()
        
        # 分词（简单实现）
        query_words = re.findall(r'\b[\u4e00-\u9fff]{2,6}\b', query_lower)
        if not query_words:
            query_words = [query_lower]
        
        # 计算相关性分数
        results = []
        seen_ids = set()
        
        for knowledge_id, item in self.local_knowledge_store.items():
            if knowledge_id in seen_ids:
                continue
            
            title = item.get("title", "").lower()
            content = item.get("content", "").lower()
            tags = [tag.lower() for tag in item.get("tags", [])]
            
            # 计算匹配分数
            score = 0
            matched_words = []
            
            for word in query_words:
                # 标题匹配权重最高
                if word in title:
                    score += 3
                    matched_words.append(word)
                
                # 标签匹配权重次之
                if any(word in tag for tag in tags):
                    score += 2
                    matched_words.append(word)
                
                # 内容匹配权重最低
                if word in content:
                    score += 1
                    matched_words.append(word)
            
            if score > 0:
                results.append({
                    "knowledge_id": knowledge_id,
                    "title": item.get("title", ""),
                    "content_preview": item.get("content", "")[:200] + "..." if len(item.get("content", "")) > 200 else item.get("content", ""),
                    "category": item.get("category", "未知"),
                    "tags": item.get("tags", []),
                    "score": score,
                    "matched_words": list(set(matched_words)),
                    "source": "local_keyword_search"
                })
                seen_ids.add(knowledge_id)
        
        # 按分数排序
        results.sort(key=lambda x: x["score"], reverse=True)
        
        # 如果本地知识不足，尝试从缓存获取
        if len(results) < limit and self.cache_manager:
            try:
                cached_results = self._search_in_cache(query, limit - len(results))
                results.extend(cached_results)
            except Exception as e:
                logger.warning(f"缓存搜索失败: {str(e)}")
        
        return results[:limit]
    
    def _search_in_cache(self, query: str, limit: int) -> List[Dict[str, Any]]:
        """在缓存中搜索"""
        cache_key = f"knowledge_search:{query}"
        cached_data = self.cache_manager.get(cache_key)
        
        if cached_data:
            logger.info(f"从缓存中找到搜索结果: {query}")
            return cached_data[:limit]
        
        return []
    
    def semantic_fallback_search(self, query: str, context: Optional[str] = None, limit: int = 10) -> Dict[str, Any]:
        """语义搜索降级策略"""
        # 1. 首先尝试关键词搜索
        keyword_results = self.keyword_search(query, limit)
        
        # 2. 如果结果不足，尝试扩展查询
        if len(keyword_results) < limit:
            expanded_query = self._expand_query(query)
            expanded_results = self.keyword_search(expanded_query, limit - len(keyword_results))
            
            # 合并结果，去重
            all_ids = {r["knowledge_id"] for r in keyword_results}
            for result in expanded_results:
                if result["knowledge_id"] not in all_ids:
                    keyword_results.append(result)
                    all_ids.add(result["knowledge_id"])
        
        # 3. 如果仍然不足，尝试上下文相关搜索
        if context and len(keyword_results) < limit:
            context_results = self._context_aware_search(query, context, limit - len(keyword_results))
            keyword_results.extend(context_results)
        
        return {
            "status": "partial_success",
            "message": "向量搜索不可用，已使用语义降级搜索",
            "results": keyword_results[:limit],
            "total": len(keyword_results),
            "source": "semantic_fallback",
            "fallback_reason": self.fallback_reason
        }
    
    def _expand_query(self, query: str) -> str:
        """扩展查询词"""
        # 简单的查询扩展规则
        expansion_rules = {
            "审计": "审计 检查 监督 评估",
            "财务": "财务 会计 账务 资金",
            "采购": "采购 招标 投标 供应商",
            "工程": "工程 项目 建设 施工",
            "合规": "合规 合法 法规 法律"
        }
        
        expanded_query = query
        for term, expansion in expansion_rules.items():
            if term in query:
                expanded_query += " " + expansion
        
        return expanded_query
    
    def _context_aware_search(self, query: str, context: str, limit: int) -> List[Dict[str, Any]]:
        """上下文感知搜索"""
        # 从上下文中提取关键词
        context_keywords = re.findall(r'\b[\u4e00-\u9fff]{2,6}\b', context.lower())
        
        # 选择最相关的关键词
        relevant_keywords = []
        for keyword in context_keywords:
            if keyword in self.keyword_index:
                relevant_keywords.append(keyword)
        
        # 如果找到相关关键词，使用它们进行搜索
        if relevant_keywords:
            # 选择前3个关键词
            top_keywords = relevant_keywords[:3]
            combined_query = " ".join([query] + top_keywords)
            return self.keyword_search(combined_query, limit)
        
        return []
    
    def get_similar_knowledge(self, knowledge_id: str, limit: int = 5) -> List[Dict[str, Any]]:
        """获取相似知识（降级版）"""
        if knowledge_id not in self.local_knowledge_store:
            return []
        
        current_item = self.local_knowledge_store[knowledge_id]
        current_title = current_item.get("title", "").lower()
        current_tags = [tag.lower() for tag in current_item.get("tags", [])]
        current_category = current_item.get("category", "")
        
        similarities = []
        
        for other_id, other_item in self.local_knowledge_store.items():
            if other_id == knowledge_id:
                continue
            
            other_title = other_item.get("title", "").lower()
            other_tags = [tag.lower() for tag in other_item.get("tags", [])]
            other_category = other_item.get("category", "")
            
            # 计算相似度分数
            similarity_score = 0
            
            # 类别相同
            if current_category == other_category:
                similarity_score += 2
            
            # 标签重叠
            common_tags = set(current_tags) & set(other_tags)
            similarity_score += len(common_tags)
            
            # 标题相似（简单实现）
            if any(tag in other_title for tag in current_tags):
                similarity_score += 1
            if any(tag in current_title for tag in other_tags):
                similarity_score += 1
            
            if similarity_score > 0:
                similarities.append({
                    "knowledge_id": other_id,
                    "title": other_item.get("title", ""),
                    "category": other_category,
                    "similarity_score": similarity_score,
                    "common_tags": list(common_tags),
                    "source": "local_similarity"
                })
        
        # 按相似度排序
        similarities.sort(key=lambda x: x["similarity_score"], reverse=True)
        
        return similarities[:limit]
    
    def hybrid_search_fallback(self, query: str, filters: Optional[Dict[str, Any]] = None, limit: int = 10) -> Dict[str, Any]:
        """混合搜索降级策略"""
        filters = filters or {}
        
        # 1. 执行关键词搜索
        keyword_results = self.keyword_search(query, limit * 2)
        
        # 2. 应用过滤器
        filtered_results = []
        for result in keyword_results:
            if self._apply_filters(result, filters):
                filtered_results.append(result)
        
        # 3. 如果过滤后结果不足，放宽过滤条件
        if len(filtered_results) < limit:
            relaxed_results = []
            for result in keyword_results:
                if result["knowledge_id"] not in [r["knowledge_id"] for r in filtered_results]:
                    if self._apply_filters(result, filters, strict=False):
                        relaxed_results.append(result)
            
            filtered_results.extend(relaxed_results)
        
        # 4. 重新排序
        filtered_results.sort(key=lambda x: x["score"], reverse=True)
        
        return {
            "status": "partial_success",
            "message": "混合搜索不可用，已使用降级搜索",
            "query": query,
            "filters": filters,
            "results": filtered_results[:limit],
            "total": len(filtered_results),
            "source": "hybrid_search_fallback"
        }
    
    def _apply_filters(self, result: Dict[str, Any], filters: Dict[str, Any], strict: bool = True) -> bool:
        """应用过滤器"""
        if not filters:
            return True
        
        # 类别过滤
        if "category" in filters:
            expected_category = filters["category"]
            actual_category = result.get("category", "")
            
            if strict:
                if actual_category != expected_category:
                    return False
            else:
                # 宽松模式：部分匹配
                if expected_category not in actual_category and actual_category not in expected_category:
                    return False
        
        # 标签过滤
        if "tags" in filters:
            expected_tags = set(filters["tags"])
            actual_tags = set(result.get("tags", []))
            
            if strict:
                if not expected_tags.issubset(actual_tags):
                    return False
            else:
                # 宽松模式：至少有一个标签匹配
                if not expected_tags & actual_tags:
                    return False
        
        # 敏感度过滤
        if "sensitive_only" in filters and filters["sensitive_only"]:
            if not result.get("is_sensitive", False):
                return False
        
        return True
    
    def cache_warm_up(self, warm_up_data: Optional[List[Dict[str, Any]]] = None):
        """缓存预热"""
        if not self.cache_manager:
            return
        
        if warm_up_data:
            self.add_local_knowledge(warm_up_data)
        
        # 预加载常见查询
        common_queries = [
            "审计报告",
            "财务报表",
            "采购流程",
            "工程管理",
            "合规要求",
            "内部控制",
            "风险管理"
        ]
        
        for query in common_queries:
            results = self.keyword_search(query, 5)
            if results:
                cache_key = f"knowledge_search:{query}"
                self.cache_manager.set(cache_key, results, ttl=3600)  # 缓存1小时
        
        logger.info(f"知识库降级缓存预热完成，预加载 {len(common_queries)} 个常见查询")
    
    def get_stats(self) -> Dict[str, Any]:
        """获取降级管理器统计信息"""
        return {
            "fallback_mode": self.fallback_mode,
            "fallback_reason": self.fallback_reason,
            "local_knowledge_count": len(self.local_knowledge_store),
            "keyword_index_size": len(self.keyword_index),
            "cache_manager_available": self.cache_manager is not None
        }


def create_fallback_manager() -> KnowledgeFallbackManager:
    """创建降级管理器实例"""
    manager = KnowledgeFallbackManager()
    
    # 预加载一些默认知识
    default_knowledge = [
        {
            "knowledge_id": "default_001",
            "title": "审计报告基本要素",
            "content": "审计报告应包括以下基本要素：审计目标、审计范围、审计方法、审计发现、审计建议、审计结论。报告应客观公正，证据充分，建议具有可操作性。",
            "category": "审计基础",
            "tags": ["审计报告", "审计要素", "审计基础"],
            "is_sensitive": False
        },
        {
            "knowledge_id": "default_002",
            "title": "财务报表审计要点",
            "content": "财务报表审计应重点关注：1. 报表的真实性和完整性 2. 会计政策的合理性 3. 重要会计估计的准确性 4. 关联方交易的公允性 5. 持续经营能力的评估。",
            "category": "财务审计",
            "tags": ["财务报表", "财务审计", "会计政策"],
            "is_sensitive": False
        },
        {
            "knowledge_id": "default_003",
            "title": "采购审计常见问题",
            "content": "采购审计中常见问题包括：1. 未按规定招标 2. 评标过程不规范 3. 合同条款不明确 4. 供应商选择不当 5. 采购价格不合理 6. 验收程序不严格。",
            "category": "采购审计",
            "tags": ["采购审计", "招标", "供应商"],
            "is_sensitive": False
        },
        {
            "knowledge_id": "default_004",
            "title": "工程审计风险控制",
            "content": "工程审计应重点控制以下风险：1. 工程变更风险 2. 预算超支风险 3. 工期延误风险 4. 质量安全风险 5. 结算纠纷风险。审计人员应关注关键控制点的有效性。",
            "category": "工程审计",
            "tags": ["工程审计", "风险管理", "工程变更"],
            "is_sensitive": False
        },
        {
            "knowledge_id": "default_005",
            "title": "合规审计法律法规",
            "content": "合规审计涉及的主要法律法规包括：公司法、合同法、招投标法、会计法、税法、反不正当竞争法等。审计人员应熟悉相关法律法规的最新修订情况。",
            "category": "合规审计",
            "tags": ["合规审计", "法律法规", "法律合规"],
            "is_sensitive": False
        }
    ]
    
    manager.add_local_knowledge(default_knowledge)
    manager.cache_warm_up()
    
    return manager


# 全局降级管理器实例
_fallback_manager: Optional[KnowledgeFallbackManager] = None

def get_fallback_manager() -> KnowledgeFallbackManager:
    """获取降级管理器实例"""
    global _fallback_manager
    
    if _fallback_manager is None:
        _fallback_manager = create_fallback_manager()
    
    return _fallback_manager