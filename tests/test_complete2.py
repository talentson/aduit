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
        print("Complete Function Test")
        print("=" * 60)
        
        page.goto(f"{BASE_URL}/", wait_until="networkidle", timeout=20000)
        
        print("\n1. Testing JS functions...")
        js_switch = page.evaluate("typeof switchTab === 'function'")
        js_analyze = page.evaluate("typeof analyze === 'function'")
        print(f"   switchTab: {js_switch}, analyze: {js_analyze}")
        results.append(("JS Functions", "PASS" if (js_switch and js_analyze) else "FAIL"))
        
        print("\n2. Testing Tab 1: Audit (default)...")
        audit_visible = page.is_visible("#projectName")
        print(f"   projectName visible: {audit_visible}")
        results.append(("Audit Tab", "PASS" if audit_visible else "FAIL"))
        
        print("\n3. Testing input in Audit tab...")
        page.fill("#projectName", "Test Project 123")
        page.fill("#auditTarget", "Test Unit")
        page.fill("#auditPeriod", "2024")
        name_val = page.input_value("#projectName")
        print(f"   Input value: {name_val}")
        results.append(("Input Fill", "PASS" if name_val == "Test Project 123" else "FAIL"))
        
        print("\n4. Testing Tab 2: Generate...")
        page.click(".tab:nth-child(2)")
        page.wait_for_timeout(300)
        gen_visible = page.is_visible("#genProjectName")
        print(f"   genProjectName visible: {gen_visible}")
        results.append(("Generate Tab", "PASS" if gen_visible else "FAIL"))
        
        print("\n5. Testing Tab 3: Knowledge...")
        page.click(".tab:nth-child(3)")
        page.wait_for_timeout(300)
        kb_visible = page.is_visible("#kbSearch")
        print(f"   kbSearch visible: {kb_visible}")
        results.append(("Knowledge Tab", "PASS" if kb_visible else "FAIL"))
        
        print("\n6. Testing Tab 4: Import...")
        page.click(".tab:nth-child(4)")
        page.wait_for_timeout(300)
        folder_visible = page.is_visible("#folderPath")
        print(f"   folderPath visible: {folder_visible}")
        results.append(("Import Tab", "PASS" if folder_visible else "FAIL"))
        
        print("\n7. Testing Tab 5: AI...")
        page.click(".tab:nth-child(5)")
        page.wait_for_timeout(300)
        model_visible = page.is_visible("#modelSelector")
        print(f"   modelSelector visible: {model_visible}")
        results.append(("AI Tab", "PASS" if model_visible else "FAIL"))
        
        print("\n8. Testing Tab 6: Search...")
        page.click(".tab:nth-child(6)")
        page.wait_for_timeout(300)
        search_visible = page.is_visible("#webSearchInput")
        print(f"   webSearchInput visible: {search_visible}")
        results.append(("Search Tab", "PASS" if search_visible else "FAIL"))
        
        print("\n9. Testing file upload zone...")
        page.goto(f"{BASE_URL}/", wait_until="networkidle")
        upload_visible = page.is_visible(".upload-zone")
        print(f"   Upload zone visible: {upload_visible}")
        results.append(("Upload Zone", "PASS" if upload_visible else "FAIL"))
        
        print("\n10. Checking for console errors...")
        errors = []
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.reload()
        page.wait_for_timeout(2000)
        
        if errors:
            print(f"   Errors found: {len(errors)}")
        else:
            print(f"   No errors!")
        results.append(("No Console Errors", "PASS" if not errors else "FAIL"))
        
        page.screenshot(path="test_complete.png", full_page=True)
        browser.close()
    
    print("\n" + "=" * 60)
    print("Test Results Summary")
    print("=" * 60)
    passed = sum(1 for _, s in results if s == "PASS")
    print(f"Passed: {passed}/{len(results)}")
    for name, status in results:
        print(f"  [{status}] {name}")

if __name__ == "__main__":
    test()
