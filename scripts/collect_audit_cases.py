#!/usr/bin/env python3
"""
深入探索审计署网站栏目 + 省级审计厅 + 公开案例公告
"""
import asyncio, json, sys, re
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))
PROJECT_ROOT = Path(__file__).resolve().parent.parent

async def explore_page(page, url, name):
    """Explore a page and return links"""
    results = []
    try:
        await page.goto(url, timeout=15000, wait_until="domcontentloaded")
        title = await page.title()
        
        # Get all article links from list pages
        article_links = await page.query_selector_all("a[href]")
        for link in article_links:
            href = await link.get_attribute("href")
            text = await link.inner_text()
            if href and text and len(text.strip()) > 5:
                # Filter for relevant links
                if any(k in text for k in ['案例', '典型', '移送', '查处', '处罚', '违规', '违法', '公告', '报告', '整改']):
                    # Resolve relative URLs
                    if href.startswith('/'):
                        full_url = f"https://www.audit.gov.cn{href}"
                    elif href.startswith('http'):
                        full_url = href
                    else:
                        continue
                    results.append({
                        'title': text.strip()[:100],
                        'url': full_url,
                        'source_page': name
                    })
        
        return {'name': name, 'url': url, 'title': title, 'articles': len(results)}
    except Exception as e:
        return {'name': name, 'url': url, 'error': str(e)}

async def extract_article(page, url):
    """Extract article content"""
    try:
        await page.goto(url, timeout=15000, wait_until="domcontentloaded")
        title = await page.title()
        
        # Try common content selectors
        content_selectors = ["article", ".article-content", ".content", "#content", ".detail", ".main-text"]
        content = ""
        for sel in content_selectors:
            el = await page.query_selector(sel)
            if el:
                content = await el.inner_text()
                if len(content) > 100:
                    break
        
        if not content:
            body = await page.query_selector("body")
            if body:
                content = await body.inner_text()
        
        return {
            'url': url,
            'title': title,
            'content': content[:5000] if content else "",
            'content_length': len(content) if content else 0
        }
    except Exception as e:
        return {'url': url, 'error': str(e)}

async def main():
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        print("Installing playwright...")
        import subprocess
        subprocess.run([sys.executable, "-m", "pip", "install", "playwright"], check=True)
        subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=True)
        from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
        )
        page = await context.new_page()
        
        all_articles = []
        all_cases = []
        
        # === 审计署栏目探索 ===
        base = "https://www.audit.gov.cn"
        
        # 重点栏目
        columns = [
            ("审计要闻", f"{base}/n4/n19/index.html"),
            ("审计公告", f"{base}/n5/index.html"),
            ("审计涉及公告", f"{base}/n5/n25/index.html"),
            ("审计报告", f"{base}/n5/n26/index.html"),
            ("审计知识", f"{base}/n6/n37/index.html"),
        ]
        
        print("\n=== 审计署栏目探索 ===")
        for name, url in columns:
            r = await explore_page(page, url, name)
            articles = r.get('articles', 0)
            print(f"  {name}: {articles} articles, title={r.get('title','')}")
            # Collect articles
            for art in r.get('articles_list', []) if 'articles_list' in r else []:
                all_articles.append(art)
        
        # === 探审计署报告列表 ===
        print("\n=== 审计署报告列表 ===")
        try:
            await page.goto(f"{base}/n5/index.html", timeout=15000, wait_until="domcontentloaded")
            await page.wait_for_timeout(2000)
            
            # Get all article links
            links = await page.query_selector_all("a[href]")
            article_list = []
            for link in links:
                href = await link.get_attribute("href")
                text = await link.inner_text()
                if href and text and len(text.strip()) > 10:
                    if href.startswith('/') or href.startswith('http'):
                        article_list.append((text.strip()[:80], href))
            
            print(f"  Found {len(article_list)} links")
            for t, u in article_list[:20]:
                print(f"    [{t}]: {u}")
            
            # Extract first few articles
            print("\n=== 提取前3篇审计公告内容 ===")
            for t, u in article_list[:3]:
                if u.startswith('/'):
                    url = base + u
                else:
                    url = u
                art = await extract_article(page, url)
                print(f"\n  [{t}]")
                print(f"  内容长度: {art.get('content_length', 0)}")
                if art.get('content'):
                    print(f"  前200字: {art['content'][:200]}")
                all_cases.append(art)
        except Exception as e:
            print(f"  Error: {e}")
        
        # === 省级审计厅 ===
        print("\n=== 省级审计厅探索 ===")
        provinces = [
            ("浙江审计厅", "https://sjt.zj.gov.cn", "col1265"),
            ("广东审计厅", "https://srt.gd.gov.cn", ""),
            ("江苏审计厅", "https://jssjfbt.jiangsu.gov.cn", ""),
            ("湖北审计厅", "https://sjt.hubei.gov.cn", ""),
            ("四川审计厅", "http://ssc.sc.gov.cn", ""),
        ]
        
        for name, base_url, col in provinces[:3]:
            try:
                await page.goto(base_url, timeout=10000, wait_until="domcontentloaded")
                title = await page.title()
                print(f"  {name}: OK - {title}")
                
                # Find relevant links
                links = await page.query_selector_all("a[href]")
                useful = []
                for link in links:
                    href = await link.get_attribute("href")
                    text = await link.inner_text()
                    if href and text and len(text.strip()) > 5:
                        if any(k in text for k in ['案例', '典型', '移送', '查处', '处罚', '违规', '公告', '审计报告']):
                            if href.startswith('http'):
                                useful.append((text.strip()[:60], href))
                            elif href.startswith('/') or '.' not in href:
                                useful.append((text.strip()[:60], base_url + href if href.startswith('/') else base_url + '/' + href))
                
                print(f"    Useful links: {len(useful)}")
                for t, u in useful[:5]:
                    print(f"      [{t}]: {u}")
                    
            except Exception as e:
                print(f"  {name}: {e}")
        
        await browser.close()
        
        # Save results
        ts = datetime.now().strftime('%Y%m%d_%H%M%S')
        out = PROJECT_ROOT / "audit_data" / "web_scraping" / f"case_discovery_{ts}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, 'w', encoding='utf-8') as f:
            json.dump({
                'timestamp': ts,
                'articles_count': len(all_articles),
                'cases': all_cases
            }, f, ensure_ascii=False, indent=2)
        print(f"\n结果已保存: {out}")

if __name__ == "__main__":
    asyncio.run(main())
