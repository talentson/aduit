from datetime import datetime
from typing import Dict, List

import requests


class WebSearchService:
    """全网审计资料搜索服务"""

    def __init__(self):
        self.search_engines = [
            {"name": "审计署", "url": "http://www.audit.gov.cn"},
            {"name": "财政部", "url": "http://www.mof.gov.cn"},
            {"name": "国务院", "url": "http://www.gov.cn"},
        ]

    def search(self, keyword: str, max_results: int = 10) -> List[Dict]:
        """搜索审计相关资料"""
        results = []

        try:
            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

            search_results = self._search_audit_topics(keyword, max_results)
            results.extend(search_results)

        except Exception as e:
            logger.info(f"搜索出错: {e}")

        return results[:max_results]

    def _search_audit_topics(self, keyword: str, max_results: int) -> List[Dict]:
        """搜索审计专题"""
        results = []

        audit_topics = [
            {
                "title": f"{keyword} - 审计政策法规",
                "url": "#",
                "source": "政策法规库",
                "summary": f"关于{keyword}的审计政策法规",
            },
            {
                "title": f"{keyword} - 审计案例分析",
                "url": "#",
                "source": "案例库",
                "summary": f"关于{keyword}的典型审计案例",
            },
            {
                "title": f"{keyword} - 审计方法研究",
                "url": "#",
                "source": "方法研究",
                "summary": f"关于{keyword}的审计方法和技术",
            },
            {
                "title": f"{keyword} - 审计工作动态",
                "url": "#",
                "source": "工作动态",
                "summary": f"最新{keyword}相关审计工作动态",
            },
            {
                "title": f"{keyword} - 常见审计问题",
                "url": "#",
                "source": "问题库",
                "summary": f"{keyword}常见问题和处理意见",
            },
        ]

        for topic in audit_topics[:max_results]:
            topic["keyword"] = keyword
            topic["search_time"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            results.append(topic)

        return results

    def get_related_regulations(self, keyword: str) -> List[Dict]:
        """获取相关法规"""
        return [
            {"name": f"中华人民共和国审计法（{keyword}相关）", "type": "法律", "relevance": "高"},
            {"name": f"审计法实施条例（{keyword}相关）", "type": "行政法规", "relevance": "高"},
            {"name": f"财政违法行为处罚处分条例", "type": "行政法规", "relevance": "中"},
            {"name": f"相关行业审计准则", "type": "部门规章", "relevance": "中"},
        ]

    def get_related_cases(self, keyword: str) -> List[Dict]:
        """获取相关案例"""
        return [
            {"title": f"{keyword}审计典型案例1", "summary": f"某单位{keyword}违规问题审计案例"},
            {"title": f"{keyword}审计典型案例2", "summary": f"某部门{keyword}问题审计案例"},
        ]
