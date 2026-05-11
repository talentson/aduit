import requests
import json

BASE_URL = "http://localhost:8080"

def check_api_status():
    print("检查API状态...")
    
    # 1. 检查健康状态
    print("\n1. 健康检查:")
    try:
        resp = requests.get(f"{BASE_URL}/health", timeout=5)
        print(f"  状态码: {resp.status_code}")
        if resp.status_code == 200:
            print(f"  响应: {resp.text[:200]}")
    except Exception as e:
        print(f"  错误: {str(e)}")
    
    # 2. 检查API信息
    print("\n2. API信息:")
    try:
        resp = requests.get(f"{BASE_URL}/api", timeout=5)
        print(f"  状态码: {resp.status_code}")
        if resp.status_code == 200:
            data = resp.json()
            print(f"  响应: {json.dumps(data, ensure_ascii=False, indent=2)}")
    except Exception as e:
        print(f"  错误: {str(e)}")
    
    # 3. 检查Swagger文档
    print("\n3. Swagger文档:")
    try:
        resp = requests.get(f"{BASE_URL}/docs", timeout=5)
        print(f"  状态码: {resp.status_code}")
        if resp.status_code == 200:
            print("  Swagger文档可访问")
    except Exception as e:
        print(f"  错误: {str(e)}")
    
    # 4. 检查AI接口是否存在
    print("\n4. AI接口检查:")
    ai_endpoints = [
        "/api/ai/analyze",
        "/api/ai/chat/create-session",
        "/api/ai/chat/message"
    ]
    
    for endpoint in ai_endpoints:
        try:
            resp = requests.get(f"{BASE_URL}{endpoint}", timeout=5)
            print(f"  {endpoint}: 状态码 {resp.status_code}")
        except Exception as e:
            print(f"  {endpoint}: 错误 {str(e)}")
    
    # 5. 检查服务列表
    print("\n5. 服务列表:")
    try:
        resp = requests.get(f"{BASE_URL}/services", timeout=5)
        print(f"  状态码: {resp.status_code}")
        if resp.status_code == 200:
            data = resp.json()
            print(f"  注册服务数量: {len(data)}")
            for service_name, service_info in data.items():
                print(f"    - {service_name}: {service_info.get('status', 'unknown')}")
    except Exception as e:
        print(f"  错误: {str(e)}")

if __name__ == "__main__":
    check_api_status()