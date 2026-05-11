import requests
import json
import time

BASE_URL = "http://localhost:8080"

def test_authentication():
    print("=== 认证接口测试 ===")
    
    # 生成唯一测试用户
    timestamp = int(time.time())
    test_user = f"testuser_{timestamp}"
    test_email = f"{test_user}@test.com"
    test_pass = "TestPassword123!"
    
    print(f"测试用户: {test_user}")
    print(f"测试邮箱: {test_email}")
    
    # 1. 测试用户注册
    print("\n1. 测试用户注册...")
    try:
        register_data = {
            "username": test_user,
            "email": test_email,
            "password": test_pass
        }
        
        response = requests.post(
            f"{BASE_URL}/auth/register",
            json=register_data,
            timeout=10
        )
        
        print(f"状态码: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print(f"响应: {json.dumps(data, ensure_ascii=False, indent=2)}")
            
            if data.get("success") == True:
                print("结果: 注册成功")
            else:
                print(f"结果: 注册失败 - {data.get('error', '未知错误')}")
        else:
            print(f"结果: 注册失败，状态码 {response.status_code}")
            print(f"响应内容: {response.text}")
            
    except Exception as e:
        print(f"异常: {str(e)}")
    
    # 2. 测试用户登录
    print("\n2. 测试用户登录...")
    try:
        login_data = {
            "username": test_user,
            "password": test_pass
        }
        
        response = requests.post(
            f"{BASE_URL}/auth/login",
            json=login_data,
            timeout=10
        )
        
        print(f"状态码: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print(f"响应: {json.dumps(data, ensure_ascii=False, indent=2)}")
            
            access_token = data.get("access_token")
            if access_token:
                print(f"结果: 登录成功，获取到token")
                print(f"token预览: {access_token[:30]}...")
                
                # 3. 测试受保护端点
                print("\n3. 测试受保护端点...")
                headers = {"Authorization": f"Bearer {access_token}"}
                
                # 测试几个可能的端点
                endpoints = ["/api/user/profile", "/api/user/info", "/user/profile", "/api/me"]
                
                for endpoint in endpoints:
                    try:
                        resp = requests.get(f"{BASE_URL}{endpoint}", headers=headers, timeout=5)
                        print(f"端点 {endpoint}: 状态码 {resp.status_code}")
                        if resp.status_code == 200:
                            print(f"  成功访问!")
                            break
                    except:
                        continue
            else:
                print("结果: 登录成功但未返回token")
        else:
            print(f"结果: 登录失败，状态码 {response.status_code}")
            print(f"响应内容: {response.text}")
            
    except Exception as e:
        print(f"异常: {str(e)}")
    
    # 4. 测试无效凭据
    print("\n4. 测试无效凭据...")
    try:
        invalid_data = {
            "username": "invalid_user_nonexistent",
            "password": "WrongPassword123!"
        }
        
        response = requests.post(
            f"{BASE_URL}/auth/login",
            json=invalid_data,
            timeout=10
        )
        
        print(f"状态码: {response.status_code}")
        
        if response.status_code in [401, 400, 422]:
            data = response.json()
            print(f"响应: {json.dumps(data, ensure_ascii=False, indent=2)}")
            print(f"结果: 无效凭据正确处理")
        else:
            print(f"结果: 状态码 {response.status_code}")
            print(f"响应内容: {response.text}")
            
    except Exception as e:
        print(f"异常: {str(e)}")
    
    print("\n=== 认证测试完成 ===")

if __name__ == "__main__":
    test_authentication()