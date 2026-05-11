"""
Enhanced Web Search Service with Tavily Integration
集成 Tavily AI 搜索 + 多源检索
"""

import os
import json
import requests
from datetime import datetime
from typing import Dict, List, Optional, Any

try:
    from tavily import TavilyClient
    TAVILY_AVAILABLE = True
except ImportError:
    TAVILY_AVAILABLE = False

class EnhancedWebSearchService:
    """增强的网络搜索服务 - 支持多搜索引擎"""

    def __init__(self):
        self.tavily_client = None
        self.tavily_api_key = os.getenv("TAVILY_API_KEY")
        
        # 初始化 Tavily 客户端
        if TAVILY_AVAILABLE and self.tavily_api_key:
            try:
                self.tavily_client = TavilyClient(api_key=self.tavily_api_key)
                logger.info("[OK] Tavily search service initialized")
            except Exception as e:
                logger.info(f"[WARN] Tavily init failed: {e}")
        
        # 备用搜索引擎配置
        self.fallback_engines = [
            {"name": "审计署", "url": "http://www.audit.gov.cn", "type": "government"},
            {"name": "财政部", "url": "http://www.mof.gov.cn", "type": "government"},
            {"name": "国务院", "url": "http://www.gov.cn", "type": "government"},
            {"name": "国家法律法规库", "url": "http://flk.npc.gov.cn", "type": "law"},
        ]
    
    def search(self, keyword: str, max_results: int = 10, include_ai_answer: bool = True) -> Dict[str, Any]:
        """
        综合搜索 - Tavily + 本地知识库
        """
        results = {
            "keyword": keyword,
            "search_time": datetime.now().isoformat(),
            "source": "enhanced",
            "ai_answer": None,
            "results": [],
            "regulations": [],
            "cases": [],
        }
        
        # 1. 使用 Tavily 搜索
        if self.tavily_client:
            try:
                tavily_results = self.tavily_search(keyword, max_results, include_ai_answer)
                results.update(tavily_results)
            except Exception as e:
                logger.info(f"Tavily 搜索失败: {e}")
        
        # 2. 如果 Tavily 不可用或结果不足，使用备用
        if not results["results"] or len(results["results"]) < max_results:
            fallback_results = self._search_fallback(keyword, max_results)
            results["results"].extend(fallback_results)
        
        # 3. 获取相关法规
        results["regulations"] = self._get_related_regulations(keyword)
        
        # 去重并限制数量
        results["results"] = self._deduplicate(results["results"])[:max_results]
        
        return results
    
    def tavily_search(self, keyword: str, max_results: int = 10, include_ai_answer: bool = True) -> Dict:
        """
        使用 Tavily API 搜索
        """
        if not self.tavily_client:
            return {"ai_answer": None, "results": []}
        
        try:
            # 使用 Tavily 的深度搜索
            response = self.tavily_client.search(
                query=keyword,
                max_results=max_results,
                include_answer=include_ai_answer,
                include_images=False,
                include_raw_content=False,
            )
            
            results = {
                "ai_answer": response.get("answer"),
                "results": [],
                "source": "tavily",
            }
            
            for item in response.get("results", []):
                results["results"].append({
                    "title": item.get("title", ""),
                    "url": item.get("url", ""),
                    "content": item.get("content", "")[:500],  # 截取前500字
                    "score": item.get("score", 0),
                    "source": "tavily",
                    "crawl_date": datetime.now().isoformat(),
                })
            
            return results
            
        except Exception as e:
            logger.info(f"Tavily API 错误: {e}")
            return {"ai_answer": None, "results": [], "error": str(e)}
    
    def tavily_research(self, query: str) -> Dict:
        """
        使用 Tavily 深度研究模式
        """
        if not self.tavily_client:
            return {"error": "Tavily not configured"}
        
        try:
            response = self.tavily_client.research(query=query)
            return {
                "query": query,
                "research": response,
                "sources": [r.get("url") for r in response.get("results", [])],
            }
        except Exception as e:
            return {"error": str(e)}
    
    def tavily_extract(self, urls: List[str], query: str = None) -> List[Dict]:
        """
        使用 Tavily 提取多个URL的内容
        """
        if not self.tavily_client:
            return [{"error": "Tavily not configured"}]
        
        try:
            response = self.tavily_client.extract(urls=urls)
            return response.get("results", [])
        except Exception as e:
            return [{"error": str(e)}]
    
    def _search_fallback(self, keyword: str, max_results: int) -> List[Dict]:
        """
        备用搜索 - 当 Tavily 不可用时
        """
        return [
            {
                "title": f"{keyword} - 审计法规参考",
                "url": "http://flk.npc.gov.cn",
                "content": f"关于{keyword}的审计法规可在国家法律法规数据库查询",
                "score": 0.8,
                "source": "fallback",
            },
            {
                "title": f"{keyword} - 审计案例分析",
                "url": "http://www.audit.gov.cn",
                "content": f"审计署官网提供{keyword}相关案例参考",
                "score": 0.7,
                "source": "fallback",
            },
            {
                "title": f"{keyword} - 财政部相关政策",
                "url": "http://www.mof.gov.cn",
                "content": f"财政部发布关于{keyword}的财务规定",
                "score": 0.6,
                "source": "fallback",
            },
        ][:max_results]
    
    def _get_related_regulations(self, keyword: str) -> List[Dict]:
        """
        获取相关法规
        """
        return [
            {"name": f"中华人民共和国审计法", "type": "法律", "relevance": "高"},
            {"name": f"审计法实施条例", "type": "行政法规", "relevance": "高"},
            {"name": f"国家审计准则", "type": "部门规章", "relevance": "中"},
            {"name": f"财政违法行为处罚处分条例", "type": "行政法规", "relevance": "中"},
        ]
    
    def _deduplicate(self, results: List[Dict]) -> List[Dict]:
        """去重"""
        seen = set()
        unique = []
        for r in results:
            url = r.get("url", "")
            if url and url not in seen and url != "#":
                seen.add(url)
                unique.append(r)
        return unique
    
    def get_status(self) -> Dict:
        """获取服务状态"""
        return {
            "tavily_enabled": self.tavily_client is not None,
            "tavily_api_key_set": bool(self.tavily_api_key),
            "fallback_engines": len(self.fallback_engines),
        }


# 单例模式
_web_search_service = None

def get_enhanced_web_search() -> EnhancedWebSearchService:
    """获取增强搜索服务实例"""
    global _web_search_service
    if _web_search_service is None:
        _web_search_service = EnhancedWebSearchService()
    return _web_search_service
