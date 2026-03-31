from abc import ABC, abstractmethod
from typing import Dict, List, Any


class RulesDatabaseInterface(ABC):
    """规则数据库接口"""

    @abstractmethod
    def search_rules(self, keyword: str) -> List[Dict[str, Any]]:
        """搜索规则"""
        pass

    @abstractmethod
    def get_rule_by_id(self, rule_id: str) -> Dict[str, Any]:
        """根据ID获取规则"""
        pass

    @abstractmethod
    def load_rules(self) -> bool:
        """加载规则"""
        pass

    @abstractmethod
    def get_all_rules(self) -> List[Dict[str, Any]]:
        """获取所有规则"""
        pass
