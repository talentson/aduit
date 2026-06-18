"""Comprehensive API test script."""
import requests
import json
import os
import sys

# Ensure UTF-8 output
if sys.platform == 'win32':
    import codecs
    sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')
    sys.stderr = codecs.getwriter('utf-8')(sys.stderr.buffer, 'strict')

BASE = "http://localhost:8000/api/v1"
passed = 0
failed = 0

def test(name, r, expected_status=200):
    global passed, failed
    status = "PASS" if r.status_code == expected_status else "FAIL"
    if status == "FAIL":
        failed += 1
    else:
        passed += 1
    body = r.json() if r.content else None
    print(f"  [{status}] {name} -> {r.status_code}")
    if status == "FAIL" and body:
        print(f"         Body: {json.dumps(body, ensure_ascii=False)[:200]}")
    return body

print("=" * 60)
print("Audit System API Test Suite")
print("=" * 60)

# 1. Health
print("\n--- Health Checks ---")
test("Liveness", requests.get(f"{BASE}/health/live"))
test("Ping", requests.get(f"{BASE}/health/ping"))
test("Readiness", requests.get(f"{BASE}/health/ready"))
test("Detailed", requests.get(f"{BASE}/health/detailed"))

# 2. Auth
print("\n--- Authentication ---")
body = test("Login", requests.post(f"{BASE}/auth/login", json={
    "username": "admin",
    "password": "Admin@123456",
}))
if body and body.get("code") == 0:
    token = body["data"]["access_token"]
    print(f"  Token: {token[:20]}...")
    test("Get Current User", requests.get(f"{BASE}/auth/me", headers={
        "Authorization": f"Bearer {token}"
    }))
else:
    print("  FAILED to get token, skipping auth tests")
    sys.exit(1)

# 3. Knowledge
print("\n--- Knowledge Base ---")
test("List Items", requests.get(f"{BASE}/knowledge/items", headers={
    "Authorization": f"Bearer {token}"
}))
test("Categories", requests.get(f"{BASE}/knowledge/categories", headers={
    "Authorization": f"Bearer {token}"
}))
test("Search Regulations", requests.get(f"{BASE}/knowledge/regulations?keyword=test", headers={
    "Authorization": f"Bearer {token}"
}))

# 4. Audit
print("\n--- Audit Projects ---")
test("List Projects", requests.get(f"{BASE}/audit/", headers={
    "Authorization": f"Bearer {token}"
}))
test("Project Stats", requests.get(f"{BASE}/audit/stats", headers={
    "Authorization": f"Bearer {token}"
}))

# 5. Create a test project
print("\n--- Create Project ---")
body = test("Create Project", requests.post(f"{BASE}/audit/", json={
    "name": "Test Project",
    "description": "Automated test project",
}, headers={"Authorization": f"Bearer {token}"}))
if body and body.get("code") == 0:
    project_id = body["data"]["id"]
    print(f"  Project ID: {project_id}")
    
    # 6. Create evidence
    print("\n--- Evidence ---")
    test("Create Evidence", requests.post(f"{BASE}/audit/{project_id}/evidences", json={
        "issue": "Test issue description",
        "regulation_basis": "Test regulation",
        "amount": 1000.0,
    }, headers={"Authorization": f"Bearer {token}"}))
    
    test("List Evidences", requests.get(f"{BASE}/audit/{project_id}/evidences", headers={
        "Authorization": f"Bearer {token}"
    }))

# Summary
print("\n" + "=" * 60)
print(f"Results: {passed} passed, {failed} failed")
if failed > 0:
    print("SOME TESTS FAILED!")
    sys.exit(1)
else:
    print("ALL TESTS PASSED!")
