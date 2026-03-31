import requests
import json

BASE_URL = "http://localhost:4080"

print("测试投标审查API端点...\n")

# 测试系统状态
print("1. 测试系统状态...")
try:
    response = requests.get(f"{BASE_URL}/bid-review/system/status", timeout=10)
    print(f"   状态码: {response.status_code}")
    if response.status_code == 200:
        print(f"   响应: {json.dumps(response.json(), ensure_ascii=False, indent=6)}")
    else:
        print(f"   响应: {response.text}")
except Exception as e:
    print(f"   错误: {e}")

print("\n" + "="*50 + "\n")

# 测试所有可能的路径前缀
print("2. 测试可能的路径前缀...")
prefixes = ["/bid-review", "/api/bid-review", ""]

for prefix in prefixes:
    print(f"\n   测试前缀: {prefix}")
    try:
        response = requests.get(f"{BASE_URL}{prefix}/system/status", timeout=5)
        print(f"   {prefix}/system/status -> {response.status_code}")
    except Exception as e:
        print(f"   {prefix}/system/status -> 错误: {e}")
