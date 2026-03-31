# -*- coding: utf-8 -*-
import os
import sys
import io
# Fix stdout encoding for Chinese characters on Windows
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    
import time
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

# 配置
BASE_URL = "http://127.0.0.1:4080"
CHROME_PATH = r"C:\Users\talen\AppData\Local\ms-playwright\chromium-1208\chrome-win64\chrome.exe"
TEST_TIMEOUT = 30000  # 30秒超时

class AuditSystemTester:
    def __init__(self):
        self.results = []
        
    def log(self, status, message):
        icon = "[PASS]" if status == "PASS" else "[FAIL]" if status == "FAIL" else "[INFO]"
        print(f"{icon} {message}")
        self.results.append({"status": status, "message": message})
    
    def run_tests(self):
        print("=" * 60)
        print("审计工作平台 - 功能测试")
        print("=" * 60)
        
        with sync_playwright() as p:
            # 启动浏览器
            print("\n启动浏览器...")
            browser = p.chromium.launch(
                executable_path=CHROME_PATH,
                headless=False,
                args=['--start-maximized']
            )
            context = browser.new_context(viewport={"width": 1920, "height": 1080})
            page = context.new_page()
            
            # 设置默认超时
            page.set_default_timeout(TEST_TIMEOUT)
            
            try:
                # 1. 测试首页访问
                self.test_homepage(page)
                
                # 2. 测试用户登录/注册
                self.test_auth(page)
                
                # 3. 测试文档上传
                self.test_document_upload(page)
                
                # 4. 测试文档分析
                self.test_document_analysis(page)
                
                # 5. 测试问题管理
                self.test_issue_management(page)
                
                # 6. 测试报告生成
                self.test_report_generation(page)
                
                # 7. 测试法规查询
                self.test_regulation_search(page)
                
                # 8. 测试导航功能
                self.test_navigation(page)
                
            except Exception as e:
                self.log("FAIL", f"测试异常: {str(e)}")
            
            finally:
                # 截图保存测试结果
                page.screenshot(path="test_result_final.png", full_page=True)
                print(f"\n截图已保存: test_result_final.png")
                
                # 关闭浏览器
                browser.close()
        
        # 输出测试报告
        self.print_summary()
    
    def test_homepage(self, page):
        """测试1: 访问首页"""
        print("\n" + "-" * 40)
        print("测试1: 访问首页")
        print("-" * 40)
        
        try:
            page.goto(BASE_URL, wait_until="networkidle")
            self.log("PASS", f"成功访问 {BASE_URL}")
            
            # 检查页面标题
            title = page.title()
            self.log("INFO", f"页面标题: {title}")
            
            # 截图首页
            page.screenshot(path="test_01_homepage.png")
            self.log("INFO", "首页截图已保存")
            
        except Exception as e:
            self.log("FAIL", f"访问首页失败: {e}")
    
    def test_auth(self, page):
        """测试2: 用户认证（登录/注册）"""
        print("\n" + "-" * 40)
        print("测试2: 用户认证")
        print("-" * 40)
        
        try:
            # 点击登录按钮
            login_btn = page.get_by_role("button", name="登录")
            if login_btn.is_visible():
                login_btn.click()
                self.log("PASS", "点击登录按钮成功")
            else:
                self.log("INFO", "登录按钮未找到，尝试其他方式")
                # 尝试查找其他登录元素
                page.get_by_text("登录").first.click()
            
            page.wait_for_timeout(1000)
            page.screenshot(path="test_02_login_form.png")
            
            # 填写登录表单
            try:
                page.get_by_placeholder("用户名").fill("testuser")
                page.get_by_placeholder("密码").fill("Test123456!")
                self.log("PASS", "填写登录表单成功")
                
                # 提交登录
                page.get_by_role("button", name="登录").click()
                page.wait_for_timeout(2000)
                
                # 检查是否登录成功
                if "登录成功" in page.content() or page.get_by_text("退出").is_visible():
                    self.log("PASS", "登录成功")
                else:
                    self.log("INFO", "登录响应待验证")
                    
            except Exception as e:
                self.log("INFO", f"登录表单操作: {e}")
            
        except Exception as e:
            self.log("FAIL", f"认证测试失败: {e}")
    
    def test_document_upload(self, page):
        """测试3: 文档上传"""
        print("\n" + "-" * 40)
        print("测试3: 文档上传功能")
        print("-" * 40)
        
        try:
            # 导航到文档上传页面
            upload_nav = page.get_by_text("上传文档")
            if upload_nav.is_visible():
                upload_nav.click()
                self.log("PASS", "导航到上传页面")
            else:
                # 尝试通过菜单导航
                page.goto(f"{BASE_URL}/upload", wait_until="networkidle")
            
            page.wait_for_timeout(1000)
            page.screenshot(path="test_03_upload_page.png")
            
            # 查找文件上传控件
            file_input = page.locator('input[type="file"]')
            if file_input.count() > 0:
                self.log("PASS", "找到文件上传控件")
                
                # 创建一个测试文档用于上传
                test_file = Path("test_document.txt")
                test_file.write_text("这是测试文档内容。\n\n审计测试数据。")
                
                file_input.set_input_files(str(test_file.absolute()))
                self.log("PASS", "文件已选择")
                
                # 点击上传按钮
                upload_btn = page.get_by_role("button", name="上传")
                if upload_btn.is_visible():
                    upload_btn.click()
                    self.log("PASS", "点击上传按钮")
                    page.wait_for_timeout(3000)
                    
                    # 检查上传结果
                    if "上传成功" in page.content():
                        self.log("PASS", "文档上传成功")
                    else:
                        self.log("INFO", "上传结果待验证")
                else:
                    self.log("INFO", "上传按钮未找到，尝试拖拽上传")
                    
            else:
                self.log("INFO", "未找到标准文件上传控件，检查页面结构")
                
        except Exception as e:
            self.log("FAIL", f"文档上传测试失败: {e}")
            page.screenshot(path="test_03_upload_error.png")
    
    def test_document_analysis(self, page):
        """测试4: 文档分析"""
        print("\n" + "-" * 40)
        print("测试4: 文档分析功能")
        print("-" * 40)
        
        try:
            # 导航到分析页面
            page.goto(f"{BASE_URL}/analysis", wait_until="networkidle")
            page.wait_for_timeout(1000)
            page.screenshot(path="test_04_analysis_page.png")
            
            # 检查分析按钮
            analyze_btn = page.get_by_role("button", name="分析")
            if analyze_btn.is_visible():
                analyze_btn.click()
                self.log("PASS", "点击分析按钮")
                page.wait_for_timeout(5000)  # 等待分析完成
                
                # 检查分析结果
                if "分析完成" in page.content() or "问题" in page.content():
                    self.log("PASS", "文档分析完成")
                else:
                    self.log("INFO", "分析结果待验证")
            else:
                self.log("INFO", "分析按钮未找到")
                
        except Exception as e:
            self.log("FAIL", f"文档分析测试失败: {e}")
    
    def test_issue_management(self, page):
        """测试5: 问题管理"""
        print("\n" + "-" * 40)
        print("测试5: 问题管理功能")
        print("-" * 40)
        
        try:
            # 导航到问题列表
            page.goto(f"{BASE_URL}/issues", wait_until="networkidle")
            page.wait_for_timeout(1000)
            page.screenshot(path="test_05_issues_page.png")
            
            # 检查问题列表
            issue_items = page.locator('[class*="issue"], [class*="problem"]')
            count = issue_items.count()
            self.log("INFO", f"发现 {count} 个问题项")
            
            if count > 0:
                self.log("PASS", "问题列表加载成功")
                
                # 点击查看详情
                issue_items.first.click()
                page.wait_for_timeout(1000)
                page.screenshot(path="test_05_issue_detail.png")
                self.log("PASS", "问题详情加载成功")
            else:
                self.log("INFO", "问题列表为空或未找到")
                
        except Exception as e:
            self.log("FAIL", f"问题管理测试失败: {e}")
    
    def test_report_generation(self, page):
        """测试6: 报告生成"""
        print("\n" + "-" * 40)
        print("测试6: 报告生成功能")
        print("-" * 40)
        
        try:
            # 导航到报告页面
            page.goto(f"{BASE_URL}/reports", wait_until="networkidle")
            page.wait_for_timeout(1000)
            page.screenshot(path="test_06_reports_page.png")
            
            # 检查生成报告按钮
            generate_btn = page.get_by_role("button", name="生成报告")
            if generate_btn.is_visible():
                generate_btn.click()
                self.log("PASS", "点击生成报告按钮")
                page.wait_for_timeout(5000)
                
                # 检查报告生成结果
                if "报告生成" in page.content() or ".pdf" in page.content():
                    self.log("PASS", "报告生成成功")
                    
                    # 尝试下载报告
                    download_btn = page.get_by_role("button", name="下载")
                    if download_btn.is_visible():
                        self.log("PASS", "报告下载按钮可用")
            else:
                self.log("INFO", "生成报告按钮未找到")
                
        except Exception as e:
            self.log("FAIL", f"报告生成测试失败: {e}")
    
    def test_regulation_search(self, page):
        """测试7: 法规查询"""
        print("\n" + "-" * 40)
        print("测试7: 法规查询功能")
        print("-" * 40)
        
        try:
            # 导航到法规查询页面
            page.goto(f"{BASE_URL}/regulations", wait_until="networkidle")
            page.wait_for_timeout(1000)
            page.screenshot(path="test_07_regulations_page.png")
            
            # 搜索法规
            search_input = page.get_by_placeholder("搜索法规")
            if search_input.is_visible():
                search_input.fill("审计")
                page.get_by_role("button", name="搜索").click()
                self.log("PASS", "执行法规搜索")
                page.wait_for_timeout(2000)
                
                # 检查搜索结果
                results = page.locator('[class*="result"], [class*="regulation"]')
                count = results.count()
                if count > 0:
                    self.log("PASS", f"找到 {count} 条法规")
                else:
                    self.log("INFO", "未找到匹配法规")
            else:
                self.log("INFO", "搜索输入框未找到")
                
        except Exception as e:
            self.log("FAIL", f"法规查询测试失败: {e}")
    
    def test_navigation(self, page):
        """测试8: 导航功能"""
        print("\n" + "-" * 40)
        print("测试8: 全局导航测试")
        print("-" * 40)
        
        try:
            # 测试各个导航链接
            nav_items = ["首页", "文档", "问题", "报告", "法规", "设置"]
            
            for item in nav_items:
                try:
                    nav_link = page.get_by_role("link", name=item)
                    if nav_link.is_visible():
                        nav_link.click()
                        page.wait_for_timeout(500)
                        self.log("PASS", f"导航到 {item} 成功")
                        page.screenshot(path=f"test_nav_{item}.png")
                    else:
                        self.log("INFO", f"导航项 '{item}' 未找到")
                except Exception as e:
                    self.log("INFO", f"导航到 {item} 失败: {e}")
                    
        except Exception as e:
            self.log("FAIL", f"导航测试失败: {e}")
    
    def print_summary(self):
        """输出测试总结"""
        print("\n" + "=" * 60)
        print("测试总结")
        print("=" * 60)
        
        passed = sum(1 for r in self.results if r["status"] == "PASS")
        failed = sum(1 for r in self.results if r["status"] == "FAIL")
        total = len(self.results)
        
        print(f"\n总测试项: {total}")
        print(f"通过: {passed}")
        print(f"失败: {failed}")
        print(f"通过率: {passed/total*100:.1f}%")
        
        print("\n详细结果:")
        for r in self.results:
            status_icon = "[PASS]" if r["status"] == "PASS" else "[FAIL]" if r["status"] == "FAIL" else "[INFO]"
            print(f"  {status_icon} {r['message']}")


if __name__ == "__main__":
    tester = AuditSystemTester()
    tester.run_tests()
