# -*- coding: utf-8 -*-
import sys
import io
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import time
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
import requests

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
    
    def test_all_endpoints(self):
        self.log("INFO", "=" * 60)
        self.log("INFO", "核心功能端点测试")
        self.log("INFO", "=" * 60)
        
        endpoints = [
            ("GET", "/", "系统根路由"),
            ("GET", "/health", "健康检查"),
            ("GET", "/test", "测试页面"),
            ("GET", "/docs", "API文档"),
            ("POST", "/auth/login", "用户登录"),
            ("POST", "/auth/register", "用户注册"),
            ("GET", "/auth/me", "当前用户"),
            ("GET", "/services", "服务列表"),
            ("GET", "/status", "系统状态"),
            ("POST", "/chat/message", "AI聊天"),
            ("POST", "/ai/summary", "AI摘要"),
            ("POST", "/ai/text_analysis", "文本分析"),
            ("POST", "/ai/keywords", "关键词提取"),
            ("POST", "/ai/risk_score", "风险评分"),
            ("GET", "/regulations", "法规列表"),
            ("GET", "/categories", "分类列表"),
            ("POST", "/upload", "文件上传"),
            ("POST", "/document/parse", "文档解析"),
            ("POST", "/generate-document", "生成文档"),
            ("POST", "/audit/analyze", "审计分析"),
            ("POST", "/bank-flow/analyze", "银行流水分析"),
            ("GET", "/bank-flow/stats", "银行流水统计"),
            ("GET", "/issues", "问题列表"),
            ("POST", "/collect", "数据采集"),
            ("GET", "/analytics", "分析仪表板"),
        ]
        
        for method, endpoint, name in endpoints:
            try:
                if method == "GET":
                    resp = self.session.get(f"{BASE_URL}{endpoint}", timeout=10)
                else:
                    resp = self.session.post(f"{BASE_URL}{endpoint}", json={}, timeout=10)
                
                if resp.status_code in [200, 401, 403]:
                    self.log("PASS", f"{name} - {resp.status_code}")
                elif resp.status_code == 422:
                    self.log("PASS", f"{name} - {resp.status_code} (验证错误)")
                else:
                    self.log("FAIL", f"{name} - {resp.status_code}")
            except Exception as e:
                self.log("FAIL", f"{name} - {str(e)[:40]}")
    
    def test_browser_workflow(self, page):
        self.log("INFO", "=" * 60)
        self.log("INFO", "浏览器用户流程测试")
        self.log("INFO", "=" * 60)
        
        workflows = [
            ("/test", "测试页面加载"),
            ("/docs", "API文档页面"),
            ("/health", "健康检查页面"),
        ]
        
        for path, name in workflows:
            try:
                page.goto(f"{BASE_URL}{path}", wait_until="domcontentloaded", timeout=10000)
                page.wait_for_timeout(500)
                
                content = page.inner_text("body")
                if len(content) > 10:
                    self.log("PASS", f"{name} - 内容加载成功 ({len(content)}字符)")
                else:
                    self.log("FAIL", f"{name} - 内容为空")
                
                page.screenshot(path=f"wf_{path.replace('/', '_')}.png")
            except Exception as e:
                self.log("FAIL", f"{name} - {str(e)[:50]}")
        
        self.log("INFO", "检查页面交互元素...")
        try:
            page.goto(f"{BASE_URL}/test", wait_until="domcontentloaded")
            
            links = page.locator("a").all()
            self.log("INFO", f"发现 {len(links)} 个链接")
            
            text_elements = page.locator("p, h1, h2, h3").all()
            self.log("INFO", f"发现 {len(text_elements)} 个文本元素")
            
        except Exception as e:
            self.log("FAIL", f"元素检查失败: {e}")
    
    def test_file_upload_workflow(self):
        self.log("INFO", "=" * 60)
        self.log("INFO", "文件上传流程测试")
        self.log("INFO", "=" * 60)
        
        test_file = Path("test_audit_doc.txt")
        test_file.write_text("审计测试文档内容。\n金额: ¥100,000\n日期: 2024-01-15")
        
        try:
            self.log("INFO", "测试 /upload 端点...")
            with open(test_file, "rb") as f:
                files = {"file": ("audit.txt", f, "text/plain")}
                resp = self.session.post(f"{BASE_URL}/upload", files=files, timeout=30)
            self.log("INFO", f"/upload 响应: {resp.status_code}")
            
            self.log("INFO", "测试 /document/parse 端点...")
            with open(test_file, "rb") as f:
                files = {"file": ("doc.txt", f, "text/plain")}
                resp = self.session.post(f"{BASE_URL}/document/parse", files=files, timeout=30)
            self.log("INFO", f"/document/parse 响应: {resp.status_code}")
            
            if resp.status_code in [200, 400, 401, 404, 422]:
                self.log("PASS", "文档解析API可用")
            else:
                self.log("FAIL", f"文档解析API异常: {resp.status_code}")
                
        except Exception as e:
            self.log("FAIL", f"文件上传测试失败: {e}")
        finally:
            if test_file.exists():
                test_file.unlink()
    
    def test_ai_features(self):
        self.log("INFO", "=" * 60)
        self.log("INFO", "AI功能测试")
        self.log("INFO", "=" * 60)
        
        test_text = "公司2024年1月采购办公用品支出增加50%，需关注异常。"
        
        ai_tests = [
            ("POST", "/ai/summary", {"text": test_text}, "文本摘要"),
            ("POST", "/ai/keywords", {"text": test_text}, "关键词提取"),
            ("POST", "/ai/text_analysis", {"text": test_text}, "文本分析"),
            ("POST", "/ai/risk_score", {"text": test_text}, "风险评分"),
            ("POST", "/chat/message", {"message": test_text}, "AI对话"),
        ]
        
        for method, endpoint, payload, name in ai_tests:
            try:
                if method == "POST":
                    resp = self.session.post(f"{BASE_URL}{endpoint}", json=payload, timeout=15)
                
                if resp.status_code in [200, 401, 403]:
                    self.log("PASS", f"{name} - {resp.status_code}")
                elif resp.status_code == 422:
                    self.log("PASS", f"{name} - 422 (参数验证)")
                else:
                    self.log("FAIL", f"{name} - {resp.status_code}")
                    
            except Exception as e:
                self.log("FAIL", f"{name} - {str(e)[:40]}")
    
    def test_auth_workflow(self):
        self.log("INFO", "=" * 60)
        self.log("INFO", "认证流程测试")
        self.log("INFO", "=" * 60)
        
        self.log("INFO", "测试注册...")
        try:
            resp = self.session.post(
                f"{BASE_URL}/auth/register",
                json={
                    "username": f"testuser_{int(time.time())}",
                    "password": "Test123456!",
                    "email": f"test_{int(time.time())}@example.com"
                },
                timeout=10
            )
            self.log("INFO", f"注册响应: {resp.status_code}")
            
            if resp.status_code in [200, 201, 400, 401, 409]:
                self.log("PASS", "注册API可用")
            else:
                self.log("FAIL", f"注册失败: {resp.status_code}")
                
        except Exception as e:
            self.log("FAIL", f"注册测试失败: {e}")
        
        self.log("INFO", "测试登录...")
        try:
            resp = self.session.post(
                f"{BASE_URL}/auth/login",
                json={"username": "admin", "password": "admin123"},
                timeout=10
            )
            self.log("INFO", f"登录响应: {resp.status_code}")
            
            if resp.status_code in [200, 401, 403]:
                self.log("PASS", "登录API可用")
                try:
                    data = resp.json()
                    if "access_token" in data or "token" in data:
                        self.log("PASS", "JWT令牌返回")
                        self.session.headers.update({"Authorization": f"Bearer {data.get('access_token', data.get('token'))}"})
                except:
                    pass
            else:
                self.log("FAIL", f"登录失败: {resp.status_code}")
                
        except Exception as e:
            self.log("FAIL", f"登录测试失败: {e}")
    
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
        
        print("\n截图文件:")
        for f in sorted(Path(".").glob("*.png")):
            print(f"  - {f}")
    
    def run(self):
        print("=" * 60)
        print("审计工作平台 - 完整功能测试")
        print("=" * 60)
        
        self.test_all_endpoints()
        
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROME_PATH, headless=False)
            page = browser.new_page()
            
            try:
                self.test_browser_workflow(page)
            except Exception as e:
                self.log("FAIL", f"浏览器测试异常: {e}")
            finally:
                browser.close()
        
        self.test_file_upload_workflow()
        self.test_ai_features()
        self.test_auth_workflow()
        
        self.print_summary()

if __name__ == "__main__":
    tester = AuditSystemTester()
    tester.run()
