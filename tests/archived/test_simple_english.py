#!/usr/bin/env python3
"""
Simple test in English to avoid encoding issues
"""
import requests
import json
import sys

BASE_URL = "http://localhost:8080"

def test_system():
    print("=" * 60)
    print("Audit System - Functional Test")
    print("=" * 60)
    
    test_results = []
    
    # 1. Test health check
    print("\n1. Testing health check...")
    try:
        resp = requests.get(f"{BASE_URL}/health", timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            print(f"   [PASS] Health check OK: {data.get('status', 'unknown')}")
            test_results.append(("Health Check", True))
        else:
            print(f"   [FAIL] Health check failed: {resp.status_code}")
            test_results.append(("Health Check", False))
    except Exception as e:
        print(f"   [FAIL] Health check error: {str(e)}")
        test_results.append(("Health Check", False))
    
    # 2. Test authentication
    print("\n2. Testing authentication...")
    # Create unique user
    import time
    timestamp = int(time.time())
    username = f"testuser_{timestamp}"
    email = f"{username}@test.com"
    password = "TestPassword123!"
    
    # Register
    try:
        register_data = {
            "username": username,
            "email": email,
            "password": password
        }
        resp = requests.post(f"{BASE_URL}/api/v1/auth/register", json=register_data, timeout=10)
        if resp.status_code == 200:
            print(f"   [PASS] User registration successful")
            test_results.append(("User Registration", True))
        else:
            print(f"   [FAIL] Registration failed: {resp.status_code}")
            print(f"   Response: {resp.text[:200]}")
            test_results.append(("User Registration", False))
    except Exception as e:
        print(f"   [FAIL] Registration error: {str(e)}")
        test_results.append(("User Registration", False))
    
    # Login
    try:
        login_data = {
            "username": username,
            "password": password
        }
        resp = requests.post(f"{BASE_URL}/api/v1/auth/login", json=login_data, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            access_token = data.get("access_token")
            if access_token:
                print(f"   [PASS] User login successful")
                test_results.append(("User Login", True))
                
                # Test logout
                headers = {"Authorization": f"Bearer {access_token}"}
                logout_resp = requests.post(f"{BASE_URL}/api/v1/auth/logout", headers=headers, timeout=10)
                if logout_resp.status_code == 200:
                    print(f"   [PASS] User logout successful")
                    test_results.append(("User Logout", True))
                else:
                    print(f"   [WARN] Logout failed: {logout_resp.status_code}")
                    test_results.append(("User Logout", False))
            else:
                print(f"   [FAIL] Login successful but no token")
                test_results.append(("User Login", False))
        else:
            print(f"   [FAIL] Login failed: {resp.status_code}")
            test_results.append(("User Login", False))
    except Exception as e:
        print(f"   [FAIL] Login error: {str(e)}")
        test_results.append(("User Login", False))
    
    # 3. Test system monitoring
    print("\n3. Testing system monitoring...")
    try:
        resp = requests.get(f"{BASE_URL}/monitoring", timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            services_count = len(data.get("registry_services", {}))
            print(f"   [PASS] System monitoring OK: {services_count} services registered")
            test_results.append(("System Monitoring", True))
        else:
            print(f"   [FAIL] Monitoring failed: {resp.status_code}")
            test_results.append(("System Monitoring", False))
    except Exception as e:
        print(f"   [FAIL] Monitoring error: {str(e)}")
        test_results.append(("System Monitoring", False))
    
    # 4. Test services list
    print("\n4. Testing services list...")
    try:
        resp = requests.get(f"{BASE_URL}/services", timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            print(f"   [PASS] Services list OK: {len(data)} services")
            test_results.append(("Services List", True))
        else:
            print(f"   [FAIL] Services list failed: {resp.status_code}")
            test_results.append(("Services List", False))
    except Exception as e:
        print(f"   [FAIL] Services list error: {str(e)}")
        test_results.append(("Services List", False))
    
    # 5. Test API documentation
    print("\n5. Testing API documentation...")
    try:
        resp = requests.get(f"{BASE_URL}/docs", timeout=5)
        if resp.status_code == 200:
            print(f"   [PASS] API documentation accessible")
            test_results.append(("API Documentation", True))
        else:
            print(f"   [FAIL] API documentation not accessible: {resp.status_code}")
            test_results.append(("API Documentation", False))
    except Exception as e:
        print(f"   [FAIL] API documentation error: {str(e)}")
        test_results.append(("API Documentation", False))
    
    # 6. Test AI endpoints (if they exist)
    print("\n6. Testing AI endpoints...")
    ai_endpoints = [
        "/api/ai/analyze",
        "/api/v1/ai/analyze",
        "/ai/analyze"
    ]
    
    ai_available = False
    for endpoint in ai_endpoints:
        try:
            resp = requests.get(f"{BASE_URL}{endpoint}", timeout=5)
            if resp.status_code != 404:
                print(f"   [INFO] AI endpoint {endpoint}: {resp.status_code}")
                if resp.status_code == 200:
                    ai_available = True
        except:
            pass
    
    if ai_available:
        print(f"   [PASS] Some AI endpoints available")
        test_results.append(("AI Endpoints", True))
    else:
        print(f"   [WARN] No AI endpoints found")
        test_results.append(("AI Endpoints", False))
    
    # Print summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    
    passed = 0
    failed = 0
    
    for test_name, result in test_results:
        if result:
            passed += 1
            print(f"[PASS] {test_name}")
        else:
            failed += 1
            print(f"[FAIL] {test_name}")
    
    print(f"\nTotal: {passed} passed, {failed} failed")
    
    # Core functionality check
    core_tests = ["Health Check", "User Registration", "User Login", "System Monitoring"]
    core_passed = sum(1 for name, result in test_results if name in core_tests and result)
    
    print(f"\nCore functionality: {core_passed}/{len(core_tests)}")
    
    if core_passed >= 3:
        print("\n[PASS] System core functionality is working")
        return True
    else:
        print("\n[FAIL] System has serious functionality issues")
        return False

if __name__ == "__main__":
    success = test_system()
    sys.exit(0 if success else 1)