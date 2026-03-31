#!/usr/bin/env python3
"""
审计网站爬虫脚本
使用 Playwright 进行浏览器自动化爬取
"""

import asyncio
import json
import os
import sys
from datetime import datetime
from pathlib import Path

# 添加项目根目录到路径
PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))


class AuditSiteScraper:
    """审计网站爬虫"""
    
    def __init__(self, data_dir="audit_data/web_scraping"):
        self.data_dir = data_dir
        self.browser = None
        self.context = None
        self._ensure_data_dir()
    
    def _ensure_data_dir(self):
        Path(self.data_dir).mkdir(parents=True, exist_ok=True)
    
    async def init_browser(self):
        """初始化浏览器"""
        try:
            from playwright.async_api import async_playwright
            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch(headless=True)
            self.context = await self.browser.new_context()
            print("浏览器初始化成功")
            return True
        except ImportError:
            print("Playwright 未安装，请运行: pip install playwright && playwright install chromium")
            return False
        except Exception as e:
            print(f"浏览器初始化失败: {e}")
            return False
    
    async def close(self):
        """关闭浏览器"""
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()
    
    async def scrape_page(self, url, selectors=None):
        """爬取单个页面"""
        if not self.browser:
            await self.init_browser()
        
        page = await self.context.new_page()
        results = {
            "url": url,
            "timestamp": datetime.now().isoformat(),
            "title": "",
            "content": [],
            "links": [],
            "error": None
        }
        
        try:
            print(f"正在访问: {url}")
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            
            # 获取标题
            results["title"] = await page.title()
            
            # 提取文本内容
            if selectors and selectors.get("content"):
                content_elements = await page.query_selector_all(selectors["content"])
                for elem in content_elements[:20]:  # 限制数量
                    text = await elem.inner_text()
                    if text and len(text) > 20:
                        results["content"].append(text.strip())
            else:
                # 默认提取
                body = await page.query_selector("body")
                if body:
                    text = await body.inner_text()
                    results["content"] = [text.strip()[:5000]]  # 限制长度
            
            # 提取链接
            links = await page.query_selector_all("a[href]")
            for link in links[:50]:
                href = await link.get_attribute("href")
                text = await link.inner_text()
                if href and (href.startswith("http") or href.startswith("/")):
                    results["links"].append({
                        "url": href,
                        "text": text.strip()[:100]
                    })
            
            print(f"成功爬取: {results['title']}")
            
        except Exception as e:
            results["error"] = str(e)
            print(f"爬取失败: {e}")
        
        finally:
            await page.close()
        
        return results
    
    async def scrape_targets(self, targets):
        """批量爬取目标"""
        all_results = []
        
        for target in targets:
            print(f"\n{'='*50}")
            print(f"爬取目标: {target['name']} - {target['url']}")
            print('='*50)
            
            result = await self.scrape_page(
                target["url"],
                target.get("selectors")
            )
            
            result["target_name"] = target["name"]
            result["target_category"] = target.get("category", "unknown")
            
            all_results.append(result)
            
            # 保存结果
            self.save_result(target, result)
            
            # 避免请求过快
            await asyncio.sleep(2)
        
        return all_results
    
    def save_result(self, target, result):
        """保存结果到文件"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{self._sanitize_filename(target['name'])}_{timestamp}.json"
        filepath = os.path.join(self.data_dir, filename)
        
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump({
                "target": target,
                "result": result
            }, f, ensure_ascii=False, indent=2)
        
        print(f"已保存: {filepath}")
    
    def _sanitize_filename(self, name):
        """清理文件名"""
        import re
        return re.sub(r'[^\w\u4e00-\u9fff]', '_', name)[:50]


async def main():
    """主函数"""
    scraper = AuditSiteScraper()
    
    # 测试目标
    test_targets = [
        {
            "name": "审计署官网",
            "url": "https://www.audit.gov.cn",
            "category": "national",
            "selectors": {"content": "article, .content, div"}
        }
    ]
    
    try:
        initialized = await scraper.init_browser()
        if not initialized:
            print("浏览器初始化失败，退出")
            return
        
        results = await scraper.scrape_targets(test_targets)
        
        print(f"\n爬取完成，共 {len(results)} 个目标")
        
    finally:
        await scraper.close()


if __name__ == "__main__":
    asyncio.run(main())
