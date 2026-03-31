from abc import ABC, abstractmethod
from typing import Dict, List, Any


class DocumentParserInterface(ABC):
    """文档解析器接口"""

    @abstractmethod
    def parse_files(self, file_paths: List[str]) -> Dict[str, Any]:
        """解析文件"""
        pass

    @abstractmethod
    def parse_text(self, text: str) -> Dict[str, Any]:
        """解析文本"""
        pass

    @abstractmethod
    def parse_table(self, table_data: str) -> Dict[str, Any]:
        """解析表格"""
        pass
