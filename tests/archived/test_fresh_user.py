import requests
import json
import time

BASE_URL = "http://localhost:8080"

def test_fresh_user():
    print("创建并测试全新用户...")
    
    # 生成唯一用户名
    timestamp = int(time.time())
    username = f"fresh_user_{timestamp}"
    email = f"{username}@test.com"
    password = "TestPassword123!"
    
    print(f"用户名: {username}")
    print(f"邮箱: {email}")
    
    # 1. 注册用户
    print("\n1. 注册用户...")
    register_url = f"{BASE_URL}/api/v1/auth/register"
    register_data = {
        "username": username,
        "email": email,
        "password": password
    }
    
    try:
        resp = requests.post(register_url, json=register_data, timeout=10)
        print(f"注册状态码: {resp.status_code}")
        
        if resp.status_code == 200:
            data = resp.json()
            print(f"注册成功: {json.dumps(data, ensure_ascii=False, indent=2)}")
        else:
            print(f"注册失败: {resp.text}")
            return False
    except Exception as e:
        print(f"注册异常: {str(e)}")
        return False
    
    # 2. 立即登录
    print("\n2. 立即登录...")
    login_url = f"{BASE_URL}/api/v1/auth/login"
    login_data = {
        "username": username,
        "password": password
    }
    
    try:
        resp = requests.post(login_url, json=login_data, timeout=10)
        print(f"登录状态码: {resp.status_code}")
        
        if resp.status_code == 200:
            data = resp.json()
            print(f"登录成功: {json.dumps(data, ensure_ascii=False, indent=2)}")
            
            access_token = data.get("access_token")
            if access_token:
                print(f"获取到token: {access_token[:30]}...")
                return True
            else:
                print("登录成功但未返回token")
                return False
        else:
            print(f"登录失败: {resp.text}")
            return False
    except Exception as e:
        print(f"登录异常: {str(e)}")
        return False

if __name__ == "__main__":
    test_fresh_user()