import requests
import json
import time

# 生成唯一用户名
timestamp = int(time.time())
username = f"testuser_{timestamp}"
email = f"{username}@test.com"
password = "TestPassword123!"

print(f"测试用户: {username}")
print(f"测试邮箱: {email}")

# 1. 测试注册
print("\n1. 测试用户注册...")
register_url = "http://localhost:8080/api/v1/auth/register"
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
        # 可能是用户名已存在，尝试使用不同用户名
        username = f"testuser_{timestamp}_2"
        email = f"{username}@test.com"
        register_data = {
            "username": username,
            "email": email,
            "password": password
        }
        resp = requests.post(register_url, json=register_data, timeout=10)
        print(f"重试注册状态码: {resp.status_code}")
        print(f"重试响应: {resp.text}")
except Exception as e:
    print(f"注册异常: {str(e)}")

# 2. 测试登录
print("\n2. 测试用户登录...")
login_url = "http://localhost:8080/api/v1/auth/login"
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
            print(f"获取到access_token: {access_token[:30]}...")
    else:
        print(f"登录失败: {resp.text}")
except Exception as e:
    print(f"登录异常: {str(e)}")

# 3. 测试无效凭据
print("\n3. 测试无效凭据登录...")
invalid_data = {
    "username": "invalid_user_nonexistent",
    "password": "WrongPassword123!"
}

try:
    resp = requests.post(login_url, json=invalid_data, timeout=10)
    print(f"无效登录状态码: {resp.status_code}")
    
    if resp.status_code in [401, 400, 422]:
        print(f"无效凭据正确处理: {resp.text}")
    else:
        print(f"无效凭据响应: {resp.text}")
except Exception as e:
    print(f"无效凭据测试异常: {str(e)}")

print("\n认证接口测试完成")