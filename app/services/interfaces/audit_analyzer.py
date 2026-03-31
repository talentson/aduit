from abc import ABC, abstractmethod
from typing import Dict, List, Any


class AuditAnalyzerInterface(ABC):
    """审计分析器接口"""

    @abstractmethod
    def analyze(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """分析数据并返回审计问题"""
        pass

    @abstractmethod
    def extract_key_info(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """提取关键信息"""
        pass

    @abstractmethod
    def match_rules(self, extracted_info: Dict[str, Any]) -> List[Dict[str, Any]]:
        """匹配规则库"""
        pass
