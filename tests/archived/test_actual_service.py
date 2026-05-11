#!/usr/bin/env python3
"""
测试实际服务状态
"""
import subprocess
import time
import requests
import json

def test_service_startup():
    print("Testing service startup...")
    
    # 1. 检查服务是否在运行
    print("\n1. Checking if service is running...")
    try:
        resp = requests.get("http://localhost:8080/health", timeout=5)
        if resp.status_code == 200:
            print("  ✓ Service is running")
            data = resp.json()
            print(f"  Service status: {data.get('status', 'unknown')}")
            print(f"  Service version: {data.get('version', 'unknown')}")
            return True
        else:
            print(f"  ✗ Service returned status: {resp.status_code}")
            return False
    except Exception as e:
        print(f"  ✗ Cannot connect to service: {str(e)}")
        return False

def test_module_imports():
    print("\n2. Testing module imports...")
    
    test_code = """
import sys
import os

# 添加项目路径
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# 测试导入
modules_to_test = [
    "app.api.ai_assistant",
    "app.api.router",
    "app.api.gateway",
    "app.main"
]

for module_name in modules_to_test:
    try:
        __import__(module_name)
        print(f"  ✓ {module_name} imports successfully")
    except Exception as e:
        print(f"  ✗ {module_name} import failed: {str(e)[:100]}")
"""
    
    try:
        result = subprocess.run([sys.executable, "-c", test_code], 
                               capture_output=True, text=True, cwd="e:/audit", timeout=10)
        print(result.stdout)
        if result.stderr:
            print("  Errors:", result.stderr[:200])
    except Exception as e:
        print(f"  ✗ Import test failed: {str(e)}")
    
    return True

def test_routes_at_runtime():
    print("\n3. Testing routes at runtime...")
    
    # 获取系统监控信息
    try:
        resp = requests.get("http://localhost:8080/monitoring", timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            services = data.get("registry_services", {})
            print(f"  Registered services: {len(services)}")
            
            # 检查AI相关服务
            ai_services = []
            for service_name, service_info in services.items():
                if "ai" in service_name.lower() or "llm" in service_name.lower():
                    ai_services.append(service_name)
            
            if ai_services:
                print(f"  Found AI services: {ai_services}")
            else:
                print("  ✗ No AI services found in registry")
        else:
            print(f"  ✗ Monitoring failed: {resp.status_code}")
    except Exception as e:
        print(f"  ✗ Monitoring error: {str(e)}")
    
    return True

def check_application_logs():
    print("\n4. Checking application logs...")
    
    # 检查可能的日志文件
    log_files = [
        "logs/app.log",
        "app.log",
        "logs/error.log",
        "logs/startup.log"
    ]
    
    import os
    for log_file in log_files:
        if os.path.exists(log_file):
            print(f"  Found log file: {log_file}")
            try:
                # 读取最后几行
                with open(log_file, 'r', encoding='utf-8', errors='ignore') as f:
                    lines = f.readlines()[-20:]  # 最后20行
                    print(f"  Last {len(lines)} lines from {log_file}:")
                    for line in lines[-10:]:  # 显示最后10行
                        print(f"    {line.strip()}")
            except Exception as e:
                print(f"  Cannot read log file: {str(e)}")
            break
    else:
        print("  No log files found")
    
    return True

def analyze_route_problem():
    print("\n5. Analyzing route problem...")
    
    print("\n  Possible issues:")
    print("  1. API gateway not properly mounted")
    print("  2. ai_assistant module has import errors")
    print("  3. Service dependencies not met")
    print("  4. Routes not registered at startup")
    
    print("\n  Diagnostic steps:")
    print("  1. Check startup logs for errors")
    print("  2. Verify all imports succeed")
    print("  3. Test route registration")
    print("  4. Check service dependencies")
    
    return True

def create_immediate_fix():
    print("\n6. Creating immediate fix...")
    
    fix_code = """
# IMMEDIATE FIX FOR API ROUTES

# 1. First, let's check what routes are actually registered
import requests
import json

base_url = "http://localhost:8080"

# Try to get all registered routes (if there's an endpoint)
try:
    resp = requests.get(f"{base_url}/docs", timeout=5)
    if resp.status_code == 200:
        print("Swagger docs available - check http://localhost:8080/docs")
except:
    print("Cannot access docs")

# 2. Test specific endpoints
endpoints_to_test = [
    "/api/ai/analyze",
    "/api",
    "/health",
    "/monitoring"
]

print("\\nTesting endpoints:")
for endpoint in endpoints_to_test:
    try:
        resp = requests.head(f"{base_url}{endpoint}", timeout=5)
        print(f"  {endpoint}: {resp.status_code}")
    except Exception as e:
        print(f"  {endpoint}: Error - {str(e)}")
"""
    
    print("  Run this diagnostic code to understand the issue:")
    print(fix_code)
    
    return True

if __name__ == "__main__":
    print("="*70)
    print("SERVICE DIAGNOSTIC TOOL")
    print("="*70)
    
    # 测试服务启动
    if test_service_startup():
        # 测试模块导入
        test_module_imports()
        
        # 测试运行时路由
        test_routes_at_runtime()
        
        # 检查日志
        check_application_logs()
        
        # 分析问题
        analyze_route_problem()
        
        # 创建修复方案
        create_immediate_fix()
        
        print("\n" + "="*70)
        print("DIAGNOSTIC COMPLETE")
        print("="*70)
        print("\nNext steps:")
        print("1. Restart the application to reload routes")
        print("2. Check for import errors in logs")
        print("3. Verify API gateway configuration")
        print("4. Test each route individually")
    else:
        print("\n" + "="*70)
        print("SERVICE NOT RUNNING - Cannot perform diagnostics")
        print("="*70)
        print("\nPlease start the service first:")
        print("  cd e:/audit")
        print("  python launcher.py")