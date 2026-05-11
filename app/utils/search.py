import os
import time
from typing import Any, Dict, List, Optional

import requests
from bs4 import BeautifulSoup


class WebSearcher:
    """网络搜索器 - 用于搜索网络信息"""

    def __init__(self, engine: str = "google"):
        self.engine = engine
        self.api_keys = {
            "google": os.environ.get("GOOGLE_API_KEY"),
            "bing": os.environ.get("BING_API_KEY"),
            "baidu": os.environ.get("BAIDU_API_KEY"),
        }

    def search(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """执行网络搜索"""
        if self.engine == "google":
            return self._search_google(query, top_k)
        elif self.engine == "bing":
            return self._search_bing(query, top_k)
        elif self.engine == "baidu":
            return self._search_baidu(query, top_k)
        else:
            return self._search_google(query, top_k)

    def _search_google(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """使用Google搜索"""
        try:
            api_key = self.api_keys.get("google")
            if not api_key:
                return self._search_google_scraper(query, top_k)

            # 使用Google Custom Search API
            cx = os.environ.get("GOOGLE_CX")
            if not cx:
                return self._search_google_scraper(query, top_k)

            url = "https://customsearch.googleapis.com/customsearch/v1"
            params = {"key": api_key, "cx": cx, "q": query, "num": top_k}

            response = requests.get(url, params=params)
            data = response.json()

            results = []
            for item in data.get("items", []):
                results.append(
                    {
                        "title": item.get("title"),
                        "link": item.get("link"),
                        "snippet": item.get("snippet"),
                        "engine": "google",
                    }
                )

            return results
        except Exception as e:
            logger.info(f"Google搜索失败: {e}")
            return self._search_google_scraper(query, top_k)

    def _search_google_scraper(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """使用网页抓取方式搜索Google"""
        try:
            url = f"https://www.google.com/search?q={requests.utils.quote(query)}"
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
            }

            response = requests.get(url, headers=headers)
            soup = BeautifulSoup(response.text, "html.parser")

            results = []
            for g in soup.find_all("div", class_="g")[:top_k]:
                title_elem = g.find("h3")
                link_elem = g.find("a")
                snippet_elem = g.find("div", class_="VwiC3b")

                if title_elem and link_elem:
                    results.append(
                        {
                            "title": title_elem.text,
                            "link": link_elem.get("href"),
                            "snippet": snippet_elem.text if snippet_elem else "",
                            "engine": "google",
                        }
                    )

            return results
        except Exception as e:
            logger.info(f"Google抓取失败: {e}")
            return []

    def _search_bing(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """使用Bing搜索"""
        try:
            api_key = self.api_keys.get("bing")
            if not api_key:
                return self._search_bing_scraper(query, top_k)

            url = "https://api.bing.microsoft.com/v7.0/search"
            headers = {"Ocp-Apim-Subscription-Key": api_key}
            params = {"q": query, "count": top_k}

            response = requests.get(url, headers=headers, params=params)
            data = response.json()

            results = []
            for item in data.get("webPages", {}).get("value", []):
                results.append(
                    {
                        "title": item.get("name"),
                        "link": item.get("url"),
                        "snippet": item.get("snippet"),
                        "engine": "bing",
                    }
                )

            return results
        except Exception as e:
            logger.info(f"Bing搜索失败: {e}")
            return self._search_bing_scraper(query, top_k)

    def _search_bing_scraper(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """使用网页抓取方式搜索Bing"""
        try:
            url = f"https://www.bing.com/search?q={requests.utils.quote(query)}"
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
            }

            response = requests.get(url, headers=headers)
            soup = BeautifulSoup(response.text, "html.parser")

            results = []
            for result in soup.find_all("li", class_="b_algo")[:top_k]:
                title_elem = result.find("h2")
                link_elem = title_elem.find("a") if title_elem else None
                snippet_elem = result.find("p")

                if title_elem and link_elem:
                    results.append(
                        {
                            "title": title_elem.text,
                            "link": link_elem.get("href"),
                            "snippet": snippet_elem.text if snippet_elem else "",
                            "engine": "bing",
                        }
                    )

            return results
        except Exception as e:
            logger.info(f"Bing抓取失败: {e}")
            return []

    def _search_baidu(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """使用百度搜索"""
        try:
            url = f"https://www.baidu.com/s?wd={requests.utils.quote(query)}"
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
            }

            response = requests.get(url, headers=headers)
            soup = BeautifulSoup(response.text, "html.parser")

            results = []
            for result in soup.find_all("div", class_="result")[:top_k]:
                title_elem = result.find("h3")
                link_elem = title_elem.find("a") if title_elem else None
                snippet_elem = result.find("div", class_="c-abstract")

                if title_elem and link_elem:
                    results.append(
                        {
                            "title": title_elem.text,
                            "link": link_elem.get("href"),
                            "snippet": snippet_elem.text if snippet_elem else "",
                            "engine": "baidu",
                        }
                    )

            return results
        except Exception as e:
            logger.info(f"百度搜索失败: {e}")
            return []

    def fetch_page_content(self, url: str) -> Optional[str]:
        """获取网页内容"""
        try:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
            }

            response = requests.get(url, headers=headers, timeout=10)
            soup = BeautifulSoup(response.text, "html.parser")

            # 提取正文内容
            for script in soup(["script", "style"]):
                script.decompose()

            text = soup.get_text(separator="\n", strip=True)
            return text
        except Exception as e:
            logger.info(f"获取网页内容失败: {e}")
            return None


class SearchManager:
    """搜索管理器 - 统一管理网络搜索服务"""

    def __init__(self):
        self.searchers = {}

    def get_searcher(self, engine: str = "google") -> WebSearcher:
        """获取指定的搜索器"""
        if engine not in self.searchers:
            self.searchers[engine] = WebSearcher(engine)
        return self.searchers[engine]

    def search(self, query: str, top_k: int = 5, engine: str = "google") -> List[Dict[str, Any]]:
        """执行网络搜索"""
        searcher = self.get_searcher(engine)
        return searcher.search(query, top_k)

    def fetch_page_content(self, url: str) -> Optional[str]:
        """获取网页内容"""
        # 使用默认搜索器获取网页内容
        searcher = self.get_searcher()
        return searcher.fetch_page_content(url)

    def multi_engine_search(
        self, query: str, top_k: int = 3, engines: List[str] = None
    ) -> List[Dict[str, Any]]:
        """使用多个搜索引擎进行搜索"""
        if engines is None:
            engines = ["google", "bing", "baidu"]

        all_results = []
        for engine in engines:
            results = self.search(query, top_k, engine)
            all_results.extend(results)

        # 去重
        seen_links = set()
        unique_results = []
        for result in all_results:
            link = result.get("link")
            if link and link not in seen_links:
                seen_links.add(link)
                unique_results.append(result)

        return unique_results[: top_k * len(engines)]


# 全局搜索管理器实例
search_manager = SearchManager()
