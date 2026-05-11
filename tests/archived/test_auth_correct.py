#!/usr/bin/env python3
"""
认证接口测试 - 使用正确的API路径
"""
import requests
import json
import sys
import time

BASE_URL = "http://localhost:8080"

def test_auth_correct():
    print("=" * 60)
    print("审计系统 - 认证接口测试 (正确的API路径)")
    print("=" * 60)
    
    results = []
    
    # 生成唯一测试用户
    timestamp = int(time.time())
    test_user = f"testuser_{timestamp}"
    test_email = f"{test_user}@test.com"
    test_pass = "TestPassword123!"
    
    print(f"测试用户: {test_user}")
    print(f"测试邮箱: {test_email}")
    
    # 1. 测试用户注册 - 使用正确的路径
    print("\n[测试 1/5] 测试用户注册接口...")
    try:
        register_url = f"{BASE_URL}/api/v1/auth/register"
        register_data = {
            "username": test_user,
            "email": test_email,
            "password": test_pass
        }
        
        print(f"请求URL: {register_url}")
        print(f"请求数据: {json.dumps(register_data, ensure_ascii=False)}")
        
        response = requests.post(register_url, json=register_data, timeout=10)
        print(f"状态码: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print(f"响应数据: {json.dumps(data, ensure_ascii=False, indent=2)}")
            
            if data.get("success") == True:
                print("[PASS] 用户注册成功")
                results.append(("用户注册", True))
            else:
                print(f"[FAIL] 注册失败: {data.get('error', '未知错误')}")
                results.append(("用户注册", False))
        else:
            print(f"[FAIL] 注册失败，状态码: {response.status_code}")
            print(f"响应内容: {response.text[:500]}")
            results.append(("用户注册", False))
            
    except requests.exceptions.ConnectionError:
        print("[FAIL] 无法连接到服务器")
        results.append(("用户注册", False))
    except Exception as e:
        print(f"[FAIL] 发生未知错误: {str(e)}")
        results.append(("用户注册", False))
    
    # 2. 测试用户登录
    print("\n[测试 2/5] 测试用户登录接口...")
    access_token = None
    try:
        login_url = f"{BASE_URL}/api/v1/auth/login"
        login_data = {
            "username": test_user,
            "password": test_pass
        }
        
        print(f"请求URL: {login_url}")
        print(f"请求数据: {json.dumps(login_data, ensure_ascii=False)}")
        
        response = requests.post(login_url, json=login_data, timeout=10)
        print(f"状态码: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print(f"响应数据: {json.dumps(data, ensure_ascii=False, indent=2)}")
            
            access_token = data.get("access_token")
            if access_token:
                print("[PASS] 用户登录成功，获取到token")
                print(f"token预览: {access_token[:30]}...")
                results.append(("用户登录", True))
            else:
                print("[FAIL] 登录成功但未返回token")
                results.append(("用户登录", False))
        else:
            print(f"[FAIL] 登录失败，状态码: {response.status_code}")
            print(f"响应内容: {response.text[:500]}")
            results.append(("用户登录", False))
            
    except requests.exceptions.ConnectionError:
        print("[FAIL] 无法连接到服务器")
        results.append(("用户登录", False))
    except Exception as e:
        print(f"[FAIL] 发生未知错误: {str(e)}")
        results.append(("用户登录", False))
    
    # 3. 测试受保护端点
    print("\n[测试 3/5] 测试受保护端点...")
    if access_token:
        headers = {"Authorization": f"Bearer {access_token}"}
        
        # 测试几个可能的受保护端点
        test_endpoints = [
            "/api/v1/user/profile",
            "/api/v1/user/info",
            "/api/user/profile"
        ]
        
        protected_access = False
        for endpoint in test_endpoints:
            try:
                url = f"{BASE_URL}{endpoint}"
                print(f"测试端点: {url}")
                
                response = requests.get(url, headers=headers, timeout=5)
                print(f"状态码: {response.status_code}")
                
                if response.status_code == 200:
                    print(f"[PASS] 端点 {endpoint} 访问成功")
                    protected_access = True
                    break
                elif response.status_code == 401:
                    print(f"[INFO] 端点 {endpoint} 返回401 - 权限不足")
                elif response.status_code == 403:
                    print(f"[INFO] 端点 {endpoint} 返回403 - 禁止访问")
                elif response.status_code == 404:
                    print(f"[INFO] 端点 {endpoint} 返回404 - 不存在")
                else:
                    print(f"[INFO] 端点 {endpoint} 返回状态码 {response.status_code}")
                    
            except Exception as e:
                print(f"[INFO] 端点 {endpoint} 测试异常: {str(e)}")
        
        if protected_access:
            print("[PASS] 受保护端点访问测试通过")
            results.append(("受保护端点", True))
        else:
            print("[WARN] 未找到可访问的受保护端点")
            results.append(("受保护端点", False))
    else:
        print("[SKIP] 无有效token，跳过受保护端点测试")
        results.append(("受保护端点", False))
    
    # 4. 测试用户登出
    print("\n[测试 4/5] 测试用户登出接口...")
    if access_token:
        try:
            logout_url = f"{BASE_URL}/api/v1/auth/logout"
            headers = {"Authorization": f"Bearer {access_token}"}
            
            print(f"请求URL: {logout_url}")
            
            response = requests.post(logout_url, headers=headers, timeout=10)
            print(f"状态码: {response.status_code}")
            
            if response.status_code == 200:
                data = response.json()
                print(f"响应数据: {json.dumps(data, ensure_ascii=False, indent=2)}")
                
                if data.get("success") == True:
                    print("[PASS] 用户登出成功")
                    results.append(("用户登出", True))
                else:
                    print(f"[FAIL] 登出失败: {data.get('error', '未知错误')}")
                    results.append(("用户登出", False))
            else:
                print(f"[INFO] 登出状态码: {response.status_code}")
                results.append(("用户登出", False))
                
        except Exception as e:
            print(f"[INFO] 登出测试异常: {str(e)}")
            results.append(("用户登出", False))
    else:
        print("[SKIP] 无有效token，跳过登出测试")
        results.append(("用户登出", False))
    
    # 5. 测试无效凭据
    print("\n[测试 5/5] 测试无效凭据登录...")
    try:
        login_url = f"{BASE_URL}/api/v1/auth/login"
        invalid_data = {
            "username": "invalid_user_nonexistent",
            "password": "WrongPassword123!"
        }
        
        print(f"请求URL: {login_url}")
        print(f"请求数据: {json.dumps(invalid_data, ensure_ascii=False)}")
        
        response = requests.post(login_url, json=invalid_data, timeout=10)
        print(f"状态码: {response.status_code}")
        
        # 无效凭据应该返回错误状态码
        if response.status_code in [401, 400, 422]:
            data = response.json()
            print(f"响应数据: {json.dumps(data, ensure_ascii=False, indent=2)}")
            
            if data.get("success") == False:
                print("[PASS] 无效凭据正确处理")
                results.append(("无效凭据处理", True))
            else:
                print("[WARN] 无效凭据返回success=true")
                results.append(("无效凭据处理", False))
        else:
            print(f"[INFO] 无效凭据返回状态码: {response.status_code}")
            results.append(("无效凭据处理", False))
            
    except Exception as e:
        print(f"[INFO] 无效凭据测试异常: {str(e)}")
        results.append(("无效凭据处理", False))
    
    # 打印测试总结
    print("\n" + "=" * 60)
    print("测试总结")
    print("=" * 60)
    
    passed = 0
    failed = 0
    
    for test_name, result in results:
        if result:
            passed += 1
            print(f"[PASS] {test_name}: 通过")
        else:
            failed += 1
            print(f"[FAIL] {test_name}: 失败")
    
    print(f"\n总计: {passed}个通过, {failed}个失败")
    
    if failed == 0:
        print("\n[PASS] 认证接口测试全部通过")
        return True
    else:
        print("\n[FAIL] 认证接口测试失败")
        return False

if __name__ == "__main__":
    try:
        success = test_auth_correct()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n测试被中断")
        sys.exit(1)
    except Exception as e:
        print(f"\n测试发生异常: {str(e)}")
        sys.exit(1)