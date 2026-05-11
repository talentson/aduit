#!/usr/bin/env python3
"""
简单测试AI接口
"""
import requests
import json
import time

BASE_URL = "http://localhost:8080"

def test_ai_interface():
    print("测试AI接口...")
    
    # 1. 创建新用户并获取token
    timestamp = int(time.time())
    username = f"ai_test_user_{timestamp}"
    email = f"{username}@test.com"
    password = "TestPassword123!"
    
    print(f"创建测试用户: {username}")
    
    # 注册用户
    register_url = f"{BASE_URL}/api/v1/auth/register"
    register_data = {
        "username": username,
        "email": email,
        "password": password
    }
    
    try:
        resp = requests.post(register_url, json=register_data, timeout=10)
        if resp.status_code != 200:
            print(f"注册失败: {resp.status_code}")
            return False
    except Exception as e:
        print(f"注册异常: {str(e)}")
        return False
    
    # 登录获取token
    login_url = f"{BASE_URL}/api/v1/auth/login"
    login_data = {
        "username": username,
        "password": password
    }
    
    access_token = None
    try:
        resp = requests.post(login_url, json=login_data, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            access_token = data.get("access_token")
            print(f"获取到token: {access_token[:30]}...")
        else:
            print(f"登录失败: {resp.status_code}")
            return False
    except Exception as e:
        print(f"登录异常: {str(e)}")
        return False
    
    if not access_token:
        print("无法获取token")
        return False
    
    headers = {"Authorization": f"Bearer {access_token}"}
    
    # 2. 测试AI分析接口
    print("\n测试AI分析接口...")
    
    # 先测试各种可能的接口路径
    ai_paths = [
        "/api/ai/analyze",
        "/api/v1/ai/analyze",
        "/ai/analyze",
        "/v1/ai/analyze"
    ]
    
    for path in ai_paths:
        url = f"{BASE_URL}{path}"
        print(f"\n测试路径: {url}")
        
        try:
            # 简单的GET请求测试接口是否存在
            resp = requests.get(url, headers=headers, timeout=5)
            print(f"GET状态码: {resp.status_code}")
            
            # 尝试POST请求
            test_data = {
                "project_name": "测试项目",
                "audit_target": "测试公司",
                "audit_period": "2026Q1"
            }
            
            # 创建临时测试文件
            import tempfile
            with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8') as f:
                f.write("测试审计文档")
                temp_file = f.name
            
            try:
                with open(temp_file, 'rb') as file:
                    files = {'files': file}
                    resp = requests.post(url, data=test_data, files=files, headers=headers, timeout=15)
                    print(f"POST状态码: {resp.status_code}")
                    
                    if resp.status_code == 200:
                        print(f"✅ 找到AI接口: {path}")
                        print(f"响应: {resp.text[:500]}")
                        return True
                    elif resp.status_code in [400, 422]:
                        print(f"参数问题: {resp.text[:200]}")
                    elif resp.status_code == 404:
                        print("接口不存在")
                    else:
                        print(f"其他错误: {resp.status_code}")
            finally:
                import os
                if os.path.exists(temp_file):
                    os.unlink(temp_file)
                    
        except Exception as e:
            print(f"请求异常: {str(e)}")
    
    print("\n❌ 未找到可用的AI分析接口")
    return False

if __name__ == "__main__":
    result = test_ai_interface()
    if result:
        print("\n✅ AI接口测试成功")
    else:
        print("\n❌ AI接口测试失败")