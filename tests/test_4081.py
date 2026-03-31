import sys
import io
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

from playwright.sync_api import sync_playwright

CHROME_PATH = r"C:\Users\talen\AppData\Local\ms-playwright\chromium-1208\chrome-win64\chrome.exe"
BASE_URL = "http://127.0.0.1:4081"

def test():
    results = []
    
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME_PATH, headless=False)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        
        print("=" * 60)
        print("Function Test on Port 4081")
        print("=" * 60)
        
        page.goto(f"{BASE_URL}/", wait_until="networkidle", timeout=20000)
        
        js_loaded = page.evaluate("typeof switchTab === 'function'")
        print(f"\nJS switchTab loaded: {js_loaded}")
        results.append(("switchTab function", "PASS" if js_loaded else "FAIL"))
        
        print("\nTesting tab switch...")
        page.click(".tab:nth-child(2)")
        page.wait_for_timeout(500)
        
        tab_active = page.evaluate("document.querySelector('.tab.active')?.textContent")
        content_active = page.evaluate("document.querySelector('.tab-content.active')?.id")
        print(f"Active tab: {tab_active}, Content: {content_active}")
        results.append(("Tab switch", "PASS" if content_active == 'generate-tab' else "FAIL"))
        
        print("\nTesting input...")
        page.fill("#projectName", "Test Project")
        value = page.input_value("#projectName")
        print(f"Input value: {value}")
        results.append(("Input fill", "PASS" if value == "Test Project" else "FAIL"))
        
        errors = []
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.reload()
        page.wait_for_timeout(2000)
        
        if errors:
            print(f"\nConsole errors: {len(errors)}")
        else:
            print("\nNo console errors!")
        
        page.screenshot(path="test_4081.png", full_page=True)
        browser.close()
    
    print("\n" + "=" * 60)
    print("Results")
    print("=" * 60)
    for name, status in results:
        print(f"[{status}] {name}")

if __name__ == "__main__":
    test()
