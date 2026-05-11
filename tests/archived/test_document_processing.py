#!/usr/bin/env python3
"""
Test document processing interfaces
"""
import requests
import json
import time

BASE_URL = "http://localhost:8080"

def test_document_interfaces():
    print("=" * 60)
    print("Document Processing Interface Test")
    print("=" * 60)
    
    test_results = []
    
    # 1. Get access token
    print("\n1. Getting access token...")
    timestamp = int(time.time())
    username = f"doc_test_{timestamp}"
    email = f"{username}@test.com"
    password = "TestPassword123!"
    
    # Register user
    try:
        register_data = {
            "username": username,
            "email": email,
            "password": password
        }
        resp = requests.post(f"{BASE_URL}/api/v1/auth/register", json=register_data, timeout=10)
        if resp.status_code != 200:
            print(f"   [FAIL] Registration failed: {resp.status_code}")
            return False
    except Exception as e:
        print(f"   [FAIL] Registration error: {str(e)}")
        return False
    
    # Login
    try:
        login_data = {"username": username, "password": password}
        resp = requests.post(f"{BASE_URL}/api/v1/auth/login", json=login_data, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            access_token = data.get("access_token")
            if access_token:
                print(f"   [PASS] Got access token")
            else:
                print(f"   [FAIL] No access token returned")
                return False
        else:
            print(f"   [FAIL] Login failed: {resp.status_code}")
            return False
    except Exception as e:
        print(f"   [FAIL] Login error: {str(e)}")
        return False
    
    headers = {"Authorization": f"Bearer {access_token}"}
    
    # 2. Test document upload interface
    print("\n2. Testing document upload interface...")
    doc_endpoints = [
        "/api/document/upload",
        "/api/v1/document/upload",
        "/document/upload",
        "/api/documents/upload"
    ]
    
    doc_found = False
    for endpoint in doc_endpoints:
        url = f"{BASE_URL}{endpoint}"
        print(f"   Testing: {url}")
        
        try:
            # Test GET first
            resp = requests.get(url, headers=headers, timeout=5)
            print(f"     GET status: {resp.status_code}")
            
            # Test POST with simple data
            import tempfile
            with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8') as f:
                f.write("Test document content")
                temp_file = f.name
            
            try:
                with open(temp_file, 'rb') as file:
                    files = {'file': file}
                    data = {'extract_tables': 'true'}
                    resp = requests.post(url, data=data, files=files, headers=headers, timeout=10)
                    print(f"     POST status: {resp.status_code}")
                    
                    if resp.status_code == 200:
                        print(f"   [PASS] Document upload interface found: {endpoint}")
                        doc_found = True
                        break
                    elif resp.status_code == 422:
                        print(f"     Validation error: {resp.text[:100]}")
                    elif resp.status_code == 404:
                        print(f"     Not found")
                    else:
                        print(f"     Other error: {resp.status_code}")
            finally:
                import os
                if os.path.exists(temp_file):
                    os.unlink(temp_file)
        except Exception as e:
            print(f"     Error: {str(e)}")
    
    test_results.append(("Document Upload", doc_found))
    
    # 3. Test batch document processing
    print("\n3. Testing batch document processing...")
    batch_endpoints = [
        "/api/document/batch-process",
        "/api/v1/document/batch-process",
        "/document/batch-process"
    ]
    
    batch_found = False
    for endpoint in batch_endpoints:
        url = f"{BASE_URL}{endpoint}"
        print(f"   Testing: {url}")
        
        try:
            # Test with simple JSON
            data = {
                "file_ids": ["test1", "test2"],
                "process_type": "analyze"
            }
            resp = requests.post(url, json=data, headers=headers, timeout=10)
            print(f"     POST status: {resp.status_code}")
            
            if resp.status_code == 200:
                print(f"   [PASS] Batch processing interface found: {endpoint}")
                batch_found = True
                break
            elif resp.status_code == 422:
                print(f"     Validation error: {resp.text[:100]}")
            elif resp.status_code == 404:
                print(f"     Not found")
            else:
                print(f"     Other error: {resp.status_code}")
        except Exception as e:
            print(f"     Error: {str(e)}")
    
    test_results.append(("Batch Processing", batch_found))
    
    # 4. Test document-related endpoints
    print("\n4. Testing other document endpoints...")
    other_endpoints = [
        "/api/documents",
        "/api/v1/documents",
        "/documents",
        "/api/document/list",
        "/api/v1/document/list"
    ]
    
    other_found = False
    for endpoint in other_endpoints:
        url = f"{BASE_URL}{endpoint}"
        print(f"   Testing: {url}")
        
        try:
            resp = requests.get(url, headers=headers, timeout=5)
            print(f"     GET status: {resp.status_code}")
            
            if resp.status_code == 200:
                print(f"   [PASS] Document endpoint found: {endpoint}")
                other_found = True
                break
            elif resp.status_code == 404:
                print(f"     Not found")
            else:
                print(f"     Status: {resp.status_code}")
        except Exception as e:
            print(f"     Error: {str(e)}")
    
    test_results.append(("Document Management", other_found))
    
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
    
    if passed > 0:
        print("\n[INFO] Some document processing functions available")
        return True
    else:
        print("\n[FAIL] No document processing functions available")
        return False

if __name__ == "__main__":
    import sys
    success = test_document_interfaces()
    sys.exit(0 if success else 1)