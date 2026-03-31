from abc import ABC, abstractmethod
from typing import Dict, List, Optional


class ILLMService(ABC):
    """大模型服务接口"""

    @abstractmethod
    def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """对话接口"""
        pass

    @abstractmethod
    def embed(self, text: str) -> List[float]:
        """文本嵌入接口"""
        pass

    @abstractmethod
    def batch_chat(self, batch_messages: List[List[Dict[str, str]]]) -> List[str]:
        """批量对话接口"""
        pass

    @abstractmethod
    def stream_chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """流式对话接口"""
        pass