from abc import ABC, abstractmethod
from typing import Dict, List, Any


class ReportGeneratorInterface(ABC):
    """报告生成器接口"""

    @abstractmethod
    def generate_report(self, data: Dict[str, Any]) -> str:
        """生成报告"""
        pass

    @abstractmethod
    def generate_evidence(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """生成审计取证"""
        pass

    @abstractmethod
    def generate_working_paper(self, data: Dict[str, Any]) -> str:
        """生成工作底稿"""
        pass