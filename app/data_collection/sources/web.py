import json
from app.core.logger import logger
import re
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

import requests
from bs4 import BeautifulSoup

# logger migrated to app.core.logger
class WebDataCollector:
    """网络数据采集器"""

    def __init__(self):
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
        }
        self.timeout = 30

    def collect(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """采集网络数据"""
        try:
            url = config.get("url")
            data_type = config.get("data_type", "general")
            max_retries = config.get("max_retries", 3)

            if not url:
                raise ValueError("缺少url参数")

            logger.info(f"开始采集网络数据: {url}")
            start_time = datetime.now()

            # 根据数据类型执行不同的采集逻辑
            if data_type == "public_resource":
                data = self._collect_public_resource(url, config)
            elif data_type == "credit_info":
                data = self._collect_credit_info(url, config)
            elif data_type == "government":
                data = self._collect_government_data(url, config)
            else:
                data = self._collect_general_data(url, config)

            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()

            logger.info(f"网络数据采集完成，耗时: {duration:.2f}秒")

            return {
                "success": True,
                "url": url,
                "data_type": data_type,
                "data": data,
                "duration": duration,
                "timestamp": end_time.isoformat(),
            }

        except Exception as e:
            logger.error(f"网络数据采集失败: {str(e)}")
            return {"success": False, "error": str(e), "timestamp": datetime.now().isoformat()}

    def _collect_general_data(self, url: str, config: Dict[str, Any]) -> Dict[str, Any]:
        """采集通用网页数据"""
        response = self._request_with_retry(url)
        soup = BeautifulSoup(response.text, "html.parser")

        # 提取标题
        title = soup.title.string if soup.title else ""

        # 提取正文
        content = ""
        for paragraph in soup.find_all("p"):
            content += paragraph.get_text() + "\n"

        # 提取链接
        links = []
        for link in soup.find_all("a", href=True):
            links.append({"text": link.get_text(), "href": link["href"]})

        return {"title": title, "content": content.strip(), "links": links[:50]}  # 限制链接数量

    def _collect_public_resource(self, url: str, config: Dict[str, Any]) -> Dict[str, Any]:
        """采集公共资源交易数据"""
        response = self._request_with_retry(url)
        soup = BeautifulSoup(response.text, "html.parser")

        # 提取项目信息
        projects = []

        # 这里根据具体网站结构定制提取逻辑
        # 示例：提取列表项
        for item in soup.find_all(class_=re.compile(r"project|item|list")):
            title = item.find("a")
            if title:
                projects.append({"title": title.get_text().strip(), "url": title.get("href")})

        return {"projects": projects[:20], "source": url}  # 限制项目数量

    def _collect_credit_info(self, url: str, config: Dict[str, Any]) -> Dict[str, Any]:
        """采集信用信息"""
        response = self._request_with_retry(url)
        soup = BeautifulSoup(response.text, "html.parser")

        # 提取信用信息
        credit_info = {"company_name": "", "credit_code": "", "status": "", "abnormal_records": []}

        # 这里根据具体网站结构定制提取逻辑

        return credit_info

    def _collect_government_data(self, url: str, config: Dict[str, Any]) -> Dict[str, Any]:
        """采集政府公开数据"""
        response = self._request_with_retry(url)
        soup = BeautifulSoup(response.text, "html.parser")

        # 提取政策文件
        policies = []

        # 这里根据具体网站结构定制提取逻辑
        for item in soup.find_all(class_=re.compile(r"policy|document|file")):
            title = item.find("a")
            if title:
                policies.append({"title": title.get_text().strip(), "url": title.get("href")})

        return {"policies": policies[:20], "source": url}  # 限制政策数量

    def _request_with_retry(self, url: str, max_retries: int = 3) -> requests.Response:
        """带重试的HTTP请求"""
        retries = 0
        while retries < max_retries:
            try:
                response = requests.get(url, headers=self.headers, timeout=self.timeout)
                response.raise_for_status()
                return response
            except Exception as e:
                retries += 1
                logger.warning(f"请求失败，正在重试 ({retries}/{max_retries}): {str(e)}")
                time.sleep(2**retries)  # 指数退避

        raise Exception(f"请求失败，已达到最大重试次数")

    def batch_collect(self, urls: List[str], data_type: str = "general") -> Dict[str, Any]:
        """批量采集网络数据"""
        results = []
        errors = []

        for url in urls:
            try:
                result = self.collect({"url": url, "data_type": data_type})
                if result["success"]:
                    results.append(result)
                else:
                    errors.append({"url": url, "error": result["error"]})
            except Exception as e:
                errors.append({"url": url, "error": str(e)})

            # 避免请求过快
            time.sleep(1)

        return {
            "results": results,
            "errors": errors,
            "total": len(urls),
            "success_count": len(results),
            "error_count": len(errors),
        }

    def search_public_data(self, keyword: str, site: str = "all") -> Dict[str, Any]:
        """搜索公开数据"""
        # 这里可以集成搜索引擎API
        # 示例：使用百度搜索
        search_url = f"https://www.baidu.com/s?wd={keyword}"
        response = self._request_with_retry(search_url)
        soup = BeautifulSoup(response.text, "html.parser")

        results = []
        for item in soup.find_all(class_="result"):
            title = item.find("h3")
            if title:
                link = title.find("a")
                if link:
                    results.append({"title": title.get_text().strip(), "url": link.get("href")})

        return {"keyword": keyword, "results": results[:10], "source": "baidu"}  # 限制结果数量
