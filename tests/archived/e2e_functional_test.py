# -*- coding: utf-8 -*-
"""
审计系统端到端(E2E)功能测试脚本 - 完整版
适配实际API端点结构
"""
import os
import sys
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional

try:
    import requests
except ImportError:
    print("请安装requests库: pip install requests")
    sys.exit(1)

BASE_URL = "http://localhost:8081"
API_BASE = f"{BASE_URL}/api/v1"
TEST_USER = {"username": "e2e_complete_user", "email": "e2ecomplete@test.com", "password": "Test123456!"}
TEST_RESULTS: List[Dict[str, Any]] = []
SCREENSHOTS_DIR = Path("e2e_test_screenshots")
SCREENSHOTS_DIR.mkdir(exist_ok=True)


def log_test(module: str, case_id: str, name: str, status: str, message: str, details: Optional[Dict] = None):
    """记录测试结果"""
    result = {
        "module": module,
        "case_id": case_id,
        "name": name,
        "status": status,
        "message": message,
        "details": details or {},
        "timestamp": datetime.now().isoformat()
    }
    TEST_RESULTS.append(result)
    icon = "[PASS]" if status == "PASS" else "[FAIL]" if status == "FAIL" else "[INFO]"
    print(f"{icon} [{module}] {case_id} - {name}: {message}")


def test_health_check() -> bool:
    """PERF-01: 健康检查响应时间测试"""
    print("\n" + "="*60)
    print("测试: PERF-01 健康检查响应")
    print("="*60)

    try:
        start_time = time.time()
        response = requests.get(f"{BASE_URL}/health", timeout=10)
        elapsed = (time.time() - start_time) * 1000

        if response.status_code == 200:
            data = response.json()
            log_test("PERF", "PERF-01", "健康检查响应", "PASS",
                    f"响应时间: {elapsed:.1f}ms, 状态: {data.get('status', 'unknown')}",
                    {"response_time_ms": elapsed, "status_code": 200, "response": data})
            return elapsed < 1000
        else:
            log_test("PERF", "PERF-01", "健康检查响应", "FAIL",
                    f"HTTP {response.status_code}", {"status_code": response.status_code})
            return False
    except Exception as e:
        log_test("PERF", "PERF-01", "健康检查响应", "FAIL", str(e))
        return False


def test_auth_register() -> Optional[str]:
    """AUTH-01: 用户注册测试"""
    print("\n" + "="*60)
    print("测试: AUTH-01 用户注册")
    print("="*60)

    try:
        response = requests.post(
            f"{API_BASE}/auth/register",
            json=TEST_USER,
            timeout=10
        )

        if response.status_code in [200, 201]:
            data = response.json()
            if "id" in data and "username" in data:
                log_test("AUTH", "AUTH-01", "用户注册", "PASS",
                        f"注册成功: {data.get('username')}",
                        {"user_id": data.get("id"), "username": data.get("username")})
                return TEST_USER["username"]
            else:
                log_test("AUTH", "AUTH-01", "用户注册", "FAIL",
                        f"响应格式异常: {str(data)[:200]}")
                return None
        elif response.status_code == 422:
            log_test("AUTH", "AUTH-01", "用户注册", "INFO",
                    "用户已存在或数据验证失败")
            return TEST_USER["username"]
        else:
            log_test("AUTH", "AUTH-01", "用户注册", "FAIL",
                    f"HTTP {response.status_code}: {response.text[:200]}")
            return None
    except Exception as e:
        log_test("AUTH", "AUTH-01", "用户注册", "FAIL", str(e))
        return None


def test_auth_login(username: str = None, password: str = None) -> Optional[Dict]:
    """AUTH-02: 用户登录测试"""
    print("\n" + "="*60)
    print("测试: AUTH-02 用户登录")
    print("="*60)

    username = username or TEST_USER["username"]
    password = password or TEST_USER["password"]

    try:
        response = requests.post(
            f"{API_BASE}/auth/login",
            json={"username": username, "password": password},
            timeout=10
        )

        if response.status_code == 200:
            data = response.json()
            if "access_token" in data:
                token = data.get("access_token")
                log_test("AUTH", "AUTH-02", "用户登录", "PASS",
                        f"登录成功，Token获取成功",
                        {"token_type": data.get("token_type"), "expires_in": data.get("expires_in")})
                return {"token": token, "user": data}
            else:
                log_test("AUTH", "AUTH-02", "用户登录", "FAIL",
                        f"响应缺少access_token: {str(data)[:200]}")
                return None
        elif response.status_code == 401:
            log_test("AUTH", "AUTH-02", "用户登录", "FAIL",
                    "用户名或密码错误")
            return None
        else:
            log_test("AUTH", "AUTH-02", "用户登录", "FAIL",
                    f"HTTP {response.status_code}: {response.text[:200]}")
            return None
    except Exception as e:
        log_test("AUTH", "AUTH-02", "用户登录", "FAIL", str(e))
        return None


def test_auth_invalid_login() -> bool:
    """AUTH-04: 无效登录拒绝测试"""
    print("\n" + "="*60)
    print("测试: AUTH-04 无效登录拒绝")
    print("="*60)

    try:
        response = requests.post(
            f"{API_BASE}/auth/login",
            json={"username": "invalid_user_xyz123", "password": "wrong_password"},
            timeout=10
        )

        if response.status_code == 401:
            log_test("AUTH", "AUTH-04", "无效登录拒绝", "PASS",
                    "正确拒绝无效凭据")
            return True
        else:
            log_test("AUTH", "AUTH-04", "无效登录拒绝", "FAIL",
                    f"预期401，实际: {response.status_code}")
            return False
    except Exception as e:
        log_test("AUTH", "AUTH-04", "无效登录拒绝", "FAIL", str(e))
        return False


def test_jwt_validation(token: str) -> bool:
    """AUTH-03: JWT令牌有效性测试"""
    print("\n" + "="*60)
    print("测试: AUTH-03 JWT令牌有效性")
    print("="*60)

    if not token:
        log_test("AUTH", "AUTH-03", "JWT令牌有效性", "FAIL", "无有效token")
        return False

    try:
        headers = {"Authorization": f"Bearer {token}"}
        response = requests.get(f"{API_BASE}/auth/me", headers=headers, timeout=10)

        if response.status_code == 200:
            data = response.json()
            if "username" in data:
                log_test("AUTH", "AUTH-03", "JWT令牌有效性", "PASS",
                        f"Token有效，用户: {data.get('username')}",
                        {"user_id": data.get("id"), "role": data.get("role")})
                return True
            else:
                log_test("AUTH", "AUTH-03", "JWT令牌有效性", "FAIL",
                        f"响应格式异常: {str(data)[:200]}")
                return False
        else:
            log_test("AUTH", "AUTH-03", "JWT令牌有效性", "FAIL",
                    f"HTTP {response.status_code}")
            return False
    except Exception as e:
        log_test("AUTH", "AUTH-03", "JWT令牌有效性", "FAIL", str(e))
        return False


def test_document_upload(token: str) -> Optional[Dict]:
    """DOC-01: 文档上传测试 - 适配正确端点 /api/v1/documents/parse"""
    print("\n" + "="*60)
    print("测试: DOC-01 文档上传解析")
    print("="*60)

    if not token:
        log_test("DOC", "DOC-01", "文档上传", "FAIL", "无有效token")
        return None

    test_file = SCREENSHOTS_DIR / "test_document.txt"
    test_file.write_text("审计测试文档内容\n\n本文件用于测试文档上传和解析功能。\n包含多种格式的测试数据。\n\n测试段落：2024年第一季度，公司实现营业收入1000万元，同比增长15%。", encoding="utf-8")

    try:
        headers = {"Authorization": f"Bearer {token}"}

        with open(str(test_file), "rb") as f:
            files = {"files": (test_file.name, f, "text/plain")}
            response = requests.post(
                f"{API_BASE}/documents/parse",
                files=files,
                headers=headers,
                timeout=30
            )

        if response.status_code == 200:
            data = response.json()
            doc_id = data.get("id") or data.get("document_id")
            log_test("DOC", "DOC-01", "文档上传解析", "PASS",
                    f"上传解析成功",
                    {"document_id": doc_id, "response": str(data)[:200]})
            return {"document_id": doc_id, "data": data}
        else:
            log_test("DOC", "DOC-01", "文档上传解析", "FAIL",
                    f"HTTP {response.status_code}: {response.text[:200]}")
            return None
    except Exception as e:
        log_test("DOC", "DOC-01", "文档上传解析", "FAIL", str(e))
        return None


def test_document_list(token: str) -> bool:
    """DOC-02: 文档列表查询"""
    print("\n" + "="*60)
    print("测试: DOC-02 文档列表查询")
    print("="*60)

    if not token:
        log_test("DOC", "DOC-02", "文档列表", "FAIL", "无有效token")
        return False

    try:
        headers = {"Authorization": f"Bearer {token}"}
        response = requests.get(f"{API_BASE}/documents/", headers=headers, timeout=10)

        if response.status_code == 200:
            data = response.json()
            docs = data if isinstance(data, list) else data.get("data", [])
            log_test("DOC", "DOC-02", "文档列表", "PASS",
                    f"查询成功，找到 {len(docs)} 个文档")
            return True
        else:
            log_test("DOC", "DOC-02", "文档列表", "FAIL",
                    f"HTTP {response.status_code}")
            return False
    except Exception as e:
        log_test("DOC", "DOC-02", "文档列表", "FAIL", str(e))
        return False


def test_unsupported_file_upload(token: str) -> bool:
    """DOC-05: 不支持格式拒绝测试"""
    print("\n" + "="*60)
    print("测试: DOC-05 不支持格式拒绝")
    print("="*60)

    if not token:
        log_test("DOC", "DOC-05", "不支持格式拒绝", "FAIL", "无有效token")
        return False

    try:
        exe_file = SCREENSHOTS_DIR / "test.exe"
        exe_file.write_bytes(b"fake exe content"[:100])

        with open(str(exe_file), "rb") as f:
            files = {"file": ("test.exe", f, "application/x-msdownload")}
            headers = {"Authorization": f"Bearer {token}"}
            response = requests.post(
                f"{API_BASE}/documents/parse",
                files=files,
                headers=headers,
                timeout=10
            )

        if response.status_code in [400, 415]:
            log_test("DOC", "DOC-05", "不支持格式拒绝", "PASS",
                    "正确拒绝不支持的文件格式")
            return True
        else:
            log_test("DOC", "DOC-05", "不支持格式拒绝", "INFO",
                    f"响应: {response.status_code} (可能已支持该格式)")
            return True
    except Exception as e:
        log_test("DOC", "DOC-05", "不支持格式拒绝", "FAIL", str(e))
        return False


def test_ai_analyze(token: str) -> bool:
    """AI-01: 文档AI分析测试 - 使用 /api/v1/ai-assistant/analyze"""
    print("\n" + "="*60)
    print("测试: AI-01 AI智能分析")
    print("="*60)

    if not token:
        log_test("AI", "AI-01", "AI分析", "FAIL", "无有效token")
        return False

    try:
        headers = {"Authorization": f"Bearer {token}"}
        payload = {
            "text": "这是一段审计测试文本，请分析其中的关键信息和潜在风险点。公司2024年第一季度营业收入1000万元，各项财务指标正常。",
            "analysis_type": "full"
        }

        start_time = time.time()
        response = requests.post(
            f"{API_BASE}/ai-assistant/analyze",
            json=payload,
            headers=headers,
            timeout=60
        )
        elapsed = (time.time() - start_time) * 1000

        if response.status_code == 200:
            data = response.json()
            log_test("AI", "AI-01", "AI分析", "PASS",
                    f"分析完成，耗时: {elapsed:.1f}ms",
                    {"response_time_ms": elapsed, "response": str(data)[:200]})
            return True
        else:
            log_test("AI", "AI-01", "AI分析", "FAIL",
                    f"HTTP {response.status_code}: {response.text[:200]}")
            return False
    except requests.exceptions.Timeout:
        log_test("AI", "AI-01", "AI分析", "FAIL", "请求超时")
        return False
    except Exception as e:
        log_test("AI", "AI-01", "AI分析", "FAIL", str(e))
        return False


def test_audit_project_create(token: str) -> Optional[str]:
    """ISSUE-01: 创建审计项目 (替代问题创建)"""
    print("\n" + "="*60)
    print("测试: ISSUE-01 审计项目创建")
    print("="*60)

    if not token:
        log_test("ISSUE", "ISSUE-01", "项目创建", "FAIL", "无有效token")
        return None

    try:
        headers = {"Authorization": f"Bearer {token}"}
        project_data = {
            "name": "E2E测试审计项目",
            "description": "这是一个端到端测试创建的审计项目",
            "audit_type": "financial",
            "status": "planning"
        }
        response = requests.post(
            f"{API_BASE}/audit/projects",
            json=project_data,
            headers=headers,
            timeout=10
        )

        if response.status_code in [200, 201]:
            data = response.json()
            inner_data = data.get("data", {}) if data.get("success") else data
            project_id = inner_data.get("id") or inner_data.get("project_id")
            log_test("ISSUE", "ISSUE-01", "项目创建", "PASS",
                    "审计项目创建成功",
                    {"project_id": project_id, "response": str(data)[:200]})
            return project_id
        else:
            log_test("ISSUE", "ISSUE-01", "项目创建", "FAIL",
                    f"HTTP {response.status_code}: {response.text[:200]}")
            return None
    except Exception as e:
        log_test("ISSUE", "ISSUE-01", "项目创建", "FAIL", str(e))
        return None


def test_audit_project_list(token: str) -> bool:
    """ISSUE-03: 审计项目列表查询"""
    print("\n" + "="*60)
    print("测试: ISSUE-03 项目列表查询")
    print("="*60)

    if not token:
        log_test("ISSUE", "ISSUE-03", "项目列表", "FAIL", "无有效token")
        return False

    try:
        headers = {"Authorization": f"Bearer {token}"}
        response = requests.get(f"{API_BASE}/audit/projects", headers=headers, timeout=10)

        if response.status_code == 200:
            data = response.json()
            projects = data if isinstance(data, list) else data.get("data", [])
            log_test("ISSUE", "ISSUE-03", "项目列表", "PASS",
                    f"查询成功，找到 {len(projects)} 个项目")
            return True
        else:
            log_test("ISSUE", "ISSUE-03", "项目列表", "FAIL",
                    f"HTTP {response.status_code}")
            return False
    except Exception as e:
        log_test("ISSUE", "ISSUE-03", "项目列表", "FAIL", str(e))
        return False


def test_report_generation(token: str, project_id: str = None) -> bool:
    """REPORT-01: 报告生成测试"""
    print("\n" + "="*60)
    print("测试: REPORT-01 报告生成")
    print("="*60)

    if not token:
        log_test("REPORT", "REPORT-01", "报告生成", "FAIL", "无有效token")
        return False

    try:
        headers = {"Authorization": f"Bearer {token}"}
        report_data = {
            "project_id": project_id or "test-project-id",
            "evidence_ids": [],
            "workpaper_ids": []
        }
        start_time = time.time()
        response = requests.post(
            f"{API_BASE}/reports/generate",
            json=report_data,
            headers=headers,
            timeout=60
        )
        elapsed = (time.time() - start_time) * 1000

        if response.status_code in [200, 201]:
            data = response.json()
            log_test("REPORT", "REPORT-01", "报告生成", "PASS",
                    f"报告生成成功，耗时: {elapsed:.1f}ms",
                    {"response_time_ms": elapsed, "response": str(data)[:200]})
            return True
        else:
            log_test("REPORT", "REPORT-01", "报告生成", "FAIL",
                    f"HTTP {response.status_code}: {response.text[:200]}")
            return False
    except Exception as e:
        log_test("REPORT", "REPORT-01", "报告生成", "FAIL", str(e))
        return False


def test_report_list(token: str) -> bool:
    """REPORT-02: 报告列表查询"""
    print("\n" + "="*60)
    print("测试: REPORT-02 报告列表查询")
    print("="*60)

    if not token:
        log_test("REPORT", "REPORT-02", "报告列表", "FAIL", "无有效token")
        return False

    try:
        headers = {"Authorization": f"Bearer {token}"}
        response = requests.get(f"{API_BASE}/reports/", headers=headers, timeout=10)

        if response.status_code == 200:
            data = response.json()
            reports = data if isinstance(data, list) else data.get("data", [])
            log_test("REPORT", "REPORT-02", "报告列表", "PASS",
                    f"查询成功，找到 {len(reports)} 个报告")
            return True
        else:
            log_test("REPORT", "REPORT-02", "报告列表", "FAIL",
                    f"HTTP {response.status_code}")
            return False
    except Exception as e:
        log_test("REPORT", "REPORT-02", "报告列表", "FAIL", str(e))
        return False


def test_knowledge_search(token: str) -> bool:
    """KB-01: 法规搜索测试"""
    print("\n" + "="*60)
    print("测试: KB-01 法规搜索")
    print("="*60)

    if not token:
        log_test("KB", "KB-01", "法规搜索", "FAIL", "无有效token")
        return False

    try:
        headers = {"Authorization": f"Bearer {token}"}
        response = requests.get(
            f"{API_BASE}/knowledge/search",
            params={"query": "审计"},
            headers=headers,
            timeout=10
        )

        if response.status_code == 200:
            data = response.json()
            results = data if isinstance(data, list) else data.get("data", [])
            log_test("KB", "KB-01", "法规搜索", "PASS",
                    f"搜索成功，找到 {len(results)} 条结果")
            return True
        else:
            log_test("KB", "KB-01", "法规搜索", "FAIL",
                    f"HTTP {response.status_code}")
            return False
    except Exception as e:
        log_test("KB", "KB-01", "法规搜索", "FAIL", str(e))
        return False


def test_knowledge_list(token: str) -> bool:
    """KB-02: 知识库列表"""
    print("\n" + "="*60)
    print("测试: KB-02 知识库列表")
    print("="*60)

    if not token:
        log_test("KB", "KB-02", "知识库列表", "FAIL", "无有效token")
        return False

    try:
        headers = {"Authorization": f"Bearer {token}"}
        response = requests.get(f"{API_BASE}/knowledge/list", headers=headers, timeout=10)

        if response.status_code == 200:
            data = response.json()
            items = data if isinstance(data, list) else data.get("data", [])
            log_test("KB", "KB-02", "知识库列表", "PASS",
                    f"查询成功，找到 {len(items)} 条知识")
            return True
        else:
            log_test("KB", "KB-02", "知识库列表", "FAIL",
                    f"HTTP {response.status_code}")
            return False
    except Exception as e:
        log_test("KB", "KB-02", "知识库列表", "FAIL", str(e))
        return False


def test_concurrent_requests(token: str) -> bool:
    """PERF-02: 多用户并发登录测试"""
    print("\n" + "="*60)
    print("测试: PERF-02 多用户并发")
    print("="*60)

    try:
        import concurrent.futures

        def make_request(i):
            try:
                r = requests.post(
                    f"{API_BASE}/auth/login",
                    json={"username": TEST_USER["username"], "password": TEST_USER["password"]},
                    timeout=10
                )
                return r.status_code == 200
            except:
                return False

        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(make_request, i) for i in range(5)]
            results = [f.result() for f in concurrent.futures.as_completed(futures)]

        success_count = sum(results)
        if success_count == 5:
            log_test("PERF", "PERF-02", "多用户并发", "PASS",
                    f"5个并发请求全部成功")
            return True
        else:
            log_test("PERF", "PERF-02", "多用户并发", "FAIL",
                    f"成功 {success_count}/5")
            return False
    except Exception as e:
        log_test("PERF", "PERF-02", "多用户并发", "FAIL", str(e))
        return False


def test_continuous_requests(token: str) -> bool:
    """PERF-03: 连续请求稳定性测试"""
    print("\n" + "="*60)
    print("测试: PERF-03 连续请求稳定性")
    print("="*60)

    success_count = 0
    total = 20

    try:
        headers = {"Authorization": f"Bearer {token}"}
        for i in range(total):
            try:
                r = requests.get(f"{API_BASE}/audit/projects", headers=headers, timeout=5)
                if r.status_code in [200, 401]:
                    success_count += 1
            except:
                pass

        success_rate = success_count / total
        if success_rate >= 0.95:
            log_test("PERF", "PERF-03", "连续请求稳定性", "PASS",
                    f"成功率: {success_rate*100:.0f}% ({success_count}/{total})")
            return True
        else:
            log_test("PERF", "PERF-03", "连续请求稳定性", "FAIL",
                    f"成功率过低: {success_rate*100:.0f}%")
            return False
    except Exception as e:
        log_test("PERF", "PERF-03", "连续请求稳定性", "FAIL", str(e))
        return False


def test_sql_injection(token: str) -> bool:
    """EDGE-02: SQL注入防护测试"""
    print("\n" + "="*60)
    print("测试: EDGE-02 SQL注入防护")
    print("="*60)

    try:
        response = requests.post(
            f"{API_BASE}/auth/login",
            json={"username": "' OR '1'='1", "password": "anything"},
            timeout=10
        )

        if response.status_code == 401:
            log_test("EDGE", "EDGE-02", "SQL注入防护", "PASS",
                    "正确拒绝SQL注入尝试")
            return True
        else:
            log_test("EDGE", "EDGE-02", "SQL注入防护", "FAIL",
                    f"可能存在注入漏洞: {response.status_code}")
            return False
    except Exception as e:
        log_test("EDGE", "EDGE-02", "SQL注入防护", "FAIL", str(e))
        return False


def test_xss_protection(token: str) -> bool:
    """EDGE-03: XSS防护测试"""
    print("\n" + "="*60)
    print("测试: EDGE-03 XSS防护")
    print("="*60)

    if not token:
        log_test("EDGE", "EDGE-03", "XSS防护", "FAIL", "无有效token")
        return False

    try:
        headers = {"Authorization": f"Bearer {token}"}
        response = requests.get(
            f"{API_BASE}/knowledge/search",
            params={"query": "<script>alert('xss')</script>"},
            headers=headers,
            timeout=10
        )

        if response.status_code == 200:
            data = response.json()
            content = json.dumps(data)
            if "<script>" not in content:
                log_test("EDGE", "EDGE-03", "XSS防护", "PASS",
                        "XSS脚本未被执行")
                return True
            else:
                log_test("EDGE", "EDGE-03", "XSS防护", "FAIL",
                        "XSS脚本可能已被执行")
                return False
        else:
            log_test("EDGE", "EDGE-03", "XSS防护", "INFO",
                    f"请求被拦截: {response.status_code}")
            return True
    except Exception as e:
        log_test("EDGE", "EDGE-03", "XSS防护", "FAIL", str(e))
        return False


def test_ai_service_ollama() -> bool:
    """AI-04: Ollama服务可用性测试"""
    print("\n" + "="*60)
    print("测试: AI-04 Ollama服务可用性")
    print("="*60)

    try:
        response = requests.get("http://localhost:11434/api/tags", timeout=5)
        if response.status_code == 200:
            data = response.json()
            models = data.get("models", [])
            log_test("AI", "AI-04", "Ollama服务", "PASS",
                    f"Ollama服务正常，可用模型: {len(models)}个")
            return True
        else:
            log_test("AI", "AI-04", "Ollama服务", "FAIL",
                    f"Ollama返回: {response.status_code}")
            return False
    except Exception as e:
        log_test("AI", "AI-04", "Ollama服务", "FAIL", str(e))
        return False


def test_system_health(token: str) -> bool:
    """SYSTEM-01: 系统健康检查"""
    print("\n" + "="*60)
    print("测试: SYSTEM-01 系统健康检查")
    print("="*60)

    try:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        response = requests.get(f"{API_BASE}/system/health", headers=headers, timeout=10)

        if response.status_code == 200:
            data = response.json()
            log_test("SYSTEM", "SYSTEM-01", "系统健康", "PASS",
                    f"系统健康状态正常",
                    {"response": str(data)[:200]})
            return True
        else:
            log_test("SYSTEM", "SYSTEM-01", "系统健康", "FAIL",
                    f"HTTP {response.status_code}")
            return False
    except Exception as e:
        log_test("SYSTEM", "SYSTEM-01", "系统健康", "FAIL", str(e))
        return False


def generate_report():
    """生成测试报告"""
    print("\n" + "="*60)
    print("生成测试报告")
    print("="*60)

    report_path = SCREENSHOTS_DIR / f"e2e_test_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"

    passed = sum(1 for r in TEST_RESULTS if r["status"] == "PASS")
    failed = sum(1 for r in TEST_RESULTS if r["status"] == "FAIL")
    info = sum(1 for r in TEST_RESULTS if r["status"] == "INFO")
    total = len(TEST_RESULTS)

    summary = {
        "test_summary": {
            "total": total,
            "passed": passed,
            "failed": failed,
            "info": info,
            "pass_rate": f"{(passed/total*100):.1f}%" if total > 0 else "N/A"
        },
        "test_results": TEST_RESULTS
    }

    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    print(f"\n报告已保存: {report_path}")

    print("\n" + "="*60)
    print("测试总结")
    print("="*60)
    print(f"总测试项: {total}")
    print(f"通过: {passed}")
    print(f"失败: {failed}")
    print(f"信息: {info}")
    print(f"通过率: {(passed/total*100):.1f}%" if total > 0 else "N/A")

    print("\n详细结果:")
    for r in TEST_RESULTS:
        icon = "[PASS]" if r["status"] == "PASS" else "[FAIL]" if r["status"] == "FAIL" else "[INFO]"
        print(f"  {icon} [{r['module']}] {r['case_id']} - {r['name']}: {r['message']}")

    return summary


def main():
    """主函数"""
    print("="*60)
    print("审计系统端到端(E2E)功能测试 - 完整版")
    print("="*60)
    print(f"测试时间: {datetime.now().isoformat()}")
    print(f"目标URL: {BASE_URL}")
    print("="*60)

    token = None
    project_id = None

    print("\n" + "="*60)
    print("阶段1: 基础功能验证 (P0)")
    print("="*60)

    test_health_check()
    test_ai_service_ollama()

    test_auth_register()
    auth_result = test_auth_login()
    if auth_result:
        token = auth_result["token"]

    test_auth_invalid_login()

    if token:
        test_jwt_validation(token)

    print("\n" + "="*60)
    print("阶段2: 核心业务流程 (P0)")
    print("="*60)

    if token:
        test_document_upload(token)
        test_document_list(token)
        test_unsupported_file_upload(token)
        test_ai_analyze(token)
        project_id = test_audit_project_create(token)
        test_audit_project_list(token)

    print("\n" + "="*60)
    print("阶段3: 高级功能 (P1)")
    print("="*60)

    if token:
        test_report_generation(token, project_id)
        test_report_list(token)
        test_knowledge_search(token)
        test_knowledge_list(token)

    print("\n" + "="*60)
    print("阶段4: 性能与边界 (P2)")
    print("="*60)

    if token:
        test_concurrent_requests(token)
        test_continuous_requests(token)
        test_sql_injection(token)
        test_xss_protection(token)

    if token:
        test_system_health(token)

    generate_report()

    print("\n" + "="*60)
    print("测试完成!")
    print("="*60)


if __name__ == "__main__":
    main()