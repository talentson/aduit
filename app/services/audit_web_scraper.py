"""
审计网站爬虫服务
基于Page-Agent理念的AI驱动网页自动化爬虫
用于抓取国家各级审计机关官方网站和审计相关自媒体内容
"""

import asyncio
import hashlib
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.logger import logger


class AuditTarget:
    """审计目标定义"""
    
    def __init__(
        self,
        name: str,
        url: str,
        target_type: str,
        category: str,
        description: str = "",
        selectors: Optional[Dict[str, str]] = None
    ):
        self.name = name
        self.url = url
        self.target_type = target_type  # website, wechat, social_media
        self.category = category  # national, provincial, municipal, media
        self.description = description
        self.selectors = selectors or {}
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "url": self.url,
            "target_type": self.target_type,
            "category": self.category,
            "description": self.description,
            "selectors": self.selectors
        }


class AuditWebScraper:
    """审计网站爬虫 - AI驱动的网页自动化工具"""
    
    # 预设的审计机关目标列表
    DEFAULT_TARGETS = [
        # 国家级审计机关
        AuditTarget(
            name="审计署官网",
            url="https://www.audit.gov.cn",
            target_type="website",
            category="national",
            description="中华人民共和国审计署官方网站",
            selectors={
                "news": "div.news-list a",
                "title": "h1, h2, h3",
                "content": "div.content, article, .text"
            }
        ),
        AuditTarget(
            name="审计署公告",
            url="https://www.audit.gov.cn/gsgg/",
            target_type="website",
            category="national",
            description="审计署公告公示"
        ),
        AuditTarget(
            name="审计结果公告",
            url="https://www.audit.gov.cn/xyjgcgg/",
            target_type="website",
            category="national",
            description="审计结果公告"
        ),
        
        # 省级审计机关
        AuditTarget(
            name="北京市审计局",
            url="http://sjw.beijing.gov.cn",
            target_type="website",
            category="provincial",
            description="北京市审计局"
        ),
        AuditTarget(
            name="上海市审计局",
            url="http://sjj.sh.gov.cn",
            target_type="website",
            category="provincial",
            description="上海市审计局"
        ),
        AuditTarget(
            name="广东省审计厅",
            url="http://gdsjt.gov.cn",
            target_type="website",
            category="provincial",
            description="广东省审计厅"
        ),
        AuditTarget(
            name="浙江省审计厅",
            url="http://www.zjsjt.gov.cn",
            target_type="website",
            category="provincial",
            description="浙江省审计厅"
        ),
        AuditTarget(
            name="江苏省审计厅",
            url="http://www.jssjt.gov.cn",
            target_type="website",
            category="provincial",
            description="江苏省审计厅"
        ),
        AuditTarget(
            name="山东省审计厅",
            url="http://sdt.shandong.gov.cn",
            target_type="website",
            category="provincial",
            description="山东省审计厅"
        ),
        AuditTarget(
            name="湖北省审计厅",
            url="http://sjt.hubei.gov.cn",
            target_type="website",
            category="provincial",
            description="湖北省审计厅"
        ),
        AuditTarget(
            name="四川省审计厅",
            url="http://sct.sc.gov.cn",
            target_type="website",
            category="provincial",
            description="四川省审计厅"
        ),
        
        # 审计相关媒体
        AuditTarget(
            name="中国审计报",
            url="http://www.auditing.com.cn",
            target_type="website",
            category="media",
            description="中国审计报社官方网站"
        ),
        AuditTarget(
            name="审计研究",
            url="http://www.auditingresearch.com",
            target_type="website",
            category="media",
            description="审计研究学术期刊"
        ),
        
        # 微信公众号（通过搜狗微信搜索）
        AuditTarget(
            name="审计署",
            url="https://weixin.sogou.com/weixin?query=审计署&type=1",
            target_type="wechat",
            category="media",
            description="审计署官方微信公众号"
        ),
        AuditTarget(
            name="审计观察",
            url="https://weixin.sogou.com/weixin?query=审计观察&type=1",
            target_type="wechat",
            category="media",
            description="审计观察公众号"
        ),
        AuditTarget(
            name="内部审计",
            url="https://weixin.sogou.com/weixin?query=内部审计&type=1",
            target_type="wechat",
            category="media",
            description="内部审计公众号"
        ),
        
        # 微博
        AuditTarget(
            name="审计署微博",
            url="https://weibo.com/auditgov",
            target_type="social_media",
            category="national",
            description="审计署官方微博"
        ),
    ]
    
    def __init__(self, data_dir: str = None):
        self.data_dir = data_dir or "audit_data/web_scraping"
        self.targets = self.DEFAULT_TARGETS.copy()
        self._ensure_data_dir()
    
    def _ensure_data_dir(self):
        """确保数据目录存在"""
        Path(self.data_dir).mkdir(parents=True, exist_ok=True)
    
    def add_target(self, target: AuditTarget):
        """添加爬取目标"""
        self.targets.append(target)
        logger.info(f"添加爬取目标: {target.name} - {target.url}")
    
    def get_targets(
        self,
        target_type: str = None,
        category: str = None
    ) -> List[AuditTarget]:
        """获取目标列表"""
        targets = self.targets
        
        if target_type:
            targets = [t for t in targets if t.target_type == target_type]
        
        if category:
            targets = [t for t in targets if t.category == category]
        
        return targets
    
    def save_scraped_data(
        self,
        target: AuditTarget,
        data: List[Dict[str, Any]]
    ) -> str:
        """保存爬取的数据"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{self._sanitize_filename(target.name)}_{timestamp}.json"
        filepath = os.path.join(self.data_dir, filename)
        
        result = {
            "target": target.to_dict(),
            "scraped_at": datetime.now().isoformat(),
            "item_count": len(data),
            "items": data
        }
        
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        
        logger.info(f"保存爬取数据: {filepath}, 条目数: {len(data)}")
        return filepath
    
    def _sanitize_filename(self, name: str) -> str:
        """清理文件名"""
        return re.sub(r'[^\w\u4e00-\u9fff]', '_', name)[:50]
    
    def get_scraped_files(self) -> List[Dict[str, Any]]:
        """获取已爬取的文件列表"""
        files = []
        for f in Path(self.data_dir).glob("*.json"):
            stat = f.stat()
            files.append({
                "filename": f.name,
                "size": stat.st_size,
                "modified": datetime.fromtimestamp(stat.st_mtime).isoformat()
            })
        return sorted(files, key=lambda x: x["modified"], reverse=True)


# 全局爬虫实例
web_scraper = AuditWebScraper()
