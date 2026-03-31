# -*- coding: utf-8 -*-
import sys
import io
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import requests

BASE_URL = "http://127.0.0.1:8000"
session = requests.Session()

print("=" * 60)
print("Audit System API Test")
print("=" * 60)

tests = [
    ("GET", "/", "Root"),
    ("GET", "/health", "Health"),
    ("GET", "/test", "Test Page"),
    ("GET", "/docs", "API Docs"),
    ("GET", "/status", "Status"),
    ("GET", "/services", "Services"),
    ("GET", "/regulations", "Regulations"),
    ("GET", "/categories", "Categories"),
    ("GET", "/bank-flow/stats", "Bank Stats"),
    ("GET", "/issues", "Issues"),
    ("GET", "/analytics", "Analytics"),
    ("POST", "/auth/login", "Login", {"username": "admin", "password": "admin"}),
    ("POST", "/auth/register", "Register", {"username": "test", "password": "test123", "email": "test@test.com"}),
    ("POST", "/chat/message", "Chat", {"message": "Hello"}),
    ("POST", "/ai/summary", "AI Summary", {"text": "Test"}),
    ("POST", "/upload", "Upload", None),
]

passed = 0
failed = 0

for item in tests:
    if len(item) == 3:
        method, endpoint, name = item
        payload = {}
    else:
        method, endpoint, name, payload = item
    
    try:
        if method == "GET":
            resp = session.get(f"{BASE_URL}{endpoint}", timeout=10)
        else:
            resp = session.post(f"{BASE_URL}{endpoint}", json=payload, timeout=10)
        
        status = "PASS" if resp.status_code < 500 else "FAIL"
        if status == "PASS":
            passed += 1
        else:
            failed += 1
        print(f"[{status}] {name} ({endpoint}) - {resp.status_code}")
        
    except Exception as e:
        failed += 1
        print(f"[FAIL] {name} - {str(e)[:40]}")

print("\n" + "=" * 60)
print(f"Results: {passed} passed, {failed} failed")
print(f"Rate: {passed/(passed+failed)*100:.1f}%")
