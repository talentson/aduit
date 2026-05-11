"""
系统启动和验证脚本
"""

import requests
import time

def check_backend():
    """检查后端服务"""
    try:
        response = requests.get("http://localhost:8081/health", timeout=5)
        return response.status_code == 200
    except:
        return False

def check_api():
    """检查API接口"""
    try:
        response = requests.post(
            "http://localhost:8081/api/v1/auth/login",
            json={"username": "testuser_quick", "password": "TestPass123!"},
            timeout=5
        )
        return response.status_code == 200
    except:
        return False

def check_frontend():
    """检查前端页面"""
    try:
        response = requests.get("http://localhost:8081/", timeout=5)
        return "审计系统" in response.text
    except:
        return False

def main():
    print("=" * 60)
    print("系统验证")
    print("=" * 60)
    
    # 检查后端
    print("\n1. 检查后端服务...")
    if check_backend():
        print("   [OK] 后端服务正常")
    else:
        print("   [WARN] 后端健康检查失败（可能需要认证）")
    
    # 检查API
    print("\n2. 检查API接口...")
    if check_api():
        print("   [OK] API接口正常")
        print("   [OK] 登录成功")
    else:
        print("   [FAIL] API接口异常")
    
    # 检查前端
    print("\n3. 检查前端页面...")
    if check_frontend():
        print("   [OK] 前端页面正常")
    else:
        print("   [FAIL] 前端页面异常")
    
    print("\n" + "=" * 60)
    print("访问地址: http://localhost:8081")
    print("登录账号: testuser_quick")
    print("登录密码: TestPass123!")
    print("=" * 60)

if __name__ == "__main__":
    main()
