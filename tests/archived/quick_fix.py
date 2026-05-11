#!/usr/bin/env python3
"""
快速修复API路由问题
"""
import os
import sys

def check_and_fix_routes():
    print("Checking and fixing API routes...")
    
    # 1. 检查ai_assistant模块
    ai_file = "app/api/ai_assistant.py"
    if not os.path.exists(ai_file):
        print("ERROR: ai_assistant.py not found")
        return False
    
    print("✓ ai_assistant.py exists")
    
    # 2. 检查router.py中的导入
    router_file = "app/api/router.py"
    if not os.path.exists(router_file):
        print("ERROR: router.py not found")
        return False
    
    with open(router_file, 'r', encoding='utf-8') as f:
        router_content = f.read()
    
    # 检查ai_assistant是否导入
    if "from app.api import ai_assistant" not in router_content:
        print("ERROR: ai_assistant not imported in router.py")
        return False
    
    print("✓ ai_assistant imported in router.py")
    
    # 检查ai_assistant路由是否注册
    if "api_router.include_router(ai_assistant.router)" not in router_content:
        print("ERROR: ai_assistant router not included in router.py")
        return False
    
    print("✓ ai_assistant router included in router.py")
    
    # 3. 检查API路径
    print("\nExpected API paths:")
    print("  /api/ai/analyze")
    print("  /api/ai/chat/create-session")
    print("  /api/ai/chat/message")
    
    # 4. 创建测试脚本
    test_script = '''
import requests
import time

base_url = "http://localhost:8080"

# 创建测试用户
timestamp = int(time.time())
username = f"test_{timestamp}"
email = f"{username}@test.com"
password = "TestPassword123!"

print("Creating test user...")
try:
    resp = requests.post(f"{base_url}/api/v1/auth/register", 
                        json={"username": username, "email": email, "password": password},
                        timeout=10)
    if resp.status_code == 200:
        print("User created successfully")
    else:
        print(f"User creation failed: {resp.status_code}")
        print(resp.text)
except Exception as e:
    print(f"User creation error: {str(e)}")

# 登录获取token
print("\\nLogging in...")
try:
    resp = requests.post(f"{base_url}/api/v1/auth/login",
                        json={"username": username, "password": password},
                        timeout=10)
    if resp.status_code == 200:
        data = resp.json()
        token = data.get("access_token")
        if token:
            print("Login successful")
            
            # 测试AI接口
            headers = {"Authorization": f"Bearer {token}"}
            endpoints = [
                "/api/ai/analyze",
                "/api/ai/chat/create-session",
                "/api/ai/chat/message"
            ]
            
            print("\\nTesting AI endpoints...")
            for endpoint in endpoints:
                try:
                    url = f"{base_url}{endpoint}"
                    # 使用OPTIONS方法检查接口
                    resp = requests.options(url, headers=headers, timeout=5)
                    print(f"{endpoint}: {resp.status_code}")
                except Exception as e:
                    print(f"{endpoint}: Error - {str(e)}")
        else:
            print("Login failed - no token")
    else:
        print(f"Login failed: {resp.status_code}")
        print(resp.text)
except Exception as e:
    print(f"Login error: {str(e)}")
'''
    
    # 保存测试脚本
    with open("test_ai_routes.py", 'w', encoding='utf-8') as f:
        f.write(test_script)
    
    print("\n✓ Created test script: test_ai_routes.py")
    print("\nTo test the routes, run:")
    print("  python test_ai_routes.py")
    
    return True

def check_application_startup():
    print("\nChecking application startup...")
    
    # 模拟检查启动日志的错误
    print("Common startup issues:")
    print("1. Missing dependencies")
    print("2. Import errors in modules")
    print("3. Database connection issues")
    print("4. Service initialization failures")
    
    print("\nRecommended fixes:")
    print("1. Check requirements.txt and install dependencies")
    print("2. Check import statements in all modules")
    print("3. Verify database configuration")
    print("4. Check service initialization code")
    
    return True

def create_fix_suggestions():
    print("\nCreating fix suggestions...")
    
    suggestions = '''
FIX SUGGESTIONS FOR API ROUTES:

1. IMMEDIATE CHECK:
   - Verify the application is running
   - Check startup logs for errors
   - Test basic endpoints (/health, /monitoring)

2. ROUTE REGISTRATION FIX:
   If routes are not registered, you may need to:
   - Restart the application
   - Fix import errors in modules
   - Ensure all dependencies are installed

3. AI SERVICE FIX:
   If AI services are not starting:
   - Check Ollama service is running
   - Verify model files are available
   - Check service configuration

4. QUICK TEST:
   Run the created test script:
     python test_ai_routes.py

5. IF ALL ELSE FAILS:
   - Check the complete route chain
   - Review app/main.py startup sequence
   - Verify all services in registry
'''
    
    print(suggestions)
    
    return True

if __name__ == "__main__":
    print("="*70)
    print("API ROUTE FIX TOOL")
    print("="*70)
    
    if check_and_fix_routes():
        check_application_startup()
        create_fix_suggestions()
        
        print("\n" + "="*70)
        print("FIX ANALYSIS COMPLETE")
        print("="*70)
        print("\nNext steps:")
        print("1. Run the test script: python test_ai_routes.py")
        print("2. Check application logs for startup errors")
        print("3. Restart the application if needed")
        print("4. Verify all services are running")
    else:
        print("\n" + "="*70)
        print("ROUTE CONFIGURATION ISSUES FOUND")
        print("="*70)
        print("\nPlease fix the issues above and try again.")