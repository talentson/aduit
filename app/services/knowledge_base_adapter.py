"""
知识库适配器
提供向后兼容的接口，将SimpleKnowledgeBase和AuditKnowledgeBase重定向到UnifiedKnowledgeBase
"""

import warnings
from typing import Dict, List, Optional, Any
from pathlib import Path

from app.core.logger import logger

# 导入统一知识库
try:
    from app.services.unified_knowledge_base import UnifiedKnowledgeBase
    _unified_kb_available = True
except ImportError:
    _unified_kb_available = False
    UnifiedKnowledgeBase = None
    logger.warning("UnifiedKnowledgeBase not available, using fallback implementation")


class SimpleKnowledgeBaseAdapter:
    """
    SimpleKnowledgeBase适配器

    将SimpleKnowledgeBase的接口重定向到UnifiedKnowledgeBase
    保持向后兼容性
    """

    def __init__(self):
        """初始化适配器"""
        if _unified_kb_available:
            self._unified_kb = UnifiedKnowledgeBase()
            logger.info("SimpleKnowledgeBaseAdapter initialized with UnifiedKnowledgeBase")
        else:
            self._unified_kb = None
            self._fallback_data = []
            logger.warning("SimpleKnowledgeBaseAdapter using fallback implementation")

        # 发出废弃警告
        warnings.warn(
            "SimpleKnowledgeBase is deprecated, use UnifiedKnowledgeBase instead",
            DeprecationWarning,
            stacklevel=2
        )

    def search_knowledge(self, query: str = "", top_k: int = 10,
                        category: Optional[str] = None) -> List[Dict]:
        """
        搜索知识

        Args:
            query: 查询字符串
            top_k: 返回结果数量
            category: 类别过滤

        Returns:
            List[Dict]: 搜索结果
        """
        if self._unified_kb:
            # 使用统一知识库搜索
            try:
                results = self._unified_kb.search(query, top_k=top_k, category=category)
                return self._convert_results(results)
            except Exception as e:
                logger.error(f"UnifiedKnowledgeBase search failed: {str(e)}")
                return []
        else:
            # 降级实现
            return self._fallback_search(query, top_k, category)

    def add_knowledge(self, item: Dict[str, Any]) -> bool:
        """
        添加知识项

        Args:
            item: 知识项

        Returns:
            bool: 是否成功
        """
        if self._unified_kb:
            try:
                item_id = self._unified_kb.add_item(item)
                return item_id is not None
            except Exception as e:
                logger.error(f"UnifiedKnowledgeBase add failed: {str(e)}")
                return False
        else:
            # 降级实现
            self._fallback_data.append(item)
            return True

    def get_knowledge_by_id(self, item_id: str) -> Optional[Dict]:
        """
        根据ID获取知识项

        Args:
            item_id: 知识项ID

        Returns:
            Optional[Dict]: 知识项
        """
        if self._unified_kb:
            try:
                return self._unified_kb.get_item(item_id)
            except Exception as e:
                logger.error(f"UnifiedKnowledgeBase get failed: {str(e)}")
                return None
        else:
            # 降级实现
            for item in self._fallback_data:
                if item.get('id') == item_id:
                    return item
            return None

    def _convert_results(self, results: List[Any]) -> List[Dict]:
        """
        转换统一知识库结果为SimpleKnowledgeBase格式

        Args:
            results: 统一知识库结果

        Returns:
            List[Dict]: 转换后的结果
        """
        converted = []
        for result in results:
            if isinstance(result, dict):
                converted.append(result)
            else:
                # 假设是对象，转换为字典
                converted.append({
                    'id': getattr(result, 'id', ''),
                    'content': getattr(result, 'content', ''),
                    'metadata': getattr(result, 'metadata', {})
                })
        return converted

    def _fallback_search(self, query: str, top_k: int,
                        category: Optional[str]) -> List[Dict]:
        """
        降级搜索实现

        Args:
            query: 查询字符串
            top_k: 返回结果数量
            category: 类别过滤

        Returns:
            List[Dict]: 搜索结果
        """
        results = []
        for item in self._fallback_data:
            # 简单的关键词匹配
            content = item.get('content', '')
            if query.lower() in content.lower():
                if category is None or item.get('metadata', {}).get('category') == category:
                    results.append(item)
                    if len(results) >= top_k:
                        break
        return results


class AuditKnowledgeBaseAdapter:
    """
    AuditKnowledgeBase适配器

    将AuditKnowledgeBase的接口重定向到UnifiedKnowledgeBase
    保持向后兼容性
    """

    def __init__(self):
        """初始化适配器"""
        if _unified_kb_available:
            self._unified_kb = UnifiedKnowledgeBase()
            logger.info("AuditKnowledgeBaseAdapter initialized with UnifiedKnowledgeBase")
        else:
            self._unified_kb = None
            logger.warning("AuditKnowledgeBaseAdapter using fallback implementation")

        # 发出废弃警告
        warnings.warn(
            "AuditKnowledgeBase is deprecated, use UnifiedKnowledgeBase instead",
            DeprecationWarning,
            stacklevel=2
        )

    def search_regulations(self, query: str, top_k: int = 10) -> List[Dict]:
        """
        搜索法规

        Args:
            query: 查询字符串
            top_k: 返回结果数量

        Returns:
            List[Dict]: 法规列表
        """
        if self._unified_kb:
            try:
                results = self._unified_kb.search(
                    query,
                    top_k=top_k,
                    item_type='regulation'
                )
                return self._convert_results(results)
            except Exception as e:
                logger.error(f"UnifiedKnowledgeBase search_regulations failed: {str(e)}")
                return []
        else:
            return []

    def search_cases(self, query: str, top_k: int = 10) -> List[Dict]:
        """
        搜索案例

        Args:
            query: 查询字符串
            top_k: 返回结果数量

        Returns:
            List[Dict]: 案例列表
        """
        if self._unified_kb:
            try:
                results = self._unified_kb.search(
                    query,
                    top_k=top_k,
                    item_type='case'
                )
                return self._convert_results(results)
            except Exception as e:
                logger.error(f"UnifiedKnowledgeBase search_cases failed: {str(e)}")
                return []
        else:
            return []

    def search_methods(self, query: str, top_k: int = 10) -> List[Dict]:
        """
        搜索方法

        Args:
            query: 查询字符串
            top_k: 返回结果数量

        Returns:
            List[Dict]: 方法列表
        """
        if self._unified_kb:
            try:
                results = self._unified_kb.search(
                    query,
                    top_k=top_k,
                    item_type='method'
                )
                return self._convert_results(results)
            except Exception as e:
                logger.error(f"UnifiedKnowledgeBase search_methods failed: {str(e)}")
                return []
        else:
            return []

    def add_regulation(self, regulation: Dict[str, Any]) -> bool:
        """
        添加法规

        Args:
            regulation: 法规数据

        Returns:
            bool: 是否成功
        """
        if self._unified_kb:
            try:
                regulation['item_type'] = 'regulation'
                item_id = self._unified_kb.add_item(regulation)
                return item_id is not None
            except Exception as e:
                logger.error(f"UnifiedKnowledgeBase add_regulation failed: {str(e)}")
                return False
        else:
            return False

    def add_case(self, case: Dict[str, Any]) -> bool:
        """
        添加案例

        Args:
            case: 案例数据

        Returns:
            bool: 是否成功
        """
        if self._unified_kb:
            try:
                case['item_type'] = 'case'
                item_id = self._unified_kb.add_item(case)
                return item_id is not None
            except Exception as e:
                logger.error(f"UnifiedKnowledgeBase add_case failed: {str(e)}")
                return False
        else:
            return False

    def _convert_results(self, results: List[Any]) -> List[Dict]:
        """
        转换统一知识库结果为AuditKnowledgeBase格式

        Args:
            results: 统一知识库结果

        Returns:
            List[Dict]: 转换后的结果
        """
        converted = []
        for result in results:
            if isinstance(result, dict):
                converted.append(result)
            else:
                # 假设是对象，转换为字典
                converted.append({
                    'id': getattr(result, 'id', ''),
                    'content': getattr(result, 'content', ''),
                    'metadata': getattr(result, 'metadata', {})
                })
        return converted


# 创建向后兼容的别名
SimpleKnowledgeBase = SimpleKnowledgeBaseAdapter
AuditKnowledgeBase = AuditKnowledgeBaseAdapter


def get_knowledge_base(kb_type: str = 'unified') -> Any:
    """
    获取知识库实例

    Args:
        kb_type: 知识库类型（'unified', 'simple', 'audit'）

    Returns:
        Any: 知识库实例
    """
    if kb_type == 'unified':
        if _unified_kb_available:
            return UnifiedKnowledgeBase()
        else:
            logger.warning("UnifiedKnowledgeBase not available, using adapter")
            return SimpleKnowledgeBaseAdapter()
    elif kb_type == 'simple':
        return SimpleKnowledgeBaseAdapter()
    elif kb_type == 'audit':
        return AuditKnowledgeBaseAdapter()
    else:
        logger.warning(f"Unknown knowledge base type: {kb_type}, using unified")
        return get_knowledge_base('unified')
