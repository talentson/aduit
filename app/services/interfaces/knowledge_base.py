from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional


class IKnowledgeBase(ABC):
    """知识库接口"""

    @abstractmethod
    def search(self, query: str = "", category: Optional[str] = None, limit: int = 10) -> List[Dict]:
        """搜索知识"""
        pass

    @abstractmethod
    def search_issues(
        self, keyword: str = "", category: str = "", severity: str = ""
    ) -> List[Dict]:
        """搜索问题库"""
        pass

    @abstractmethod
    def search_regulations(self, keyword: str = "", category: str = "") -> List[Dict]:
        """搜索法规库"""
        pass

    @abstractmethod
    def search_cases(self, keyword: str = "", category: str = "") -> List[Dict]:
        """搜索案例库"""
        pass

    @abstractmethod
    def get_issue_by_keywords(self, keywords: List[str]) -> List[Dict]:
        """根据关键词匹配问题"""
        pass

    @abstractmethod
    def get_regulation_by_issue(self, issue_category: str) -> List[Dict]:
        """根据问题类别查找相关法规"""
        pass

    @abstractmethod
    def get_all_categories(self) -> Dict[str, List[str]]:
        """获取所有分类"""
        pass

    @abstractmethod
    def export_knowledge(self, knowledge_type: str = "all") -> Dict:
        """导出知识库"""
        pass

    @abstractmethod
    def build_knowledge_graph(self) -> Dict:
        """构建知识图谱"""
        pass

    @abstractmethod
    def get_related_knowledge(self, item_id: str, item_type: str) -> Dict:
        """获取相关知识，支持智能关联推荐"""
        pass

    @abstractmethod
    def intelligent_search(self, query: str, limit: int = 20) -> Dict:
        """智能搜索，支持跨库搜索和语义理解"""
        pass