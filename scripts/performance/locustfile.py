"""Locust性能测试配置 - 模拟真实用户行为。

定义不同用户行为模式：
  - AuditUser: 审计人员（主要用户）
  - AdminUser: 管理员用户
  - GuestUser: 访客用户

使用方法：
    # 命令行模式
    locust -f scripts/performance/locustfile.py --host=http://localhost:8000
    
    # Web界面模式
    locust -f scripts/performance/locustfile.py --host=http://localhost:8000 --web-port=8089
    
    # 无头模式
    locust -f scripts/performance/locustfile.py --host=http://localhost:8000 --headless -u 100 -r 10 -t 60s
"""
from __future__ import annotations

import json
import random
import time
from typing import Optional

from locust import HttpUser, TaskSet, between, task
from locust.clients import HttpSession


# ─────────────────────────────────────────────────────────────────────
# 测试数据
# ─────────────────────────────────────────────────────────────────────

TEST_CREDENTIALS = {
    "username": "admin",
    "password": "Admin@123456",
}

SEARCH_KEYWORDS = ["审计", "财务", "合规", "风险", "内部控制", "报告", "法规"]

REPORT_TEMPLATES = [
    {
        "project_name": "财务收支审计",
        "total_amount": 1000000.0,
        "issues": [
            {"issue": "支出凭证不完整", "amount": 50000.0},
            {"issue": "预算执行偏差较大", "amount": 120000.0},
        ],
    },
    {
        "project_name": "工程项目审计",
        "total_amount": 5000000.0,
        "issues": [
            {"issue": "工程变更未经审批", "amount": 300000.0},
        ],
    },
]


# ─────────────────────────────────────────────────────────────────────
# 辅助函数
# ─────────────────────────────────────────────────────────────────────

def get_auth_headers(token: Optional[str]) -> dict:
    """获取认证头"""
    if token:
        return {"Authorization": f"Bearer {token}"}
    return {}


# ─────────────────────────────────────────────────────────────────────
# 审计用户行为
# ─────────────────────────────────────────────────────────────────────

class AuditUserBehavior(TaskSet):
    """审计人员用户行为"""
    
    token: Optional[str] = None
    project_id: Optional[str] = None
    
    def on_start(self):
        """用户启动时登录"""
        self.login()
    
    def login(self):
        """登录获取token"""
        with self.client.post(
            "/api/v1/auth/login",
            json=TEST_CREDENTIALS,
            name="登录",
            catch_response=True,
        ) as response:
            if response.status_code == 200:
                try:
                    data = response.json()
                    self.token = data.get("access_token") or data.get("token")
                    if self.token:
                        response.success()
                    else:
                        response.failure("未获取到token")
                except Exception as e:
                    response.failure(f"解析响应失败: {e}")
            else:
                response.failure(f"登录失败: HTTP {response.status_code}")
    
    @task(3)
    def list_projects(self):
        """查询审计项目列表"""
        if not self.token:
            return
        
        headers = get_auth_headers(self.token)
        with self.client.get(
            "/api/v1/projects",
            headers=headers,
            name="审计项目列表",
            catch_response=True,
        ) as response:
            if response.status_code == 200:
                try:
                    data = response.json()
                    items = data.get("data", {}).get("items", [])
                    if items:
                        self.project_id = items[0].get("id")
                    response.success()
                except Exception as e:
                    response.failure(f"解析失败: {e}")
            else:
                response.failure(f"HTTP {response.status_code}")
    
    @task(2)
    def search_knowledge(self):
        """搜索知识库"""
        if not self.token:
            return
        
        keyword = random.choice(SEARCH_KEYWORDS)
        headers = get_auth_headers(self.token)
        
        self.client.get(
            f"/api/v1/knowledge/search?q={keyword}",
            headers=headers,
            name="知识库搜索",
        )
    
    @task(1)
    def generate_report(self):
        """生成审计报告"""
        if not self.token or not self.project_id:
            return
        
        headers = get_auth_headers(self.token)
        template = random.choice(REPORT_TEMPLATES)
        
        payload = {
            "project_id": self.project_id,
            "project_name": template["project_name"],
            "issues": template["issues"],
            "total_amount": template["total_amount"],
        }
        
        self.client.post(
            "/api/v1/reports",
            headers=headers,
            json=payload,
            name="报告生成",
        )
    
    @task(2)
    def get_dashboard_stats(self):
        """获取仪表盘统计"""
        if not self.token:
            return
        
        headers = get_auth_headers(self.token)
        self.client.get(
            "/api/v1/dashboard/stats",
            headers=headers,
            name="仪表盘统计",
        )
    
    @task(1)
    def get_health(self):
        """健康检查"""
        self.client.get("/api/v1/health", name="健康检查")


# ─────────────────────────────────────────────────────────────────────
# 管理员用户行为
# ─────────────────────────────────────────────────────────────────────

class AdminUserBehavior(TaskSet):
    """管理员用户行为"""
    
    token: Optional[str] = None
    
    def on_start(self):
        """用户启动时登录"""
        self.login()
    
    def login(self):
        """登录获取token"""
        with self.client.post(
            "/api/v1/auth/login",
            json=TEST_CREDENTIALS,
            name="管理员登录",
            catch_response=True,
        ) as response:
            if response.status_code == 200:
                try:
                    data = response.json()
                    self.token = data.get("access_token") or data.get("token")
                    if self.token:
                        response.success()
                    else:
                        response.failure("未获取到token")
                except Exception as e:
                    response.failure(f"解析响应失败: {e}")
            else:
                response.failure(f"登录失败: HTTP {response.status_code}")
    
    @task(2)
    def get_system_config(self):
        """获取系统配置"""
        if not self.token:
            return
        
        headers = get_auth_headers(self.token)
        self.client.get(
            "/api/v1/system/config",
            headers=headers,
            name="系统配置",
        )
    
    @task(3)
    def list_users(self):
        """查看用户列表"""
        if not self.token:
            return
        
        headers = get_auth_headers(self.token)
        self.client.get(
            "/api/v1/admin/users",
            headers=headers,
            name="用户列表",
        )
    
    @task(1)
    def get_audit_logs(self):
        """查看审计日志"""
        if not self.token:
            return
        
        headers = get_auth_headers(self.token)
        self.client.get(
            "/api/v1/admin/audit-logs",
            headers=headers,
            name="审计日志",
        )


# ─────────────────────────────────────────────────────────────────────
# 用户类定义
# ─────────────────────────────────────────────────────────────────────

class AuditUser(HttpUser):
    """审计人员用户
    
    权重：3（最常见的用户类型）
    等待时间：1-3秒
    """
    weight = 3
    tasks = [AuditUserBehavior]
    wait_time = between(1, 3)


class AdminUser(HttpUser):
    """管理员用户
    
    权重：1（较少出现）
    等待时间：2-5秒
    """
    weight = 1
    tasks = [AdminUserBehavior]
    wait_time = between(2, 5)


class GuestUser(HttpUser):
    """访客用户（未登录）
    
    权重：2
    等待时间：0.5-2秒
    """
    weight = 2
    wait_time = between(0.5, 2)
    
    @task(5)
    def get_health(self):
        """健康检查"""
        self.client.get("/api/v1/health", name="健康检查-访客")
    
    @task(2)
    def get_login_page(self):
        """访问登录页面（模拟）"""
        self.client.get("/api/v1/auth/login", name="登录页面-访客")


# ─────────────────────────────────────────────────────────────────────
# 自定义统计收集
# ─────────────────────────────────────────────────────────────────────

class CustomStats:
    """自定义统计收集器"""
    
    def __init__(self):
        self.stats = {}
    
    def record_request(self, name: str, response_time: float, response_size: int = 0):
        """记录请求"""
        if name not in self.stats:
            self.stats[name] = {
                "count": 0,
                "total_time": 0,
                "min_time": float("inf"),
                "max_time": 0,
                "sizes": [],
            }
        
        stat = self.stats[name]
        stat["count"] += 1
        stat["total_time"] += response_time
        stat["min_time"] = min(stat["min_time"], response_time)
        stat["max_time"] = max(stat["max_time"], response_time)
        if response_size > 0:
            stat["sizes"].append(response_size)
    
    def get_summary(self) -> dict:
        """获取统计摘要"""
        summary = {}
        for name, stat in self.stats.items():
            count = stat["count"]
            if count > 0:
                summary[name] = {
                    "count": count,
                    "avg_time": stat["total_time"] / count,
                    "min_time": stat["min_time"],
                    "max_time": stat["max_time"],
                    "avg_size": sum(stat["sizes"]) / len(stat["sizes"]) if stat["sizes"] else 0,
                }
        return summary


# 全局统计实例
custom_stats = CustomStats()


# ─────────────────────────────────────────────────────────────────────
# 事件钩子
# ─────────────────────────────────────────────────────────────────────

def on_request_success(request_type, name, response_time, response_length, **kwargs):
    """请求成功回调"""
    custom_stats.record_request(name, response_time, response_length)


def on_request_failure(request_type, name, response_time, exception, **kwargs):
    """请求失败回调"""
    custom_stats.record_request(name, response_time, 0)


# 注册事件钩子
from locust import events
events.request_success += on_request_success
events.request_failure += on_request_failure
