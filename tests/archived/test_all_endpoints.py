#!/usr/bin/env python3
"""
测试系统所有可用API端点
"""
import requests
import json
import time

BASE_URL = "http://localhost:8080"

def test_all_endpoints():
    print("="*60)
    print("审计系统 - 全面API端点测试")
    print("="*60)
    
    endpoints_to_test = [
        # 系统接口
        {"method": "GET", "path": "/", "requires_auth": False},
        {"method": "GET", "path": "/health", "requires_auth": False},
        {"method": "GET", "path": "/health/detailed", "requires_auth": False},
        {"method": "GET", "path": "/health/ready", "requires_auth": False},
        {"method": "GET", "path": "/health/live", "requires_auth": False},
        {"method": "GET", "path": "/monitoring", "requires_auth": False},
        {"method": "GET", "path": "/services", "requires_auth": False},
        {"method": "GET", "path": "/docs", "requires_auth": False},
        
        # 认证接口
        {"method": "POST", "path": "/api/v1/auth/register", "requires_auth": False, "data": {"username": f"test_{int(time.time())}", "email": f"test_{int(time.time())}@test.com", "password": "Test123!"}},
        {"method": "POST", "path": "/api/v1/auth/login", "requires_auth": False, "data": {"username": "testuser_quick", "password": "TestPassword123!"}},
        {"method": "POST", "path": "/api/v1/auth/logout", "requires_auth": True},
        
        # AI相关接口
        {"method": "GET", "path": "/api/ai/analyze", "requires_auth": True},
        {"method": "POST", "path": "/api/ai/analyze", "requires_auth": True, "data": {"project_name": "test", "audit_target": "test", "audit_period": "test"}},
        {"method": "GET", "path": "/api/ai/chat/create-session", "requires_auth": True},
        {"method": "POST", "path": "/api/ai/chat/create-session", "requires_auth": True, "data": {"project_name": "test", "audit_target": "test", "audit_period": "test"}},
        {"method": "GET", "path": "/api/ai/chat/message", "requires_auth": True},
        
        # 其他可能存在的接口
        {"method": "GET", "path": "/api/user/profile", "requires_auth": True},
        {"method": "GET", "path": "/api/v1/user/profile", "requires_auth": True},
        {"method": "GET", "path": "/api/documents", "requires_auth": True},
        {"method": "GET", "path": "/api/knowledge", "requires_auth": True},
    ]
    
    # 首先获取一个有效的token
    print("\n1. 获取访问令牌...")
    access_token = None
    
    login_data = {"username": "testuser_quick", "password": "TestPassword123!"}
    try:
        resp = requests.post(f"{BASE_URL}/api/v1/auth/login", json=login_data, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            access_token = data.get("access_token")
            if access_token:
                print(f"✅ 获取到令牌: {access_token[:30]}...")
            else:
                print("❌ 未返回令牌")
        else:
            print(f"❌ 登录失败: {resp.status_code}")
    except Exception as e:
        print(f"登录异常: {str(e)}")
    
    results = []
    
    for endpoint in endpoints_to_test:
        method = endpoint["method"]
        path = endpoint["path"]
        requires_auth = endpoint.get("requires_auth", False)
        data = endpoint.get("data", None)
        
        print(f"\n测试: {method} {path}")
        
        headers = {}
        if requires_auth and access_token:
            headers["Authorization"] = f"Bearer {access_token}"
        
        url = f"{BASE_URL}{path}"
        
        try:
            if method == "GET":
                resp = requests.get(url, headers=headers, timeout=10)
            elif method == "POST":
                if data:
                    headers["Content-Type"] = "application/json"
                    resp = requests.post(url, json=data, headers=headers, timeout=10)
                else:
                    resp = requests.post(url, headers=headers, timeout=10)
            else:
                resp = requests.get(url, headers=headers, timeout=10)  # 默认GET
            
            print(f"  状态码: {resp.status_code}")
            
            if resp.status_code == 200:
                try:
                    response_data = resp.json()
                    print(f"  响应: {json.dumps(response_data, ensure_ascii=False, indent=2)[:300]}...")
                    results.append((path, True, resp.status_code))
                except:
                    print(f"  响应: {resp.text[:200]}")
                    results.append((path, True, resp.status_code))
            elif resp.status_code == 401:
                print(f"  需要认证")
                results.append((path, False, resp.status_code))
            elif resp.status_code == 404:
                print(f"  接口不存在")
                results.append((path, False, resp.status_code))
            else:
                print(f"  响应: {resp.text[:200]}")
                results.append((path, False, resp.status_code))
                
        except requests.exceptions.ConnectionError:
            print(f"  无法连接到服务器")
            results.append((path, False, "连接错误"))
        except Exception as e:
            print(f"  错误: {str(e)}")
            results.append((path, False, "异常"))
    
    # 打印测试总结
    print("\n" + "="*60)
    print("测试总结")
    print("="*60)
    
    successful = []
    failed = []
    
    for path, success, status in results:
        if success:
            successful.append((path, status))
        else:
            failed.append((path, status))
    
    print(f"\n✅ 成功 ({len(successful)}个):")
    for path, status in successful:
        print(f"  {path} - 状态码: {status}")
    
    print(f"\n❌ 失败 ({len(failed)}个):")
    for path, status in failed:
        print(f"  {path} - 状态码: {status}")
    
    print(f"\n总计: {len(successful)}个通过, {len(failed)}个失败")
    
    # 计算核心功能可用性
    core_endpoints = [
        "/health", 
        "/api/v1/auth/login", 
        "/api/v1/auth/register",
        "/docs"
    ]
    
    core_available = 0
    for path in core_endpoints:
        found = False
        for test_path, success, _ in results:
            if test_path == path and success:
                core_available += 1
                found = True
                break
        if not found:
            print(f"⚠️ 核心功能缺失: {path}")
    
    print(f"\n核心功能可用性: {core_available}/{len(core_endpoints)}")
    
    if core_available >= 3:
        print("✅ 系统核心功能基本可用")
        return True
    else:
        print("❌ 系统核心功能严重缺失")
        return False

if __name__ == "__main__":
    import sys
    success = test_all_endpoints()
    sys.exit(0 if success else 1)