# -*- coding: utf-8 -*-
import sys
import io
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

from playwright.sync_api import sync_playwright

CHROME_PATH = r"C:\Users\talen\AppData\Local\ms-playwright\chromium-1208\chrome-win64\chrome.exe"
BASE_URL = "http://127.0.0.1:4080"

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=CHROME_PATH, headless=False)
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    
    print("=" * 60)
    print("Browser User Simulation Test")
    print("=" * 60)
    
    pages_to_test = [
        ("/", "Home Page"),
        ("/test", "Test Page"),
        ("/docs", "API Documentation"),
        ("/health", "Health Check"),
    ]
    
    for path, name in pages_to_test:
        print(f"\nTesting: {name}")
        try:
            page.goto(f"{BASE_URL}{path}", wait_until="domcontentloaded", timeout=15000)
            page.wait_for_timeout(500)
            
            content = page.inner_text("body")
            print(f"  Content loaded: {len(content)} chars")
            
            links = page.locator("a").count()
            texts = page.locator("h1, h2, h3, p").count()
            print(f"  Elements: {links} links, {texts} text elements")
            
            page.screenshot(path=f"browser_{path.replace('/', '_')}.png")
            print(f"  Screenshot saved")
            
        except Exception as e:
            print(f"  ERROR: {str(e)[:50]}")
    
    print("\n" + "=" * 60)
    print("Test Complete - Screenshots saved")
    print("=" * 60)
    
    browser.close()
