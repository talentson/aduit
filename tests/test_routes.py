import requests

BASE_URL = "http://localhost:4080"

print("测试可能的路由路径...\n")

possible_paths = [
    "/bid-review/reports",
    "/api/bid-review/reports",
    "/bid-review/report-manager",
    "/api/bid-review/report-manager",
    "/docs",
    "/health",
    "/bid-review"
]

for path in possible_paths:
    try:
        response = requests.get(f"{BASE_URL}{path}", timeout=5)
        print(f"{path:40} -> {response.status_code}")
    except Exception as e:
        print(f"{path:40} -> 错误: {e}")
