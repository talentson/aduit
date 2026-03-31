import sys
import io
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

from playwright.sync_api import sync_playwright

CHROME_PATH = r"C:\Users\talen\AppData\Local\ms-playwright\chromium-1208\chrome-win64\chrome.exe"
BASE_URL = "http://127.0.0.1:4080"

def test_functions():
    results = []
    
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME_PATH, headless=False)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        
        print("=" * 60)
        print("Function Test")
        print("=" * 60)
        
        page.goto(f"{BASE_URL}/", wait_until="networkidle", timeout=20000)
        
        # Check JS loaded
        js_loaded = page.evaluate("typeof switchTab === 'function'")
        print(f"\nJS switchTab loaded: {js_loaded}")
        results.append(("switchTab function", "PASS" if js_loaded else "FAIL"))
        
        js_loaded2 = page.evaluate("typeof analyze === 'function'")
        print(f"JS analyze loaded: {js_loaded2}")
        results.append(("analyze function", "PASS" if js_loaded2 else "FAIL"))
        
        # Test tab switch
        print("\nTesting tab switch...")
        page.click(".tab:nth-child(2)")
        page.wait_for_timeout(500)
        
        tab2_active = page.evaluate("""
            () => {
                const tabs = document.querySelectorAll('.tab');
                const contents = document.querySelectorAll('.tab-content');
                let activeTab = null, activeContent = null;
                for (let t of tabs) if (t.classList.contains('active')) activeTab = t.textContent;
                for (let c of contents) if (c.classList.contains('active')) activeContent = c.id;
                return { tab: activeTab, content: activeContent };
            }
        """)
        print(f"Active tab: {tab2_active}")
        results.append(("Tab switch", "PASS" if tab2_active['content'] == 'generate-tab' else "FAIL"))
        
        # Test input
        print("\nTesting input...")
        page.fill("#projectName", "Test Project")
        value = page.input_value("#projectName")
        print(f"Input value: {value}")
        results.append(("Input fill", "PASS" if value == "Test Project" else "FAIL"))
        
        # Test button click
        print("\nTesting button click...")
        page.click(".tab:nth-child(3)")  # Go to knowledge tab
        page.wait_for_timeout(300)
        
        # Check search input exists
        search_exists = page.is_visible("#kbSearch")
        print(f"Search input visible: {search_exists}")
        results.append(("Search input", "PASS" if search_exists else "FAIL"))
        
        # Test generate tab
        page.click(".tab:nth-child(2)")  # Go to generate tab
        page.wait_for_timeout(300)
        gen_visible = page.is_visible("#genProjectName")
        print(f"Generate form visible: {gen_visible}")
        results.append(("Generate tab", "PASS" if gen_visible else "FAIL"))
        
        # Check for console errors
        errors = []
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        
        page.reload()
        page.wait_for_timeout(2000)
        
        if errors:
            print(f"\nConsole errors: {errors}")
        else:
            print("\nNo console errors")
        
        page.screenshot(path="test_functions.png", full_page=True)
        browser.close()
    
    print("\n" + "=" * 60)
    print("Results")
    print("=" * 60)
    for name, status in results:
        print(f"[{status}] {name}")

if __name__ == "__main__":
    test_functions()
