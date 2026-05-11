#!/usr/bin/env python3
"""
简单的AI助手接口测试
"""
import requests
import json
import time

BASE_URL = "http://localhost:8080"

def test_ai_interfaces():
    print("测试AI助手接口...")
    
    # 1. 首先获取token
    print("\n1. 获取访问token...")
    login_url = f"{BASE_URL}/api/v1/auth/login"
    login_data = {
        "username": "testuser_quick",
        "password": "TestPassword123!"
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
    
    # 2. 测试AI智能分析接口
    print("\n2. 测试AI智能分析接口...")
    ai_urls = [
        "/api/ai/analyze",
        "/api/v1/ai/analyze",
        "/ai/analyze"
    ]
    
    ai_found = False
    for ai_url in ai_urls:
        url = f"{BASE_URL}{ai_url}"
        print(f"测试: {url}")
        
        try:
            # 创建简单的测试数据
            data = {
                "project_name": "测试审计项目",
                "audit_target": "测试公司",
                "audit_period": "2026年第一季度",
                "audit_type": "general"
            }
            
            # 创建测试文件
            import tempfile
            with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8') as f:
                f.write("测试审计文档内容：2026年第一季度财务报表分析")
                temp_file = f.name
            
            with open(temp_file, 'rb') as file:
                files = {'files': file}
                resp = requests.post(url, data=data, files=files, headers=headers, timeout=15)
            
            import os
            os.unlink(temp_file)
            
            print(f"状态码: {resp.status_code}")
            
            if resp.status_code == 200:
                data = resp.json()
                print(f"响应: {json.dumps(data, ensure_ascii=False, indent=2)}")
                print(f"✅ 找到AI接口: {ai_url}")
                ai_found = True
                break
            elif resp.status_code == 422:
                print(f"参数验证错误: {resp.text[:200]}")
            elif resp.status_code == 404:
                print("接口不存在")
            else:
                print(f"其他错误: {resp.status_code} - {resp.text[:200]}")
        except Exception as e:
            print(f"请求异常: {str(e)}")
    
    if not ai_found:
        print("❌ 未找到可用的AI智能分析接口")
    
    # 3. 测试聊天会话接口
    print("\n3. 测试聊天会话接口...")
    chat_urls = [
        "/api/ai/chat/create-session",
        "/api/v1/ai/chat/create-session",
        "/ai/chat/create-session"
    ]
    
    chat_found = False
    session_id = None
    for chat_url in chat_urls:
        url = f"{BASE_URL}{chat_url}"
        print(f"测试: {url}")
        
        try:
            data = {
                "project_name": "测试审计项目",
                "audit_target": "测试公司",
                "audit_period": "2026年第一季度"
            }
            
            resp = requests.post(url, json=data, headers=headers, timeout=10)
            print(f"状态码: {resp.status_code}")
            
            if resp.status_code == 200:
                resp_data = resp.json()
                print(f"响应: {json.dumps(resp_data, ensure_ascii=False, indent=2)}")
                
                # 尝试提取session_id
                if isinstance(resp_data, dict):
                    session_data = resp_data.get("data", {})
                    session_id = session_data.get("session_id")
                    if not session_id and isinstance(resp_data.get("data"), str):
                        session_id = resp_data.get("data")
                
                if session_id:
                    print(f"✅ 找到聊天接口: {chat_url}, session_id: {session_id}")
                    chat_found = True
                    break
            elif resp.status_code == 422:
                print(f"参数验证错误: {resp.text[:200]}")
            elif resp.status_code == 404:
                print("接口不存在")
            else:
                print(f"其他错误: {resp.status_code} - {resp.text[:200]}")
        except Exception as e:
            print(f"请求异常: {str(e)}")
    
    if not chat_found:
        print("❌ 未找到可用的聊天会话接口")
    
    # 4. 测试发送消息接口（如果有session_id）
    if session_id:
        print("\n4. 测试发送消息接口...")
        message_urls = [
            "/api/ai/chat/message",
            "/api/v1/ai/chat/message",
            "/ai/chat/message"
        ]
        
        message_found = False
        for message_url in message_urls:
            url = f"{BASE_URL}{message_url}"
            print(f"测试: {url}")
            
            try:
                data = {
                    "session_id": session_id,
                    "message": "请帮我分析这个审计项目中的主要风险点"
                }
                
                resp = requests.post(url, json=data, headers=headers, timeout=10)
                print(f"状态码: {resp.status_code}")
                
                if resp.status_code == 200:
                    resp_data = resp.json()
                    print(f"响应: {json.dumps(resp_data, ensure_ascii=False, indent=2)}")
                    print(f"✅ 找到消息接口: {message_url}")
                    message_found = True
                    break
                elif resp.status_code == 422:
                    print(f"参数验证错误: {resp.text[:200]}")
                elif resp.status_code == 404:
                    print("接口不存在")
                else:
                    print(f"其他错误: {resp.status_code} - {resp.text[:200]}")
            except Exception as e:
                print(f"请求异常: {str(e)}")
        
        if not message_found:
            print("❌ 未找到可用的发送消息接口")
    
    print("\n" + "="*60)
    print("AI助手接口测试完成")
    print("="*60)
    
    return ai_found or chat_found

if __name__ == "__main__":
    test_ai_interfaces()