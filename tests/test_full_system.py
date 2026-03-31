"""
全面系统测试脚本
验证所有功能模块的运行状态
"""

import requests
import json
import time
from datetime import datetime

BASE_URL = "http://localhost:4080"

class TestResult:
    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.errors = []

    def record(self, name: str, success: bool, message: str = ""):
        if success:
            self.passed += 1
            print(f"  ✓ {name}")
        else:
            self.failed += 1
            self.errors.append({"test": name, "message": message})
            print(f"  ✗ {name}: {message}")

    def summary(self):
        print("\n" + "=" * 60)
        print(f"测试结果: 通过 {self.passed}, 失败 {self.failed}")
        if self.errors:
            print("\n失败测试:")
            for err in self.errors:
                print(f"  - {err['test']}: {err['message']}")
        return self.failed == 0


def test_dashboard_api(result: TestResult):
    """测试可视化仪表盘API"""
    print("\n[可视化仪表盘API]")

    endpoints = [
        ("/api/v1/dashboard/metrics/summary", "KPI摘要"),
        ("/api/v1/dashboard/metrics/trend", "趋势数据"),
        ("/api/v1/dashboard/chart/issues-distribution", "问题分布"),
        ("/api/v1/dashboard/chart/severity-distribution", "严重程度分布"),
        ("/api/v1/dashboard/chart/monthly-trend", "月度趋势"),
        ("/api/v1/dashboard/system/health", "系统健康状态"),
        ("/api/v1/dashboard/system/realtime", "实时指标"),
        ("/api/v1/dashboard/widgets/kpi-cards", "KPI卡片"),
        ("/api/v1/dashboard/widgets/recent-activities", "最近活动"),
        ("/api/v1/dashboard/table/issues?page=1&page_size=10", "问题列表"),
    ]

    for endpoint, name in endpoints:
        try:
            resp = requests.get(f"{BASE_URL}{endpoint}", timeout=5)
            result.record(name, resp.status_code == 200, f"HTTP {resp.status_code}")
        except Exception as e:
            result.record(name, False, str(e))


def test_enhanced_audit_api(result: TestResult):
    """测试增强审计分析API"""
    print("\n[增强审计分析API]")

    try:
        resp = requests.get(f"{BASE_URL}/api/v1/enhanced-audit/knowledge-stats", timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            stats = data.get("statistics", {})
            result.record("知识库统计", True)
            result.record(f"  - 法规: {stats.get('regulations_count', 0)}", True)
            result.record(f"  - 问题: {stats.get('issues_count', 0)}", True)
            result.record(f"  - 案例: {stats.get('cases_count', 0)}", True)
        else:
            result.record("知识库统计", False, f"HTTP {resp.status_code}")
    except Exception as e:
        result.record("知识库统计", False, str(e))

    test_data = {
        "document_text": "某县财政局2021年以虚列农村公路建设项目的方式，套取专项资金1200万元，其中800万元用于弥补行政经费，400万元用于发放津补贴。违规发放津补贴共计380万元。",
        "project_name": "测试审计项目",
        "enable_llm_analysis": False
    }

    try:
        resp = requests.post(f"{BASE_URL}/api/v1/enhanced-audit/analyze-json",
                           json=test_data, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            result.record("审计分析(JSON)", True)
            stats = data.get("statistics", {})
            print(f"    发现问题: {stats.get('total_issues_found', 0)}")
        else:
            result.record("审计分析(JSON)", False, f"HTTP {resp.status_code}")
    except Exception as e:
        result.record("审计分析(JSON)", False, str(e))


def test_assistant_api(result: TestResult):
    """测试统一助手API"""
    print("\n[统一助手API]")

    endpoints = [
        ("/api/v1/assistant/intents", "支持的意图类型"),
        ("/api/v1/assistant/models", "可用模型列表"),
        ("/api/v1/assistant/evolution/health", "系统健康状态"),
    ]

    for endpoint, name in endpoints:
        try:
            resp = requests.get(f"{BASE_URL}{endpoint}", timeout=5)
            result.record(name, resp.status_code == 200, f"HTTP {resp.status_code}")
        except Exception as e:
            result.record(name, False, str(e))

    chat_data = {
        "message": "查询关于虚列支出的审计问题",
        "session_id": "test_session"
    }

    try:
        resp = requests.post(f"{BASE_URL}/api/v1/assistant/chat",
                           json=chat_data, timeout=15)
        if resp.status_code == 200:
            data = resp.json()
            result.record("统一对话接口", True)
        else:
            result.record("统一对话接口", False, f"HTTP {resp.status_code}")
    except Exception as e:
        result.record("统一对话接口", False, str(e))


def test_optimization_api(result: TestResult):
    """测试优化功能API"""
    print("\n[优化功能API]")

    try:
        resp = requests.get(f"{BASE_URL}/api/v1/optimization/prompt/templates", timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            templates = data.get("templates", [])
            result.record("提示词模板列表", True)
            result.record(f"  - 模板数量: {len(templates)}", True)
        else:
            result.record("提示词模板列表", False, f"HTTP {resp.status_code}")
    except Exception as e:
        result.record("提示词模板列表", False, str(e))


def test_core_system(result: TestResult):
    """测试核心系统"""
    print("\n[核心系统]")

    try:
        resp = requests.get(f"{BASE_URL}/api/v1/enhanced-audit/knowledge-stats", timeout=10)
        if resp.status_code == 200:
            result.record("知识库API", True)
        else:
            result.record("知识库API", False, f"HTTP {resp.status_code}")
    except Exception as e:
        result.record("知识库API", False, str(e))

    try:
        resp = requests.get(f"{BASE_URL}/docs", timeout=5)
        result.record("API文档页面", resp.status_code == 200, f"HTTP {resp.status_code}")
    except Exception as e:
        result.record("API文档页面", False, str(e))


def main():
    print("=" * 60)
    print("审计系统全面功能测试")
    print(f"测试时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"后端地址: {BASE_URL}")
    print("=" * 60)

    result = TestResult()

    test_dashboard_api(result)
    test_enhanced_audit_api(result)
    test_assistant_api(result)
    test_optimization_api(result)
    test_core_system(result)

    print("\n" + "=" * 60)
    success = result.summary()
    print("=" * 60)

    return success


if __name__ == "__main__":
    main()
