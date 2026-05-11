#!/usr/bin/env python3
"""
详细检查路由配置
"""
import os
import sys

def check_routes_detailed():
    print("Detailed route configuration check...")
    
    # 检查API路由器
    router_file = "app/api/router.py"
    print(f"\n1. Checking {router_file}...")
    
    with open(router_file, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 检查ai_assistant导入
    if "from app.api import ai_assistant" in content:
        print("  ✓ ai_assistant imported")
    else:
        print("  ✗ ai_assistant NOT imported")
    
    # 检查ai_assistant路由注册
    if "api_router.include_router(ai_assistant.router)" in content:
        print("  ✓ ai_assistant router included")
    else:
        print("  ✗ ai_assistant router NOT included")
    
    # 检查是否有其他ai_assistant引用
    lines = content.split('\n')
    ai_assistant_lines = [line for line in lines if 'ai_assistant' in line]
    if ai_assistant_lines:
        print(f"  Found {len(ai_assistant_lines)} lines with ai_assistant:")
        for line in ai_assistant_lines:
            print(f"    {line.strip()}")
    
    # 检查ai_assistant模块是否存在
    print(f"\n2. Checking ai_assistant module...")
    ai_assistant_file = "app/api/ai_assistant.py"
    
    if os.path.exists(ai_assistant_file):
        print(f"  ✓ ai_assistant.py exists")
        
        with open(ai_assistant_file, 'r', encoding='utf-8') as f:
            ai_content = f.read()
        
        # 检查是否有router定义
        if "router = APIRouter()" in ai_content:
            print("  ✓ router defined in ai_assistant")
            
            # 查找路由前缀
            import re
            router_pattern = r'router\s*=\s*APIRouter\([^)]*prefix\s*=\s*["\']([^"\']+)["\'][^)]*\)'
            match = re.search(router_pattern, ai_content)
            if match:
                prefix = match.group(1)
                print(f"  ✓ router has prefix: {prefix}")
            else:
                print("  ✗ router has no prefix or different format")
        else:
            print("  ✗ router not defined in ai_assistant")
    else:
        print(f"  ✗ ai_assistant.py does not exist")
    
    # 检查API网关
    print(f"\n3. Checking API gateway...")
    gateway_file = "app/api/gateway.py"
    
    with open(gateway_file, 'r', encoding='utf-8') as f:
        gateway_content = f.read()
    
    if "from app.api.router import api_router" in gateway_content:
        print("  ✓ api_router imported in gateway")
    else:
        print("  ✗ api_router NOT imported in gateway")
    
    if "api_gateway.include_router(api_router)" in gateway_content:
        print("  ✓ api_router included in gateway")
    else:
        print("  ✗ api_router NOT included in gateway")
    
    # 检查主应用
    print(f"\n4. Checking main application...")
    main_file = "app/main.py"
    
    with open(main_file, 'r', encoding='utf-8') as f:
        main_content = f.read()
    
    if "from app.api.gateway import api_gateway" in main_content:
        print("  ✓ api_gateway imported in main")
    else:
        print("  ✗ api_gateway NOT imported in main")
    
    if "app.include_router(api_gateway)" in main_content:
        print("  ✓ api_gateway included in main")
    else:
        print("  ✗ api_gateway NOT included in main")
    
    # 计算完整路径
    print(f"\n5. Calculating full API paths...")
    
    # ai_assistant中的路径
    ai_routes = []
    if os.path.exists(ai_assistant_file):
        with open(ai_assistant_file, 'r', encoding='utf-8') as f:
            lines = f.readlines()
            for i, line in enumerate(lines):
                if "@router.post" in line or "@router.get" in line:
                    # 提取路径
                    import re
                    path_match = re.search(r'["\']([^"\']+)["\']', line)
                    if path_match:
                        path = path_match.group(1)
                        ai_routes.append(path)
                        print(f"  Found route in ai_assistant: {path}")
    
    # 构建完整路径
    print(f"\n6. Expected full paths:")
    print("  Structure: app -> api_gateway -> api_router -> ai_assistant.router -> endpoint")
    
    # ai_assistant的router是否有前缀？
    ai_router_prefix = ""
    if os.path.exists(ai_assistant_file):
        with open(ai_assistant_file, 'r', encoding='utf-8') as f:
            ai_content = f.read()
            import re
            prefix_pattern = r'router\s*=\s*APIRouter\([^)]*prefix\s*=\s*["\']([^"\']+)["\'][^)]*\)'
            match = re.search(prefix_pattern, ai_content)
            if match:
                ai_router_prefix = match.group(1)
    
    for route in ai_routes:
        full_path = f"/api{ai_router_prefix}{route}"
        print(f"  Expected: {full_path}")
    
    return True

if __name__ == "__main__":
    print("="*70)
    print("DETAILED ROUTE CONFIGURATION CHECK")
    print("="*70)
    
    check_routes_detailed()
    
    print("\n" + "="*70)
    print("ANALYSIS COMPLETE")
    print("="*70)