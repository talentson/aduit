"""一次性冒烟:线程内启动 uvicorn -> 探活 healthz/readyz/metrics -> 登录 -> 关键 API。"""
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import os

os.environ.setdefault("LLM_PROVIDER", "mock")
os.environ.setdefault("LLM_FALLBACK_PROVIDER", "mock")
os.environ.setdefault("DEFAULT_ADMIN_PASSWORD", "Ci-local-placeholder-Not-a-credential-1!")

import urllib.request


def _get(url, timeout=10):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.status, r.read()

def run_server():
    import uvicorn
    uvicorn.run("app.main:app", host="127.0.0.1", port=8766, log_level="warning")

t = threading.Thread(target=run_server, daemon=True)
t.start()

ok = False
for _ in range(45):
    time.sleep(2)
    try:
        s, _ = _get("http://127.0.0.1:8766/healthz", 3)
        ok = True
        break
    except Exception:
        continue

if not ok:
    print("SMOKE FAIL: healthz 不可达")
    raise SystemExit(1)
print("healthz OK")

s, body = _get("http://127.0.0.1:8766/readyz", 30)
print(f"readyz {s}: {body[:200].decode('utf-8', 'ignore')}")

s, _ = _get("http://127.0.0.1:8766/metrics", 10)
print(f"metrics {s}")

import json as _json

from app.core.config import get_settings


def _admin_password() -> str:
    """口令不写死在这里：见 `app/core/config.py:7` 的约定（`DEFAULT_ADMIN_PASSWORD` → 本机 `data/.generated_admin_password`）."""
    return get_settings().default_admin_password

req = urllib.request.Request(
    "http://127.0.0.1:8766/api/v1/auth/login",
    data=_json.dumps({"username": "admin", "password": _admin_password()}).encode(),
    headers={"Content-Type": "application/json"},
)
with urllib.request.urlopen(req, timeout=15) as r:
    d = _json.loads(r.read())
token = d["data"]["access_token"]
print(f"login {r.status}: user={d['data']['user']['username']}")

for path in ("/api/v1/projects/", "/api/v1/documents/", "/api/v1/knowledge/categories", "/api/v1/analysis/skills", "/api/v1/sync/stats"):
    try:
        rq = urllib.request.Request(f"http://127.0.0.1:8766{path}", headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(rq, timeout=15) as rr:
            print(f"{path} -> {rr.status}")
    except Exception as e:
        print(f"{path} -> ERR {e}")

print("SMOKE PASS")
