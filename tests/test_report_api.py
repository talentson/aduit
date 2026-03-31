import requests
import json

BASE_URL = "http://localhost:4080"

print("测试报告管理API...\n")

# 1. 测试获取报告列表
print("1. 测试获取报告列表...")
try:
    response = requests.get(f"{BASE_URL}/bid-review/reports", timeout=10)
    print(f"   状态码: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"   成功! 找到 {len(data.get('data', []))} 个报告")
        print(f"   统计信息: {data.get('statistics', {})}")
    else:
        print(f"   响应: {response.text}")
except Exception as e:
    print(f"   错误: {e}")

print("\n" + "="*50 + "\n")

# 2. 测试获取统计信息
print("2. 测试获取统计信息...")
try:
    response = requests.get(f"{BASE_URL}/bid-review/reports/statistics/summary", timeout=10)
    print(f"   状态码: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"   成功! 统计信息: {json.dumps(data.get('data', {}), ensure_ascii=False, indent=6)}")
    else:
        print(f"   响应: {response.text}")
except Exception as e:
    print(f"   错误: {e}")

print("\n" + "="*50 + "\n")

# 3. 测试报告管理页面
print("3. 测试报告管理页面...")
try:
    response = requests.get(f"{BASE_URL}/bid-review/report-manager", timeout=10)
    print(f"   状态码: {response.status_code}")
    if response.status_code == 200:
        print(f"   成功! 页面大小: {len(response.content)} 字节")
    else:
        print(f"   响应: {response.text}")
except Exception as e:
    print(f"   错误: {e}")

print("\n测试完成!")
