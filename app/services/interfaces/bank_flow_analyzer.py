from abc import ABC, abstractmethod
from typing import Dict, List, Any


class BankFlowAnalyzerInterface(ABC):
    """银行流水分析器接口"""

    @abstractmethod
    def analyze_bank_flow(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """分析银行流水"""
        pass

    @abstractmethod
    def detect_anomalies(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """检测异常交易"""
        pass

    @abstractmethod
    def generate_bank_report(self, data: Dict[str, Any]) -> str:
        """生成银行流水报告"""
        pass