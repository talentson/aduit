#!/usr/bin/env python3
"""
探索审计署网站结构 + 省级审计厅入口
"""
import asyncio, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
PROJECT_ROOT = Path(__file__).resolve().parent.parent

async def main():
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        print("Playwright not installed. Installing...")
        import subprocess
        subprocess.run([sys.executable, "-m", "pip", "install", "playwright"], check=True)
        subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=True)
        from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        results = {}

        # 1. 审计署官网主页
        print("\n=== 审计署官网 ===")
        try:
            await page.goto("https://www.audit.gov.cn", timeout=15000, wait_until="domcontentloaded")
            title = await page.title()
            print(f"Title: {title}")
            
            # 找导航链接
            nav_links = await page.query_selector_all("nav a, .nav a, header a")
            for link in nav_links[:20]:
                href = await link.get_attribute("href")
                text = await link.inner_text()
                if href and text:
                    print(f"  Nav: [{text.strip()}] -> {href}")
            
            # 找所有链接
            all_links = await page.query_selector_all("a[href]")
            useful_links = []
            for link in all_links[:80]:
                href = await link.get_attribute("href")
                text = await link.inner_text()
                if href and text and len(text.strip()) > 2:
                    if any(k in text for k in ['公告', '审计', '报告', '案例', '移送', '典型', '查处', '整改', '结果']):
                        useful_links.append((text.strip()[:40], href))
            
            print(f"\nUseful links found: {len(useful_links)}")
            for t, u in useful_links[:15]:
                print(f"  [{t}]: {u}")
            
            results['auditgov_main'] = title
        except Exception as e:
            print(f"审计署主页错误: {e}")
            results['auditgov_error'] = str(e)

        # 2. 探几个省级审计厅
        provinces = [
            ("浙江审计厅", "https://sjt.zj.gov.cn"),
            ("广东审计厅", "https://srt.gd.gov.cn"),
            ("江苏审计厅", "https://jssjfbt.jiangsu.gov.cn"),
            ("四川审计厅", "http://ssc.sc.gov.cn"),
            ("湖北审计厅", "http://sjt.hubei.gov.cn"),
        ]
        
        print("\n=== 省级审计厅 ===")
        results['provinces'] = {}
        for name, url in provinces:
            try:
                await page.goto(url, timeout=10000, wait_until="domcontentloaded")
                title = await page.title()
                print(f"  {name}: OK - {title}")
                results['provinces'][name] = title
                
                # 找公告/案例链接
                links = await page.query_selector_all("a[href]")
                useful = []
                for link in links[:50]:
                    href = await link.get_attribute("href")
                    text = await link.inner_text()
                    if href and text and len(text.strip()) > 3:
                        if any(k in text for k in ['公告', '案例', '移送', '典型', '查处', '处罚']):
                            useful.append((text.strip()[:50], href))
                for t, u in useful[:5]:
                    print(f"    [{t}]: {u}")
            except Exception as e:
                print(f"  {name}: error - {e}")

        await browser.close()
        
        # 保存结果
        out = PROJECT_ROOT / "audit_data" / "web_scraping" / f"site_discovery_{__import__('datetime').datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, 'w', encoding='utf-8') as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
        print(f"\n结果已保存: {out}")

if __name__ == "__main__":
    asyncio.run(main())
