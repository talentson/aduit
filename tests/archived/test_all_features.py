"""
全面功能测试脚本
测试审计系统的所有核心功能
"""

import asyncio
import json
import sys
import time
from pathlib import Path

import httpx


class AuditSystemTester:
    """审计系统全面测试器"""

    def __init__(self, base_url="http://localhost:8080"):
        self.base_url = base_url
        self.client = httpx.AsyncClient(timeout=30.0)
        self.token = None
        self.test_results = []
        self.issues_found = []

    async def close(self):
        """关闭客户端"""
        await self.client.aclose()

    def log_result(self, test_name, success, message="", details=None):
        """记录测试结果"""
        result = {
            "test": test_name,
            "success": success,
            "message": message,
            "details": details or {},
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        self.test_results.append(result)
        status = "[PASS]" if success else "[FAIL]"
        print(f"{status} {test_name}: {message}")
        if not success:
            self.issues_found.append({"test": test_name, "message": message, "details": details})

    async def test_health_check(self):
        """测试健康检查"""
        try:
            response = await self.client.get(f"{self.base_url}/api/v1/system/health")
            if response.status_code == 200:
                self.log_result("健康检查", True, "系统健康")
                return True
            else:
                self.log_result("健康检查", False, f"状态码: {response.status_code}")
                return False
        except Exception as e:
            self.log_result("健康检查", False, f"异常: {str(e)}")
            return False

    async def test_user_registration(self):
        """测试用户注册"""
        try:
            # 先尝试删除已存在的测试用户
            if self.token:
                await self.client.delete(
                    f"{self.base_url}/api/v1/auth/users/testuser_full",
                    headers={"Authorization": f"Bearer {self.token}"},
                )

            response = await self.client.post(
                f"{self.base_url}/api/v1/auth/register",
                json={
                    "username": "testuser_full",
                    "email": "testuser_full@test.com",
                    "password": "TestPass123!",
                    "full_name": "测试用户",
                },
            )

            if response.status_code in [200, 201]:
                data = response.json()
                self.log_result("用户注册", True, f"用户ID: {data.get('id', 'N/A')}", data)
                return True
            elif response.status_code == 400:
                # 用户已存在
                self.log_result("用户注册", True, "用户已存在，跳过注册")
                return True
            else:
                self.log_result(
                    "用户注册", False, f"状态码: {response.status_code}, 响应: {response.text}"
                )
                return False
        except Exception as e:
            self.log_result("用户注册", False, f"异常: {str(e)}")
            return False

    async def test_user_login(self):
        """测试用户登录"""
        try:
            response = await self.client.post(
                f"{self.base_url}/api/v1/auth/login",
                json={"username": "testuser_full", "password": "TestPass123!"},
            )

            if response.status_code == 200:
                data = response.json()
                self.token = data.get("access_token")
                self.log_result("用户登录", True, "获取Token成功", {"token_length": len(self.token) if self.token else 0})
                return True
            else:
                self.log_result(
                    "用户登录", False, f"状态码: {response.status_code}, 响应: {response.text}"
                )
                return False
        except Exception as e:
            self.log_result("用户登录", False, f"异常: {str(e)}")
            return False

    async def test_get_current_user(self):
        """测试获取当前用户信息"""
        if not self.token:
            self.log_result("获取用户信息", False, "未登录")
            return False

        try:
            response = await self.client.get(
                f"{self.base_url}/api/v1/auth/me",
                headers={"Authorization": f"Bearer {self.token}"},
            )

            if response.status_code == 200:
                data = response.json()
                self.log_result("获取用户信息", True, f"用户: {data.get('username')}", data)
                return True
            else:
                self.log_result(
                    "获取用户信息", False, f"状态码: {response.status_code}, 响应: {response.text}"
                )
                return False
        except Exception as e:
            self.log_result("获取用户信息", False, f"异常: {str(e)}")
            return False

    async def test_create_audit_project(self):
        """测试创建审计项目"""
        if not self.token:
            self.log_result("创建审计项目", False, "未登录")
            return False

        try:
            response = await self.client.post(
                f"{self.base_url}/api/v1/audit/projects",
                headers={"Authorization": f"Bearer {self.token}"},
                json={
                    "name": "测试审计项目",
                    "description": "全面功能测试创建的审计项目",
                    "audit_type": "财务审计",
                    "audit_year": 2024,
                },
            )

            if response.status_code in [200, 201]:
                data = response.json()
                self.project_id = data.get("id")
                self.log_result("创建审计项目", True, f"项目ID: {self.project_id}", data)
                return True
            else:
                self.log_result(
                    "创建审计项目", False, f"状态码: {response.status_code}, 响应: {response.text}"
                )
                return False
        except Exception as e:
            self.log_result("创建审计项目", False, f"异常: {str(e)}")
            return False

    async def test_get_audit_projects(self):
        """测试获取审计项目列表"""
        if not self.token:
            self.log_result("获取项目列表", False, "未登录")
            return False

        try:
            response = await self.client.get(
                f"{self.base_url}/api/v1/audit/projects",
                headers={"Authorization": f"Bearer {self.token}"},
            )

            if response.status_code == 200:
                data = response.json()
                projects = data if isinstance(data, list) else data.get("items", [])
                self.log_result("获取项目列表", True, f"项目数量: {len(projects)}")
                return True
            else:
                self.log_result(
                    "获取项目列表", False, f"状态码: {response.status_code}, 响应: {response.text}"
                )
                return False
        except Exception as e:
            self.log_result("获取项目列表", False, f"异常: {str(e)}")
            return False

    async def test_upload_document(self):
        """测试文档上传"""
        if not self.token:
            self.log_result("文档上传", False, "未登录")
            return False

        try:
            # 创建测试文档内容
            test_content = b"Test document content for audit system"
            files = {"files": ("test_document.txt", test_content, "text/plain")}

            response = await self.client.post(
                f"{self.base_url}/api/v1/documents/parse",
                headers={"Authorization": f"Bearer {self.token}"},
                files=files,
            )

            if response.status_code in [200, 201]:
                data = response.json()
                self.document_id = data.get("id")
                self.log_result("文档上传", True, f"解析成功", data)
                return True
            else:
                self.log_result(
                    "文档上传", False, f"状态码: {response.status_code}, 响应: {response.text}"
                )
                return False
        except Exception as e:
            self.log_result("文档上传", False, f"异常: {str(e)}")
            return False

    async def test_ai_chat(self):
        """测试AI对话功能"""
        if not self.token:
            self.log_result("AI对话", False, "未登录")
            return False

        try:
            response = await self.client.post(
                f"{self.base_url}/api/v1/ai-assistant/chat",
                headers={"Authorization": f"Bearer {self.token}"},
                json={
                    "query": "请介绍一下审计的基本流程",
                    "context": {},
                },
            )

            if response.status_code == 200:
                data = response.json()
                self.log_result(
                    "AI对话", True, f"回复成功", data
                )
                return True
            else:
                self.log_result(
                    "AI对话", False, f"状态码: {response.status_code}, 响应: {response.text}"
                )
                return False
        except Exception as e:
            self.log_result("AI对话", False, f"异常: {str(e)}")
            return False

    async def test_knowledge_search(self):
        """测试知识库搜索"""
        if not self.token:
            self.log_result("知识库搜索", False, "未登录")
            return False

        try:
            response = await self.client.get(
                f"{self.base_url}/api/v1/knowledge/search",
                headers={"Authorization": f"Bearer {self.token}"},
                params={"query": "审计程序", "limit": 5},
            )

            if response.status_code == 200:
                data = response.json()
                results = data if isinstance(data, list) else data.get("results", [])
                self.log_result("知识库搜索", True, f"结果数量: {len(results)}")
                return True
            else:
                self.log_result(
                    "知识库搜索", False, f"状态码: {response.status_code}, 响应: {response.text}"
                )
                return False
        except Exception as e:
            self.log_result("知识库搜索", False, f"异常: {str(e)}")
            return False

    async def test_bid_review_analysis(self):
        """测试招投标围串标分析"""
        if not self.token:
            self.log_result("招投标分析", False, "未登录")
            return False

        try:
            # 测试数据 - 使用文件上传方式
            test_content = "Bid Project Test Data\nBidder A: 1000000\nBidder B: 1005000\nBidder C: 1003000".encode('utf-8')
            files = {"files": ("bid_data.txt", test_content, "text/plain")}

            response = await self.client.post(
                f"{self.base_url}/bid-review/compliance-review",
                headers={"Authorization": f"Bearer {self.token}"},
                files=files,
            )

            if response.status_code == 200:
                data = response.json()
                self.log_result("招投标分析", True, "分析完成", data)
                return True
            else:
                self.log_result(
                    "招投标分析", False, f"状态码: {response.status_code}, 响应: {response.text}"
                )
                return False
        except Exception as e:
            self.log_result("招投标分析", False, f"异常: {str(e)}")
            return False

    async def test_report_generation(self):
        """测试报告生成"""
        if not self.token:
            self.log_result("报告生成", False, "未登录")
            return False

        try:
            # 先获取项目列表
            projects_response = await self.client.get(
                f"{self.base_url}/api/v1/audit/projects",
                headers={"Authorization": f"Bearer {self.token}"},
            )

            if projects_response.status_code != 200:
                self.log_result("报告生成", False, "无法获取项目列表")
                return False

            projects_data = projects_response.json()
            projects = projects_data if isinstance(projects_data, list) else projects_data.get("items", [])

            if not projects:
                self.log_result("报告生成", False, "没有可用的项目")
                return False

            # 使用第一个项目生成报告
            project_id = projects[0].get("id") or projects[0].get("project_id")

            response = await self.client.post(
                f"{self.base_url}/api/v1/reports/generate",
                headers={"Authorization": f"Bearer {self.token}"},
                json={
                    "project_id": str(project_id),
                    "report_type": "征求意见稿",
                },
            )

            if response.status_code in [200, 201]:
                data = response.json()
                self.log_result("报告生成", True, f"报告ID: {data.get('data', {}).get('id')}", data)
                return True
            else:
                self.log_result(
                    "报告生成", False, f"状态码: {response.status_code}, 响应: {response.text}"
                )
                return False
        except Exception as e:
            self.log_result("报告生成", False, f"异常: {str(e)}")
            return False

    async def run_all_tests(self):
        """运行所有测试"""
        print("\n" + "=" * 60)
        print("审计系统全面功能测试")
        print("=" * 60 + "\n")

        # 测试顺序
        tests = [
            ("系统健康检查", self.test_health_check),
            ("用户注册", self.test_user_registration),
            ("用户登录", self.test_user_login),
            ("获取用户信息", self.test_get_current_user),
            ("创建审计项目", self.test_create_audit_project),
            ("获取项目列表", self.test_get_audit_projects),
            ("文档上传", self.test_upload_document),
            ("AI对话", self.test_ai_chat),
            ("知识库搜索", self.test_knowledge_search),
            ("招投标分析", self.test_bid_review_analysis),
            ("报告生成", self.test_report_generation),
        ]

        for test_name, test_func in tests:
            print(f"\n>>> 测试: {test_name}")
            try:
                await test_func()
            except Exception as e:
                self.log_result(test_name, False, f"测试异常: {str(e)}")
            await asyncio.sleep(0.5)  # 避免请求过快

        # 输出测试报告
        self.print_report()

    def print_report(self):
        """打印测试报告"""
        print("\n" + "=" * 60)
        print("测试报告")
        print("=" * 60)

        total = len(self.test_results)
        passed = sum(1 for r in self.test_results if r["success"])
        failed = total - passed

        print(f"\n总测试数: {total}")
        print(f"通过: {passed} ({passed/total*100:.1f}%)")
        print(f"失败: {failed} ({failed/total*100:.1f}%)")

        if self.issues_found:
            print("\n" + "-" * 60)
            print("发现的问题:")
            print("-" * 60)
            for i, issue in enumerate(self.issues_found, 1):
                print(f"\n{i}. {issue['test']}")
                print(f"   问题: {issue['message']}")
                if issue["details"]:
                    print(f"   详情: {json.dumps(issue['details'], ensure_ascii=False, indent=2)}")

        # 保存报告到文件
        report_file = Path("test_report.json")
        with open(report_file, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "summary": {"total": total, "passed": passed, "failed": failed},
                    "results": self.test_results,
                    "issues": self.issues_found,
                },
                f,
                ensure_ascii=False,
                indent=2,
            )
        print(f"\n详细报告已保存到: {report_file}")


async def main():
    """主函数"""
    tester = AuditSystemTester()
    try:
        await tester.run_all_tests()
    finally:
        await tester.close()


if __name__ == "__main__":
    asyncio.run(main())
