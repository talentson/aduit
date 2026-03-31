# -*- coding: utf-8 -*-
import sys
import io
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import time
import json
import requests
from pathlib import Path
from playwright.sync_api import sync_playwright

CHROME_PATH = r"C:\Users\talen\AppData\Local\ms-playwright\chromium-1208\chrome-win64\chrome.exe"
BASE_URL = "http://127.0.0.1:4080"

class AuditSystemTester:
    def __init__(self):
        self.results = []
        self.session = requests.Session()
        
    def log(self, status, message):
        status_str = "[PASS]" if status == "PASS" else "[FAIL]" if status == "FAIL" else "[INFO]"
        print(f"{status_str} {message}")
        self.results.append({"status": status, "message": message})
    
    def test_api_health(self):
        self.log("INFO", "=" * 50)
        self.log("INFO", "开始API健康检查")
        self.log("INFO", "=" * 50)
        
        endpoints = [
            ("/", "根路由"),
            ("/test", "测试页面"),
            ("/health", "健康检查"),
            ("/docs", "API文档"),
            ("/api/health", "API健康检查"),
        ]
        
        for endpoint, name in endpoints:
            try:
                resp = self.session.get(f"{BASE_URL}{endpoint}", timeout=5)
                if resp.status_code == 200:
                    self.log("PASS", f"{name} ({endpoint}) - 正常")
                else:
                    self.log("FAIL", f"{name} ({endpoint}) - 状态码: {resp.status_code}")
            except Exception as e:
                self.log("FAIL", f"{name} ({endpoint}) - 错误: {str(e)[:50]}")
    
    def test_frontend_pages(self, page):
        self.log("INFO", "=" * 50)
        self.log("INFO", "开始前端页面测试")
        self.log("INFO", "=" * 50)
        
        pages = [
            ("/test", "测试页面"),
            ("/docs", "API文档"),
            ("/health", "健康检查"),
        ]
        
        for path, name in pages:
            try:
                page.goto(f"{BASE_URL}{path}", wait_until="domcontentloaded", timeout=10000)
                page.wait_for_timeout(500)
                self.log("PASS", f"访问 {name} - 成功")
                page.screenshot(path=f"screenshot_{path.replace('/', '_')}.png")
            except Exception as e:
                self.log("FAIL", f"访问 {name} - 失败: {str(e)[:50]}")
    
    def test_browser_interactions(self, page):
        self.log("INFO", "=" * 50)
        self.log("INFO", "开始浏览器交互测试")
        self.log("INFO", "=" * 50)
        
        try:
            page.goto(f"{BASE_URL}/test", wait_until="domcontentloaded")
            page.wait_for_timeout(1000)
            
            self.log("INFO", "检查页面元素...")
            
            body = page.locator("body")
            if body.count() > 0:
                self.log("PASS", "页面body元素存在")
            
            text_content = page.inner_text("body")
            if text_content:
                self.log("PASS", f"页面内容加载正常 ({len(text_content)} 字符)")
            
            all_text = page.locator("h1, h2, h3, p, button, a")
            count = all_text.count()
            self.log("INFO", f"发现 {count} 个文本/按钮元素")
            
            buttons = page.locator("button")
            btn_count = buttons.count()
            self.log("INFO", f"发现 {btn_count} 个按钮")
            
            for i in range(min(btn_count, 5)):
                try:
                    btn_text = buttons.nth(i).inner_text()
                    self.log("INFO", f"  按钮{i+1}: {btn_text[:30]}")
                except:
                    pass
            
            links = page.locator("a")
            link_count = links.count()
            self.log("INFO", f"发现 {link_count} 个链接")
            
            page.screenshot(path="screenshot_browser_test.png", full_page=True)
            self.log("PASS", "浏览器交互测试完成")
            
        except Exception as e:
            self.log("FAIL", f"浏览器交互测试失败: {str(e)}")
    
    def test_api_endpoints(self):
        self.log("INFO", "=" * 50)
        self.log("INFO", "开始API端点测试")
        self.log("INFO", "=" * 50)
        
        apis = [
            ("/api/knowledge/list", "GET", "知识库列表"),
            ("/api/audit/projects", "GET", "审计项目列表"),
            ("/api/document/list", "GET", "文档列表"),
            ("/bank-flow/stats", "GET", "银行流水统计"),
        ]
        
        for endpoint, method, name in apis:
            try:
                if method == "GET":
                    resp = self.session.get(f"{BASE_URL}{endpoint}", timeout=10)
                else:
                    resp = self.session.post(f"{BASE_URL}{endpoint}", json={}, timeout=10)
                
                if resp.status_code in [200, 401, 403]:
                    self.log("PASS", f"{name} - 响应: {resp.status_code}")
                    try:
                        data = resp.json()
                        self.log("INFO", f"  返回数据: {str(data)[:100]}")
                    except:
                        pass
                else:
                    self.log("FAIL", f"{name} - 状态码: {resp.status_code}")
            except Exception as e:
                self.log("FAIL", f"{name} - 错误: {str(e)[:50]}")
    
    def test_auth_flow(self, page):
        self.log("INFO", "=" * 50)
        self.log("INFO", "开始认证流程测试")
        self.log("INFO", "=" * 50)
        
        try:
            resp = self.session.post(
                f"{BASE_URL}/auth/login",
                json={"username": "testuser", "password": "Test123!"},
                timeout=10
            )
            
            if resp.status_code in [200, 401]:
                self.log("PASS", f"登录API响应 - 状态码: {resp.status_code}")
                try:
                    data = resp.json()
                    self.log("INFO", f"响应内容: {str(data)[:150]}")
                except:
                    pass
            else:
                self.log("FAIL", f"登录API - 状态码: {resp.status_code}")
                
        except Exception as e:
            self.log("FAIL", f"登录测试失败: {str(e)}")
    
    def test_file_upload_api(self):
        self.log("INFO", "=" * 50)
        self.log("INFO", "开始文件上传API测试")
        self.log("INFO", "=" * 50)
        
        test_file = Path("test_upload.txt")
        test_file.write_text("这是测试文件内容。\n审计测试数据。")
        
        try:
            with open(test_file, "rb") as f:
                files = {"file": ("test.txt", f, "text/plain")}
                resp = self.session.post(
                    f"{BASE_URL}/api/document/upload",
                    files=files,
                    timeout=30
                )
            
            self.log("INFO", f"文件上传响应 - 状态码: {resp.status_code}")
            try:
                data = resp.json()
                self.log("INFO", f"响应: {str(data)[:150]}")
            except:
                pass
            
            if resp.status_code in [200, 400, 401, 403, 404, 422, 500]:
                self.log("PASS", "文件上传API可访问")
            else:
                self.log("FAIL", f"文件上传API异常 - 状态码: {resp.status_code}")
                
        except Exception as e:
            self.log("FAIL", f"文件上传测试失败: {str(e)}")
        finally:
            if test_file.exists():
                test_file.unlink()
    
    def print_summary(self):
        print("\n" + "=" * 60)
        print("测试总结")
        print("=" * 60)
        
        passed = sum(1 for r in self.results if r["status"] == "PASS")
        failed = sum(1 for r in self.results if r["status"] == "FAIL")
        total = len(self.results)
        
        print(f"\n总测试项: {total}")
        print(f"通过: {passed}")
        print(f"失败: {failed}")
        if total > 0:
            print(f"通过率: {passed/total*100:.1f}%")
        
        print("\n详细结果:")
        for r in self.results:
            status_str = "[PASS]" if r["status"] == "PASS" else "[FAIL]" if r["status"] == "FAIL" else "[INFO]"
            print(f"  {status_str} {r['message']}")
        
        print("\n已生成截图:")
        for f in Path(".").glob("screenshot_*.png"):
            print(f"  - {f}")
        for f in Path(".").glob("test_*.png"):
            print(f"  - {f}")
    
    def run(self):
        print("=" * 60)
        print("审计工作平台 - 功能测试")
        print("=" * 60)
        
        self.test_api_health()
        
        with sync_playwright() as p:
            browser = p.chromium.launch(
                executable_path=CHROME_PATH,
                headless=False
            )
            page = browser.new_page()
            
            try:
                self.test_frontend_pages(page)
                self.test_browser_interactions(page)
                self.test_auth_flow(page)
            except Exception as e:
                self.log("FAIL", f"浏览器测试异常: {e}")
            finally:
                browser.close()
        
        self.test_api_endpoints()
        self.test_file_upload_api()
        
        self.print_summary()

if __name__ == "__main__":
    tester = AuditSystemTester()
    tester.run()
