"""
规则-知识库桥接
建立审计规则与知识库中法规、案例的双向关联关系
"""

import json
from typing import Dict, List, Any, Optional
from pathlib import Path

from app.core.logger import logger

# 尝试导入统一知识库
try:
    from app.services.unified_knowledge_base import UnifiedKnowledgeBase
    _kb_available = True
except ImportError:
    _kb_available = False
    UnifiedKnowledgeBase = None


class RuleKBBridge:
    """规则-知识库桥接器"""

    def __init__(self, knowledge_base: Optional[Any] = None):
        """
        初始化规则-知识库桥接器

        Args:
            knowledge_base: 知识库实例
        """
        if knowledge_base:
            self.kb = knowledge_base
        elif _kb_available:
            self.kb = UnifiedKnowledgeBase()
        else:
            self.kb = None
            logger.warning("Knowledge base not available")

        self.links_file = Path("app/data/rule_kb_links.json")
        self.links: Dict[str, Dict[str, List[str]]] = {}
        
        self._load_links()
        
        logger.info("RuleKBBridge initialized")

    def _load_links(self) -> bool:
        """
        加载关联关系

        Returns:
            bool: 是否成功加载
        """
        try:
            if self.links_file.exists():
                with open(self.links_file, 'r', encoding='utf-8') as f:
                    self.links = json.load(f)
                logger.info(f"Loaded links for {len(self.links)} rules")
                return True
            else:
                self.links = {}
                return False
        except Exception as e:
            logger.error(f"Failed to load links: {str(e)}")
            self.links = {}
            return False

    def _save_links(self) -> bool:
        """
        保存关联关系

        Returns:
            bool: 是否成功保存
        """
        try:
            # 确保目录存在
            self.links_file.parent.mkdir(parents=True, exist_ok=True)
            
            with open(self.links_file, 'w', encoding='utf-8') as f:
                json.dump(self.links, f, ensure_ascii=False, indent=2)
            
            logger.info(f"Saved links for {len(self.links)} rules")
            return True
        except Exception as e:
            logger.error(f"Failed to save links: {str(e)}")
            return False

    def link_rule_to_regulation(self, rule_id: str, regulation_id: str) -> bool:
        """
        将规则关联到法规

        Args:
            rule_id: 规则ID
            regulation_id: 法规ID

        Returns:
            bool: 是否成功关联
        """
        try:
            if rule_id not in self.links:
                self.links[rule_id] = {
                    'regulations': [],
                    'cases': []
                }

            if regulation_id not in self.links[rule_id]['regulations']:
                self.links[rule_id]['regulations'].append(regulation_id)
                logger.info(f"Linked rule {rule_id} to regulation {regulation_id}")

            return self._save_links()
        except Exception as e:
            logger.error(f"Failed to link rule to regulation: {str(e)}")
            return False

    def link_rule_to_case(self, rule_id: str, case_id: str) -> bool:
        """
        将规则关联到案例

        Args:
            rule_id: 规则ID
            case_id: 案例ID

        Returns:
            bool: 是否成功关联
        """
        try:
            if rule_id not in self.links:
                self.links[rule_id] = {
                    'regulations': [],
                    'cases': []
                }

            if case_id not in self.links[rule_id]['cases']:
                self.links[rule_id]['cases'].append(case_id)
                logger.info(f"Linked rule {rule_id} to case {case_id}")

            return self._save_links()
        except Exception as e:
            logger.error(f"Failed to link rule to case: {str(e)}")
            return False

    def find_related_cases(self, rule_id: str, top_k: int = 10) -> List[Dict[str, Any]]:
        """
        查找与规则相关的案例

        Args:
            rule_id: 规则ID
            top_k: 返回结果数量

        Returns:
            List[Dict[str, Any]]: 相关案例列表
        """
        if not self.kb:
            logger.warning("Knowledge base not available")
            return []

        try:
            # 获取规则的关键词
            # 这里简化实现，实际应该从规则管理器获取
            # 假设规则ID包含类别信息
            
            # 在知识库中搜索相关案例
            # 这里简化实现，实际应该使用规则的详细信息
            query = f"rule_{rule_id}"  # 简化查询
            
            if hasattr(self.kb, 'search'):
                cases = self.kb.search(query, top_k=top_k, item_type='case')
                return cases
            else:
                logger.warning("Knowledge base does not support search")
                return []

        except Exception as e:
            logger.error(f"Failed to find related cases: {str(e)}")
            return []

    def find_related_regulations(self, rule_id: str, top_k: int = 10) -> List[Dict[str, Any]]:
        """
        查找与规则相关的法规

        Args:
            rule_id: 规则ID
            top_k: 返回结果数量

        Returns:
            List[Dict[str, Any]]: 相关法规列表
        """
        if not self.kb:
            logger.warning("Knowledge base not available")
            return []

        try:
            # 在知识库中搜索相关法规
            query = f"rule_{rule_id}"  # 简化查询
            
            if hasattr(self.kb, 'search'):
                regulations = self.kb.search(query, top_k=top_k, item_type='regulation')
                return regulations
            else:
                logger.warning("Knowledge base does not support search")
                return []

        except Exception as e:
            logger.error(f"Failed to find related regulations: {str(e)}")
            return []

    def get_rule_links(self, rule_id: str) -> Dict[str, List[str]]:
        """
        获取规则的所有关联

        Args:
            rule_id: 规则ID

        Returns:
            Dict[str, List[str]]: 关联信息 {'regulations': [...], 'cases': [...]}
        """
        return self.links.get(rule_id, {'regulations': [], 'cases': []})

    def suggest_new_rules(self, knowledge_items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        基于知识项建议新规则

        Args:
            knowledge_items: 知识项列表

        Returns:
            List[Dict[str, Any]]: 新规则建议列表
        """
        suggestions = []

        for item in knowledge_items:
            # 分析知识项，提取可能的规则特征
            item_type = item.get('item_type', '')
            content = item.get('content', '')
            keywords = item.get('metadata', {}).get('keywords', [])

            # 如果是案例，分析是否可以提取规则
            if item_type == 'case':
                suggestion = {
                    'source': 'case',
                    'source_id': item.get('id'),
                    'suggested_keywords': keywords[:5],  # 取前5个关键词
                    'suggested_category': item.get('category', '未分类'),
                    'confidence': 0.7,  # 置信度
                    'reason': f"Based on case: {item.get('title', 'Unknown')}"
                }
                suggestions.append(suggestion)

            # 如果是法规，分析是否可以提取规则
            elif item_type == 'regulation':
                suggestion = {
                    'source': 'regulation',
                    'source_id': item.get('id'),
                    'suggested_keywords': keywords[:5],
                    'suggested_category': '合规性',
                    'confidence': 0.8,
                    'reason': f"Based on regulation: {item.get('title', 'Unknown')}"
                }
                suggestions.append(suggestion)

        logger.info(f"Generated {len(suggestions)} rule suggestions")
        return suggestions

    def auto_link_rules(self, rules: List[Dict[str, Any]], 
                       similarity_threshold: float = 0.7) -> Dict[str, Any]:
        """
        自动关联规则到知识库

        Args:
            rules: 规则列表
            similarity_threshold: 相似度阈值

        Returns:
            Dict[str, Any]: 关联结果统计
        """
        if not self.kb:
            logger.warning("Knowledge base not available")
            return {
                'success': False,
                'error': 'Knowledge base not available'
            }

        stats = {
            'total_rules': len(rules),
            'rules_linked': 0,
            'total_links': 0,
            'links_by_rule': {}
        }

        for rule in rules:
            rule_id = rule.get('id')
            keywords = rule.get('keywords', [])
            category = rule.get('category', '')

            # 构建查询
            query = ' '.join(keywords[:3])  # 使用前3个关键词

            # 搜索相关法规
            try:
                regulations = self.find_related_regulations(rule_id, top_k=5)
                for reg in regulations:
                    reg_id = reg.get('id')
                    if reg_id:
                        self.link_rule_to_regulation(rule_id, reg_id)
                        stats['total_links'] += 1

                # 搜索相关案例
                cases = self.find_related_cases(rule_id, top_k=5)
                for case in cases:
                    case_id = case.get('id')
                    if case_id:
                        self.link_rule_to_case(rule_id, case_id)
                        stats['total_links'] += 1

                if regulations or cases:
                    stats['rules_linked'] += 1
                    stats['links_by_rule'][rule_id] = {
                        'regulations': len(regulations),
                        'cases': len(cases)
                    }

            except Exception as e:
                logger.error(f"Failed to auto-link rule {rule_id}: {str(e)}")

        logger.info(f"Auto-link completed: {stats}")
        return stats

    def get_unlinked_rules(self, rules: List[Dict[str, Any]]) -> List[str]:
        """
        获取未关联的规则

        Args:
            rules: 规则列表

        Returns:
            List[str]: 未关联的规则ID列表
        """
        unlinked = []
        for rule in rules:
            rule_id = rule.get('id')
            links = self.get_rule_links(rule_id)
            
            if not links['regulations'] and not links['cases']:
                unlinked.append(rule_id)

        return unlinked

    def validate_rule_links(self, rule_id: str) -> Tuple[bool, str]:
        """
        验证规则的关联是否有效

        Args:
            rule_id: 规则ID

        Returns:
            Tuple[bool, str]: (是否有效, 原因)
        """
        links = self.get_rule_links(rule_id)

        if not links['regulations'] and not links['cases']:
            return False, "Rule has no links to knowledge base"

        # 检查关联的知识项是否存在
        if self.kb:
            for reg_id in links['regulations']:
                if hasattr(self.kb, 'get_item'):
                    item = self.kb.get_item(reg_id)
                    if not item:
                        logger.warning(f"Linked regulation {reg_id} not found in knowledge base")

            for case_id in links['cases']:
                if hasattr(self.kb, 'get_item'):
                    item = self.kb.get_item(case_id)
                    if not item:
                        logger.warning(f"Linked case {case_id} not found in knowledge base")

        return True, "Rule has valid links"


# 导入Tuple
from typing import Tuple
