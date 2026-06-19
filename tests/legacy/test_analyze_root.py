"""Quick analyze debug script."""
import urllib.request
import json

# 1. Login
login_data = json.dumps({"username": "admin", "password": "Audit@2026!"}).encode("utf-8")
req = urllib.request.Request(
    "http://127.0.0.1:8000/api/v1/auth/login",
    data=login_data,
    headers={"Content-Type": "application/json"},
)
with urllib.request.urlopen(req, timeout=15) as r:
    body = json.loads(r.read())
    token = body["data"]["access_token"]
    print("Login OK, token len:", len(token))

# 2. Analyze
analyze_data = json.dumps(
    {"document_text": "该项目存在化整为零规避招标,白条入账,涉及金额 200万元"}
).encode("utf-8")
req = urllib.request.Request(
    "http://127.0.0.1:8000/api/v1/analysis/analyze",
    data=analyze_data,
    headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer " + token,
    },
)
with urllib.request.urlopen(req, timeout=30) as r:
    body = json.loads(r.read())
    data = body["data"]
    print("Analyze status:", r.status)
    print("Total issues:", data["total_issues"])
    print("Source:", data["source"])
    print("Risk level:", data["risk_level"])
    print("Summary:", data["summary"])
    print("Issues:")
    for i, iss in enumerate(data["issues"], 1):
        sev = iss.get("severity", "?")
        name = iss.get("issue", "?")
        cat = iss.get("category", "?")
        print("  {}. [{}] {} (cat={})".format(i, sev, name, cat))
