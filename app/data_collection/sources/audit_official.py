"""
审计官方网站数据采集器
该模块实现了对国家审计署及各级审计机关官方网站的定向数据采集
"""

import json
import logging
import re
import time
from datetime import datetime
from typing import Dict, List, Optional, Any

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger("data_collection.audit_official")


class AuditOfficialCollector:
    """审计官方网站数据采集器"""

    def __init__(self):
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
        }
        self.timeout = 30
        self.audit_office_url = "https://www.audit.gov.cn"
        self.backup_audit_office_url = "http://audit.gov.cn"
        self.local_audit_urls = [
            "http://www.bjaudit.gov.cn",  # 北京市审计局
            "http://www.shanghai-audit.gov.cn",  # 上海市审计局
            "http://www.gzaudit.gov.cn",  # 广州市审计局
            "http://www.szaudit.gov.cn",  # 深圳市审计局
            "http://www.cqaudit.gov.cn"  # 重庆市审计局
        ]
        self.proxy_pool = [
            "http://127.0.0.1:8080",
            "http://127.0.0.1:8081",
            "http://127.0.0.1:8082"
        ]
        self.current_proxy_index = 0

    def collect_audit_office_data(self) -> Dict[str, Any]:
        """采集国家审计署数据"""
        logger.info("开始采集国家审计署数据")
        try:
            # 尝试使用主URL
            try:
                # 采集审计公告
                announcement_data = self._collect_audit_announcements()
                
                # 采集审计报告
                report_data = self._collect_audit_reports()
                
                # 合并数据
                all_items = announcement_data + report_data
                
                return {
                    "success": True,
                    "data": {
                        "items": all_items,
                        "source": self.audit_office_url,
                        "collected_at": datetime.now().isoformat()
                    }
                }
            except Exception as e:
                logger.warning(f"使用主URL采集失败: {e}，尝试使用备用URL")
                # 尝试使用备用URL
                try:
                    original_url = self.audit_office_url
                    self.audit_office_url = self.backup_audit_office_url
                    
                    # 采集审计公告
                    announcement_data = self._collect_audit_announcements()
                    
                    # 采集审计报告
                    report_data = self._collect_audit_reports()
                    
                    # 合并数据
                    all_items = announcement_data + report_data
                    
                    # 恢复原始URL
                    self.audit_office_url = original_url
                    
                    return {
                        "success": True,
                        "data": {
                            "items": all_items,
                            "source": self.backup_audit_office_url,
                            "collected_at": datetime.now().isoformat()
                        }
                    }
                except Exception as backup_error:
                    logger.error(f"使用备用URL采集也失败: {backup_error}")
                    # 恢复原始URL
                    self.audit_office_url = original_url
                    raise backup_error
        except Exception as e:
            logger.error(f"采集国家审计署数据失败: {e}")
            return {
                "success": False,
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }

    def collect_local_audit_data(self) -> Dict[str, Any]:
        """采集各级审计机关数据"""
        logger.info("开始采集各级审计机关数据")
        try:
            all_items = []
            
            for url in self.local_audit_urls:
                try:
                    items = self._collect_local_audit_data(url)
                    all_items.extend(items)
                    time.sleep(2)  # 避免请求过快
                except Exception as e:
                    logger.error(f"采集{url}数据失败: {e}")
                    continue
            
            return {
                "success": True,
                "data": {
                    "items": all_items,
                    "source": "各级审计机关",
                    "collected_at": datetime.now().isoformat()
                }
            }
        except Exception as e:
            logger.error(f"采集各级审计机关数据失败: {e}")
            return {
                "success": False,
                "error": str(e)
            }

    def _collect_audit_announcements(self) -> List[Dict[str, Any]]:
        """采集审计公告"""
        # 使用更可能存在的URL格式
        url = f"{self.audit_office_url}"
        response = self._request_with_retry(url)
        soup = BeautifulSoup(response.text, "html.parser")
        
        items = []
        
        # 提取公告列表（适配不同的网站结构）
        for item in soup.find_all(["li", "div"], class_=re.compile(r"news|announcement|list|item")):
            link = item.find("a")
            if link:
                title = link.get_text().strip()
                href = link.get("href")
                if href and title and len(title) > 10:
                    if href.startswith("/"):
                        href = self.audit_office_url + href
                    elif not href.startswith("http"):
                        href = self.audit_office_url + "/" + href
                    
                    # 提取发布日期
                    date_str = ""
                    date_elem = item.find(["span", "div"], class_=re.compile(r"date|time"))
                    if date_elem:
                        date_str = date_elem.get_text().strip()
                    
                    # 采集详情页内容
                    content = self._collect_page_content(href)
                    
                    items.append({
                        "title": title,
                        "url": href,
                        "content": content,
                        "publish_date": date_str,
                        "source": "国家审计署",
                        "type": "announcement"
                    })
        
        return items[:20]  # 限制数量

    def _collect_audit_reports(self) -> List[Dict[str, Any]]:
        """采集审计报告"""
        # 使用更可能存在的URL格式
        url = f"{self.audit_office_url}"
        response = self._request_with_retry(url)
        soup = BeautifulSoup(response.text, "html.parser")
        
        items = []
        
        # 提取报告列表（适配不同的网站结构）
        for item in soup.find_all(["li", "div"], class_=re.compile(r"news|report|list|item")):
            link = item.find("a")
            if link:
                title = link.get_text().strip()
                href = link.get("href")
                if href and title and len(title) > 10:
                    if href.startswith("/"):
                        href = self.audit_office_url + href
                    elif not href.startswith("http"):
                        href = self.audit_office_url + "/" + href
                    
                    # 提取发布日期
                    date_str = ""
                    date_elem = item.find(["span", "div"], class_=re.compile(r"date|time"))
                    if date_elem:
                        date_str = date_elem.get_text().strip()
                    
                    # 采集详情页内容
                    content = self._collect_page_content(href)
                    
                    items.append({
                        "title": title,
                        "url": href,
                        "content": content,
                        "publish_date": date_str,
                        "source": "国家审计署",
                        "type": "report"
                    })
        
        return items[:20]  # 限制数量

    def _collect_local_audit_data(self, url: str) -> List[Dict[str, Any]]:
        """采集地方审计机关数据"""
        response = self._request_with_retry(url)
        soup = BeautifulSoup(response.text, "html.parser")
        
        items = []
        
        # 提取新闻或公告
        for item in soup.find_all(["a", "li"], class_=re.compile(r"news|announcement|report|list")):
            if item.name == "a":
                title = item.get_text().strip()
                href = item.get("href")
                if href and title and len(title) > 10:
                    if href.startswith("/"):
                        href = url + href
                    elif not href.startswith("http"):
                        href = url + "/" + href
                    
                    # 采集详情页内容
                    content = self._collect_page_content(href)
                    
                    items.append({
                        "title": title,
                        "url": href,
                        "content": content,
                        "publish_date": "",
                        "source": url,
                        "type": "local_audit"
                    })
        
        return items[:10]  # 限制数量

    def _collect_page_content(self, url: str) -> str:
        """采集页面内容"""
        try:
            response = self._request_with_retry(url)
            soup = BeautifulSoup(response.text, "html.parser")
            
            # 提取正文内容
            content = ""
            
            # 尝试不同的正文容器
            content_containers = [
                soup.find(class_=re.compile(r"content|article|main|body")),
                soup.find("div", id=re.compile(r"content|article|main")),
                soup.find("article"),
                soup.find("main")
            ]
            
            for container in content_containers:
                if container:
                    for paragraph in container.find_all("p"):
                        content += paragraph.get_text() + "\n"
                    break
            
            # 如果没有找到容器，提取所有段落
            if not content:
                for paragraph in soup.find_all("p"):
                    content += paragraph.get_text() + "\n"
            
            return content.strip()[:5000]  # 限制内容长度
        except Exception as e:
            logger.error(f"采集页面内容失败: {e}")
            return ""

    def _request_with_retry(self, url: str, max_retries: int = 3) -> requests.Response:
        """带重试的HTTP请求"""
        retries = 0
        while retries < max_retries:
            try:
                # 直接请求，不使用代理
                logger.info(f"请求 {url}")
                response = requests.get(url, headers=self.headers, timeout=self.timeout)
                response.raise_for_status()
                logger.info(f"请求成功: {url}, 状态码: {response.status_code}")
                return response
            except Exception as e:
                retries += 1
                logger.warning(f"请求失败，正在重试 ({retries}/{max_retries}): {str(e)}")
                # 指数退避
                backoff_time = 5 * (2 ** (retries - 1))
                logger.info(f"等待 {backoff_time} 秒后重试")
                time.sleep(backoff_time)

        raise Exception(f"请求失败，已达到最大重试次数")
