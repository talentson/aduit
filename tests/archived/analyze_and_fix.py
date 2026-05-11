#!/usr/bin/env python3
"""
分析和修复系统架构问题
"""
import os
import sys
import importlib.util
import inspect

def analyze_system_architecture():
    print("Analyzing system architecture...")
    
    # 1. 检查主应用路由配置
    print("\n1. Checking main application routes...")
    main_file = "app/main.py"
    
    if not os.path.exists(main_file):
        print("  ERROR: Main application file not found")
        return False
    
    with open(main_file, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 检查关键导入
    required_imports = [
        "from app.api.gateway import api_gateway",
        "from app.auth.router import router as auth_router"
    ]
    
    missing_imports = []
    for imp in required_imports:
        if imp not in content:
            missing_imports.append(imp)
    
    if missing_imports:
        print(f"  WARNING: Missing imports: {missing_imports}")
    else:
        print("  OK: All required imports found")
    
    # 检查路由注册
    required_routes = [
        "app.include_router(auth_router)",
        "app.include_router(api_gateway)"
    ]
    
    missing_routes = []
    for route in required_routes:
        if route not in content:
            missing_routes.append(route)
    
    if missing_routes:
        print(f"  WARNING: Missing route registrations: {missing_routes}")
    else:
        print("  OK: Main routes registered")
    
    # 2. 检查API网关配置
    print("\n2. Checking API gateway configuration...")
    gateway_file = "app/api/gateway.py"
    
    if not os.path.exists(gateway_file):
        print("  ERROR: API gateway file not found")
        return False
    
    with open(gateway_file, 'r', encoding='utf-8') as f:
        gateway_content = f.read()
    
    # 检查API路由导入
    if "from app.api.router import api_router" not in gateway_content:
        print("  ERROR: API router import missing in gateway")
        return False
    
    if "api_gateway.include_router(api_router)" not in gateway_content:
        print("  ERROR: API router not included in gateway")
        return False
    
    print("  OK: API gateway configuration correct")
    
    # 3. 检查API路由配置
    print("\n3. Checking API router configuration...")
    router_file = "app/api/router.py"
    
    if not os.path.exists(router_file):
        print("  ERROR: API router file not found")
        return False
    
    with open(router_file, 'r', encoding='utf-8') as f:
        router_content = f.read()
    
    # 检查AI路由导入
    if "from app.api import ai_assistant" not in router_content:
        print("  ERROR: AI assistant import missing in router")
        return False
    
    if "api_router.include_router(ai_assistant.router)" not in router_content:
        print("  ERROR: AI assistant router not included")
        return False
    
    print("  OK: API router configuration correct")
    
    # 4. 检查AI服务文件
    print("\n4. Checking AI service files...")
    ai_files = [
        "app/api/ai_assistant.py",
        "app/services/audit_ai_assistant.py"
    ]
    
    for ai_file in ai_files:
        if os.path.exists(ai_file):
            print(f"  OK: AI service file found: {ai_file}")
        else:
            print(f"  WARNING: AI service file missing: {ai_file}")
    
    # 5. 分析问题根源
    print("\n5. Analyzing root cause...")
    
    # 检查API路径
    api_path = "/api/ai/analyze"
    print(f"  Expected API path: {api_path}")
    
    # 检查实际路由结构
    print(f"  Route structure: app -> api_gateway -> api_router -> ai_assistant.router -> /analyze")
    
    # 验证路径是否正确
    expected_full_path = "http://localhost:8080/api/ai/analyze"
    print(f"  Full expected path: {expected_full_path}")
    
    return True

def check_actual_api_endpoints():
    print("\n6. Checking actual API endpoints...")
    
    import requests
    import time
    
    base_url = "http://localhost:8080"
    
    # 测试各种可能的API路径
    test_paths = [
        "/api/ai/analyze",
        "/api/v1/ai/analyze",
        "/ai/analyze",
        "/v1/ai/analyze",
        "/api/ai",
        "/api"
    ]
    
    available_endpoints = []
    
    for path in test_paths:
        try:
            url = f"{base_url}{path}"
            resp = requests.get(url, timeout=5)
            status = resp.status_code
            if status != 404:
                available_endpoints.append((path, status))
                print(f"  FOUND: {path} (status: {status})")
        except Exception as e:
            print(f"  ERROR: {path} - {str(e)}")
    
    if available_endpoints:
        print(f"\n  Available endpoints: {len(available_endpoints)}")
        for path, status in available_endpoints:
            print(f"    - {path}: {status}")
    else:
        print("\n  WARNING: No API endpoints found")
    
    return len(available_endpoints) > 0

def propose_fixes():
    print("\n7. Proposing fixes...")
    
    print("\n  ISSUE 1: API routing structure incomplete")
    print("  Root cause: API gateway may not be correctly configured")
    print("  Proposed fix: Check if api_gateway is correctly registered in main.py")
    print("  Action: Verify line 121 in app/main.py: app.include_router(api_gateway)")
    
    print("\n  ISSUE 2: AI router not properly exposed")
    print("  Root cause: ai_assistant.router may not have correct prefix")
    print("  Proposed fix: Check ai_assistant router configuration")
    print("  Action: Verify app/api/ai_assistant.py router prefix")
    
    print("\n  ISSUE 3: Service dependencies not loaded")
    print("  Root cause: AI services may not be initialized")
    print("  Proposed fix: Check service initialization in bootstrap")
    print("  Action: Verify app/core/bootstrap.py startup sequence")
    
    print("\n  IMMEDIATE ACTIONS:")
    print("  1. Restart the application to reload routes")
    print("  2. Check application logs for startup errors")
    print("  3. Verify all required services are running")
    
    return True

def create_fix_plan():
    print("\n8. Creating fix implementation plan...")
    
    fix_plan = """
    FIX IMPLEMENTATION PLAN
    =======================
    
    PHASE 1: DIAGNOSTICS (IMMEDIATE)
    1. Check application startup logs
    2. Verify service registry status
    3. Test API endpoint accessibility
    
    PHASE 2: ROUTING FIX (URGENT)
    1. Fix main.py route registrations
    2. Ensure api_gateway is correctly configured
    3. Verify ai_assistant router prefix
    
    PHASE 3: SERVICE INITIALIZATION (HIGH PRIORITY)
    1. Check AI service dependencies
    2. Verify Ollama connection
    3. Test service health endpoints
    
    PHASE 4: VALIDATION (STANDARD)
    1. Test all API endpoints
    2. Verify functionality
    3. Update documentation
    
    EXPECTED OUTCOME:
    - All documented API endpoints accessible
    - AI functionality operational
    - System fully functional
    """
    
    print(fix_plan)
    
    # 创建修复脚本
    fix_script = """#!/usr/bin/env python3
"""
    return True

if __name__ == "__main__":
    print("="*70)
    print("AUDIT SYSTEM ARCHITECTURE ANALYSIS")
    print("="*70)
    
    try:
        # 分析架构
        if analyze_system_architecture():
            print("\n" + "="*70)
            print("ARCHITECTURE ANALYSIS COMPLETE")
            print("="*70)
            
            # 检查实际端点
            check_actual_api_endpoints()
            
            # 提出修复建议
            propose_fixes()
            
            # 创建修复计划
            create_fix_plan()
            
            print("\n" + "="*70)
            print("ANALYSIS COMPLETE - SEE RECOMMENDATIONS ABOVE")
            print("="*70)
        else:
            print("\nERROR: Architecture analysis failed")
            
    except Exception as e:
        print(f"\nERROR: Analysis failed - {str(e)}")
        import traceback
        traceback.print_exc()