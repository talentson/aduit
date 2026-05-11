#!/usr/bin/env python3
"""
系统健康检查测试脚本
"""
import requests
import json
import sys

BASE_URL = "http://localhost:8080"

def test_health_check():
    """测试健康检查接口"""
    print("\n=== 1.1 健康检查接口测试 ===")
    
    try:
        response = requests.get(f"{BASE_URL}/health", timeout=10)
        print(f"请求URL: {BASE_URL}/health")
        print(f"状态码: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print(f"响应数据: {json.dumps(data, ensure_ascii=False, indent=2)}")
            
            # 验证关键字段
            required_fields = ["status", "service", "version"]
            missing_fields = [field for field in required_fields if field not in data]
            
            if missing_fields:
                print(f"[FAIL] 缺少关键字段: {missing_fields}")
                return False
            else:
                print("[PASS] 健康检查接口测试通过")
                return True
        else:
            print(f"[FAIL] 健康检查失败，状态码: {response.status_code}")
            print(f"响应内容: {response.text}")
            return False
            
    except requests.exceptions.ConnectionError:
        print("[FAIL] 无法连接到服务器，请确保服务正在运行")
        return False
    except requests.exceptions.Timeout:
        print("[FAIL] 请求超时")
        return False
    except Exception as e:
        print(f"[FAIL] 发生未知错误: {str(e)}")
        return False

def test_monitoring():
    """测试系统监控接口"""
    print("\n=== 1.2 系统监控接口测试 ===")
    
    try:
        response = requests.get(f"{BASE_URL}/monitoring", timeout=10)
        print(f"请求URL: {BASE_URL}/monitoring")
        print(f"状态码: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print(f"响应数据: {json.dumps(data, ensure_ascii=False, indent=2)}")
            print("[PASS] 系统监控接口测试通过")
            return True
        else:
            print(f"[FAIL] 系统监控接口测试失败，状态码: {response.status_code}")
            print(f"响应内容: {response.text}")
            return False
            
    except requests.exceptions.ConnectionError:
        print("[FAIL] 无法连接到服务器")
        return False
    except Exception as e:
        print(f"[FAIL] 发生未知错误: {str(e)}")
        return False

def test_services():
    """测试服务列表接口"""
    print("\n=== 1.3 服务列表接口测试 ===")
    
    try:
        response = requests.get(f"{BASE_URL}/services", timeout=10)
        print(f"请求URL: {BASE_URL}/services")
        print(f"状态码: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print(f"响应数据: {json.dumps(data, ensure_ascii=False, indent=2)}")
            
            # 检查是否返回了有效的服务列表
            if isinstance(data, list) or isinstance(data, dict):
                print("[PASS] 服务列表接口测试通过")
                return True
            else:
                print("[FAIL] 服务列表格式不正确")
                return False
        else:
            print(f"[FAIL] 服务列表接口测试失败，状态码: {response.status_code}")
            print(f"响应内容: {response.text}")
            return False
            
    except requests.exceptions.ConnectionError:
        print("[FAIL] 无法连接到服务器")
        return False
    except Exception as e:
        print(f"[FAIL] 发生未知错误: {str(e)}")
        return False

def test_docs():
    """测试API文档接口"""
    print("\n=== 1.4 API文档接口测试 ===")
    
    try:
        # 测试/docs接口
        response = requests.get(f"{BASE_URL}/docs", timeout=10, allow_redirects=True)
        print(f"请求URL: {BASE_URL}/docs")
        print(f"状态码: {response.status_code}")
        
        if response.status_code == 200:
            print("[PASS] API文档接口可访问")
            
            # 检查是否是HTML页面（Swagger UI）
            if "text/html" in response.headers.get("Content-Type", ""):
                print("[PASS] API文档页面正确显示")
                return True
            else:
                print("[FAIL] API文档页面格式不正确")
                return False
        else:
            print(f"[FAIL] API文档接口不可访问，状态码: {response.status_code}")
            return False
            
    except requests.exceptions.ConnectionError:
        print("[FAIL] 无法连接到服务器")
        return False
    except Exception as e:
        print(f"[FAIL] 发生未知错误: {str(e)}")
        return False

def main():
    """主测试函数"""
    print("=" * 60)
    print("审计系统 - 系统接口测试")
    print("=" * 60)
    
    test_results = []
    
    # 执行所有系统接口测试
    test_results.append(("健康检查接口", test_health_check()))
    test_results.append(("系统监控接口", test_monitoring()))
    test_results.append(("服务列表接口", test_services()))
    test_results.append(("API文档接口", test_docs()))
    
    # 打印测试总结
    print("\n" + "=" * 60)
    print("测试总结")
    print("=" * 60)
    
    passed = 0
    failed = 0
    
    for test_name, result in test_results:
        if result:
            passed += 1
            print(f"[PASS] {test_name}: 通过")
        else:
            failed += 1
            print(f"[FAIL] {test_name}: 失败")
    
    print(f"\n总计: {passed}个通过, {failed}个失败")
    
    if failed > 0:
        print("[FAIL] 系统接口测试失败")
        return 1
    else:
        print("[PASS] 系统接口测试全部通过")
        return 0

if __name__ == "__main__":
    sys.exit(main())