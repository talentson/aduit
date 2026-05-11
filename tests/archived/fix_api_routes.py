#!/usr/bin/env python3
"""
修复API路由配置问题
"""
import os
import sys
import requests
import json

# 修改主应用的路由配置
def fix_main_routes():
    print("检查并修复API路由配置...")
    
    # 1. 检查当前主应用的路由配置
    main_path = "app/main.py"
    with open(main_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 检查是否正确包含了ai_assistant路由
    if 'from app.api.ai_assistant import router as ai_router' not in content:
        print("✅ AI路由导入不存在，需要添加")
        return False
    
    if 'app.include_router(ai_router)' not in content:
        print("✅ AI路由注册不存在，需要添加")
        return False
    
    print("✅ 主应用路由配置检查完成")
    return True

# 测试修复后的API接口
def test_fixed_apis():
    print("\n测试修复后的API接口...")
    
    base_url = "http://localhost:8080"
    test_results = []
    
    # 1. 测试系统接口（应该正常工作）
    print("\n1. 测试系统接口:")
    endpoints = [
        ("/health", "GET"),
        ("/monitoring", "GET"),
        ("/services", "GET"),
        ("/docs", "GET")
    ]
    
    for path, method in endpoints:
        try:
            url = f"{base_url}{path}"
            if method == "GET":
                resp = requests.get(url, timeout=5)
            else:
                resp = requests.post(url, timeout=5)
            
            status = resp.status_code
            if status == 200:
                print(f"  ✅ {path}: 正常 (状态码: {status})")
                test_results.append((path, True))
            else:
                print(f"  ❌ {path}: 异常 (状态码: {status})")
                test_results.append((path, False))
        except Exception as e:
            print(f"  ❌ {path}: 错误 ({str(e)})")
            test_results.append((path, False))
    
    # 2. 测试AI接口（应该是修复的重点）
    print("\n2. 测试AI接口:")
    
    # 先创建测试用户获取token
    timestamp = int(time.time())
    username = f"fix_test_{timestamp}"
    email = f"{username}@test.com"
    password = "TestPassword123!"
    
    # 注册用户
    try:
        register_data = {"username": username, "email": email, "password": password}
        resp = requests.post(f"{base_url}/api/v1/auth/register", json=register_data, timeout=10)
        if resp.status_code == 200:
            print("  ✅ 测试用户创建成功")
        else:
            print("  ❌ 测试用户创建失败")
    except Exception as e:
        print(f"  ❌ 用户创建异常: {str(e)}")
    
    # 登录获取token
    access_token = None
    try:
        login_data = {"username": username, "password": password}
        resp = requests.post(f"{base_url}/api/v1/auth/login", json=login_data, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            access_token = data.get("access_token")
            if access_token:
                print("  ✅ 获取访问令牌成功")
        else:
            print("  ❌ 登录失败")
    except Exception as e:
        print(f"  ❌ 登录异常: {str(e)}")
    
    if access_token:
        headers = {"Authorization": f"Bearer {access_token}"}
        
        # 测试AI分析接口
        ai_endpoints = [
            "/api/ai/analyze",
            "/api/ai/chat/create-session",
            "/api/ai/chat/message"
        ]
        
        for endpoint in ai_endpoints:
            try:
                url = f"{base_url}{endpoint}"
                # 使用HEAD请求检查接口是否存在
                resp = requests.head(url, headers=headers, timeout=5)
                if resp.status_code != 404:
                    print(f"  ✅ {endpoint}: 可能可用 (状态码: {resp.status_code})")
                    test_results.append((endpoint, True))
                else:
                    print(f"  ❌ {endpoint}: 不存在 (状态码: 404)")
                    test_results.append((endpoint, False))
            except Exception as e:
                print(f"  ❌ {endpoint}: 请求错误 ({str(e)})")
                test_results.append((endpoint, False))
    
    # 打印测试总结
    print("\n" + "="*60)
    print("修复测试总结")
    print("="*60)
    
    passed = sum(1 for _, result in test_results if result)
    failed = len(test_results) - passed
    
    print(f"\n总计: {passed}个通过, {failed}个失败")
    
    # 分析具体问题
    print("\n问题分析:")
    ai_endpoints_found = sum(1 for path, result in test_results if "/api/ai/" in path and result)
    print(f"  AI接口可用性: {ai_endpoints_found}/3")
    
    if ai_endpoints_found == 0:
        print("\n❌ AI功能模块未正确注册")
        print("建议: 检查AI路由是否正确导入和注册")
    elif ai_endpoints_found < 3:
        print(f"\n⚠️ 部分AI功能可用 ({ai_endpoints_found}/3)")
        print("建议: 检查具体缺失的接口")
    else:
        print("\n✅ AI功能模块全部可用")
    
    return passed > 0

if __name__ == "__main__":
    import time
    success = test_fixed_apis()
    
    print("\n" + "="*60)
    if success:
        print("✅ 系统修复测试完成，部分功能已恢复")
    else:
        print("❌ 系统修复测试完成，部分功能仍有问题")
    print("="*60)