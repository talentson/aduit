#!/usr/bin/env python3
"""
从浙江/湖北/四川等省级审计厅采集真实案例
"""
import asyncio, json, sys, re
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))
PROJECT_ROOT = Path(__file__).resolve().parent.parent

async def fetch_article(page, url):
    """提取文章内容"""
    try:
        await page.goto(url, timeout=20000, wait_until="domcontentloaded")
        title_el = await page.query_selector("h1, .title, [class*=title], article h1")
        title = await title_el.inner_text() if title_el else await page.title()
        
        # Try multiple selectors for content
        content_selectors = [
            ".article-content", ".article", ".content", ".detail", 
            "#content", ".main-text", "article", ".text", ".news-content"
        ]
        content = ""
        for sel in content_selectors:
            el = await page.query_selector(sel)
            if el:
                ct = await el.inner_text()
                if len(ct) > 200:
                    content = ct
                    break
        
        if not content:
            body = await page.query_selector("body")
            if body:
                content = await body.inner_text()
        
        # Clean up
        content = re.sub(r'\s+', ' ', content).strip()
        
        return {'url': url, 'title': title.strip()[:200], 'content': content[:8000]}
    except Exception as e:
        return {'url': url, 'error': str(e)}

async def explore_and_collect(page, base_url, name, patterns):
    """探索省级审计厅并采集案例"""
    results = {'name': name, 'cases': [], 'total_found': 0}
    
    try:
        await page.goto(base_url, timeout=15000, wait_until="domcontentloaded")
        await page.wait_for_timeout(2000)
        
        # Get all links
        links = await page.query_selector_all("a[href]")
        article_urls = []
        
        for link in links:
            href = await link.get_attribute("href")
            text = await link.inner_text()
            if not href or not text or len(text.strip()) < 10:
                continue
            
            # Resolve URL
            if href.startswith('http'):
                url = href
            elif href.startswith('//'):
                url = 'https:' + href
            elif href.startswith('/'):
                url = base_url.rstrip('/') + href
            else:
                url = base_url.rstrip('/') + '/' + href
            
            # Filter for case-related links
            if any(re.search(p, text) for p in patterns):
                article_urls.append((text.strip()[:100], url))
        
        print(f"  {name}: found {len(article_urls)} relevant links")
        results['total_found'] = len(article_urls)
        
        # Extract first 5 articles
        for i, (text, url) in enumerate(article_urls[:5]):
            print(f"    [{i+1}] {text[:60]}")
            art = await fetch_article(page, url)
            if art.get('content') and len(art.get('content','')) > 200:
                results['cases'].append(art)
                print(f"       OK: {len(art.get('content',''))} chars")
            else:
                print(f"       SKIP/ERR: {art.get('error', 'no content')}")
        
        # Also try to find list pages (栏目页)
        for pattern in ['案例', '典型案例', '移送', '查处']:
            list_links = await page.query_selector_all(f"a[href*='{pattern}'], a[href*='gonggao'], a[href*='zhengce'], a[href*='chuli']")
            for link in list_links[:3]:
                href = await link.get_attribute("href")
                text = await link.inner_text()
                if href:
                    if href.startswith('/'):
                        list_url = base_url.rstrip('/') + href
                    elif href.startswith('http'):
                        list_url = href
                    else:
                        continue
                    print(f"    栏目页: [{text.strip()[:40]}]: {list_url}")
                    # Try to get article links from list page
                    try:
                        await page.goto(list_url, timeout=10000, wait_until="domcontentloaded")
                        await page.wait_for_timeout(1000)
                        sub_links = await page.query_selector_all("a[href]")
                        for sl in sub_links[:20]:
                            shref = await sl.get_attribute("href")
                            stext = await sl.inner_text()
                            if shref and stext and len(stext.strip()) > 10:
                                if shref.startswith('http'):
                                    art = await fetch_article(page, shref)
                                    if art.get('content') and len(art.get('content','')) > 300:
                                        results['cases'].append(art)
                                        print(f"      案例+1: {stext.strip()[:50]}")
                                        break
                    except:
                        pass
                    break
        
    except Exception as e:
        print(f"  {name} error: {e}")
        results['error'] = str(e)
    
    return results

async def main():
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        import subprocess
        subprocess.run([sys.executable, "-m", "pip", "install", "playwright"], check=True)
        subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=True)
        from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        )
        page = await context.new_page()
        
        # 省级审计厅配置
        provinces = [
            ("浙江审计厅", "https://sjt.zj.gov.cn", ['案例', '典型', '移送', '处罚', '查处', '违规', '违法']),
            ("湖北审计厅", "https://sjt.hubei.gov.cn", ['案例', '典型', '移送', '处罚', '查处', '违规']),
            ("四川审计厅", "http://ssc.sc.gov.cn", ['案例', '典型', '移送', '处罚', '查处', '违规']),
            ("山东审计厅", "http://sdtj.shandong.gov.cn", ['案例', '典型', '移送', '处罚', '查处']),
            ("河南审计厅", "http://www.henan.gov.cn/ztzl/sjt", ['案例', '典型', '移送', '处罚', '查处']),
        ]
        
        all_results = []
        
        for name, url, patterns in provinces:
            print(f"\n{'='*50}")
            print(f"探索: {name} ({url})")
            print('='*50)
            
            r = await explore_and_collect(page, url, name, patterns)
            all_results.append(r)
            await asyncio.sleep(1)
        
        await browser.close()
        
        # Save results
        ts = datetime.now().strftime('%Y%m%d_%H%M%S')
        out = PROJECT_ROOT / "audit_data" / "web_scraping" / f"provincial_cases_{ts}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        
        with open(out, 'w', encoding='utf-8') as f:
            json.dump({
                'timestamp': ts,
                'results': all_results
            }, f, ensure_ascii=False, indent=2)
        
        # Print summary
        total_cases = sum(len(r.get('cases', [])) for r in all_results)
        print(f"\n\n采集完成！共获取 {total_cases} 个案例")
        for r in all_results:
            print(f"  {r['name']}: {len(r.get('cases', []))} cases, {r.get('total_found', 0)} links")
        print(f"结果: {out}")

if __name__ == "__main__":
    asyncio.run(main())
