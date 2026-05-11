#!/usr/bin/env python3
"""
测试正确的AI接口路径
"""
import requests
import json
import time
import tempfile
import os

BASE_URL = "http://localhost:8080"

def test_ai_correct():
    print("测试AI接口 - 使用正确路径...")
    
    # 1. 创建新用户并获取token
    timestamp = int(time.time())
    username = f"ai_correct_user_{timestamp}"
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
            print(f"响应: {resp.text}")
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
            print(f"响应: {resp.text}")
            return False
    except Exception as e:
        print(f"登录异常: {str(e)}")
        return False
    
    if not access_token:
        print("无法获取token")
        return False
    
    headers = {"Authorization": f"Bearer {access_token}"}
    
    # 2. 测试AI分析接口 - 使用正确的路径
    print("\n测试AI分析接口...")
    ai_url = f"{BASE_URL}/api/ai/analyze"
    print(f"使用路径: {ai_url}")
    
    # 创建测试数据
    data = {
        "project_name": "测试审计项目",
        "audit_target": "测试公司",
        "audit_period": "2026年第一季度",
        "audit_type": "general"
    }
    
    # 创建临时测试文件
    with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8') as f:
        f.write("""
        测试审计文档内容：
        2026年第一季度财务报表分析
        
        收入: 1000万元
        支出: 800万元
        利润: 200万元
        
        发现的问题：
        1. 会议费支出过高，达到200万元
        2. 部分支出缺乏有效凭证
        3. 建议进一步核实会议费合理性
        """)
        temp_file = f.name
    
    try:
        with open(temp_file, 'rb') as file:
            files = {'files': file}
            print(f"发送请求到: {ai_url}")
            print(f"请求数据: {data}")
            
            resp = requests.post(ai_url, data=data, files=files, headers=headers, timeout=30)
            print(f"状态码: {resp.status_code}")
            
            if resp.status_code == 200:
                resp_data = resp.json()
                print(f"✅ AI接口响应成功!")
                print(f"响应数据: {json.dumps(resp_data, ensure_ascii=False, indent=2)[:500]}...")
                return True
            elif resp.status_code == 422:
                print(f"参数验证错误: {resp.text[:500]}")
            elif resp.status_code == 404:
                print(f"接口未找到: {resp.text[:200]}")
            else:
                print(f"其他错误 ({resp.status_code}): {resp.text[:500]}")
                return False
    except requests.exceptions.Timeout:
        print("请求超时 (30秒)")
        return False
    except Exception as e:
        print(f"请求异常: {str(e)}")
        return False
    finally:
        # 清理临时文件
        if os.path.exists(temp_file):
            os.unlink(temp_file)
    
    return False

if __name__ == "__main__":
    result = test_ai_correct()
    if result:
        print("\n✅ AI接口测试成功")
    else:
        print("\n❌ AI接口测试失败")