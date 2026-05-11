import requests
import json

# 测试认证接口
url = "http://localhost:8080/api/v1/auth/register"
data = {
    "username": "testuser_quick",
    "email": "testuser_quick@test.com",
    "password": "TestPassword123!"
}

print(f"测试URL: {url}")
print(f"请求数据: {json.dumps(data, ensure_ascii=False)}")

try:
    response = requests.post(url, json=data, timeout=10)
    print(f"状态码: {response.status_code}")
    print(f"响应内容: {response.text}")
except Exception as e:
    print(f"错误: {str(e)}")