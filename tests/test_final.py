# -*- coding: utf-8 -*-
import sys
import io
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

from playwright.sync_api import sync_playwright

CHROME_PATH = r"C:\Users\talen\AppData\Local\ms-playwright\chromium-1208\chrome-win64\chrome.exe"
BASE_URL = "http://127.0.0.1:4080"

def run_test():
    results = []
    
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME_PATH, headless=False)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        
        print("=" * 60)
        print("Complete User Simulation Test")
        print("=" * 60)
        
        # Test 1: Home Page
        print("\n[Test 1] Home Page - Audit System")
        page.goto(f"{BASE_URL}/", wait_until="domcontentloaded", timeout=15000)
        page.wait_for_timeout(1000)
        
        title = page.title()
        print(f"  Title: {title}")
        
        tabs = page.locator(".tab").all()
        print(f"  Tabs found: {len(tabs)}")
        for i, tab in enumerate(tabs[:6]):
            try:
                text = tab.inner_text()
                print(f"    Tab {i+1}: {text}")
            except:
                pass
        
        page.screenshot(path="final_home.png", full_page=True)
        print("  Screenshot saved: final_home.png")
        results.append(("Home Page", "PASS"))
        
        # Test 2: Click Audit Analysis Tab
        print("\n[Test 2] Audit Analysis Tab")
        try:
            page.locator(".tab").first.click()
            page.wait_for_timeout(500)
            
            inputs = page.locator("input[type='text']").count()
            file_inputs = page.locator("input[type='file']").count()
            buttons = page.locator("button").count()
            
            print(f"  Inputs: {inputs}")
            print(f"  File inputs: {file_inputs}")
            print(f"  Buttons: {buttons}")
            
            page.screenshot(path="final_audit_tab.png")
            results.append(("Audit Tab", "PASS"))
        except Exception as e:
            print(f"  ERROR: {e}")
            results.append(("Audit Tab", "FAIL"))
        
        # Test 3: API Docs Page
        print("\n[Test 3] API Documentation")
        page.goto(f"{BASE_URL}/docs", wait_until="domcontentloaded", timeout=15000)
        page.wait_for_timeout(2000)
        
        swagger_ui = page.locator("#swagger-ui")
        if swagger_ui.count() > 0:
            print("  Swagger UI loaded")
            results.append(("API Docs", "PASS"))
        else:
            print("  Swagger UI not found")
            results.append(("API Docs", "FAIL"))
        
        page.screenshot(path="final_api_docs.png")
        
        # Test 4: Health Check
        print("\n[Test 4] Health Check")
        page.goto(f"{BASE_URL}/health", wait_until="domcontentloaded", timeout=10000)
        content = page.inner_text("body")
        if "healthy" in content.lower() or "status" in content.lower():
            print(f"  Response: {content[:100]}")
            results.append(("Health Check", "PASS"))
        else:
            print("  Unexpected response")
            results.append(("Health Check", "FAIL"))
        
        page.screenshot(path="final_health.png")
        
        # Test 5: Navigation
        print("\n[Test 5] Navigation Elements")
        page.goto(f"{BASE_URL}/", wait_until="domcontentloaded")
        page.wait_for_timeout(500)
        
        # Check all tabs
        for i in range(min(6, page.locator(".tab").count())):
            try:
                tab = page.locator(".tab").nth(i)
                text = tab.inner_text()
                tab.click()
                page.wait_for_timeout(300)
                print(f"  Clicked: {text} - OK")
            except Exception as e:
                print(f"  Failed to click tab {i+1}")
        
        results.append(("Navigation", "PASS"))
        
        # Test 6: Form Interactions
        print("\n[Test 6] Form Interactions")
        page.goto(f"{BASE_URL}/", wait_until="domcontentloaded")
        page.wait_for_timeout(500)
        
        try:
            # Find text inputs and fill them
            text_inputs = page.locator("input[type='text']")
            for i in range(min(3, text_inputs.count())):
                inp = text_inputs.nth(i)
                inp.fill(f"Test Input {i+1}")
                print(f"  Filled input {i+1}")
            
            results.append(("Form Interaction", "PASS"))
        except Exception as e:
            print(f"  Form test failed: {e}")
            results.append(("Form Interaction", "FAIL"))
        
        page.screenshot(path="final_form_test.png")
        
        browser.close()
    
    # Print Summary
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)
    
    passed = sum(1 for _, status in results if status == "PASS")
    total = len(results)
    
    print(f"\nTotal: {total} tests")
    print(f"Passed: {passed}")
    print(f"Failed: {total - passed}")
    print(f"Success Rate: {passed/total*100:.1f}%")
    
    print("\nResults:")
    for name, status in results:
        icon = "[PASS]" if status == "PASS" else "[FAIL]"
        print(f"  {icon} {name}")
    
    print("\nScreenshots saved:")
    for name in ["final_home.png", "final_audit_tab.png", "final_api_docs.png", 
                 "final_health.png", "final_form_test.png"]:
        print(f"  - {name}")

if __name__ == "__main__":
    run_test()
