import json

import requests

from app.core.config import get_settings


def _admin_password() -> str:
    """口令不写死在这里：见 `app/core/config.py:7` 的约定（`DEFAULT_ADMIN_PASSWORD` → 本机 `data/.generated_admin_password`）."""
    return get_settings().default_admin_password

BASE = 'http://localhost:8000/api/v1'
r = requests.post(f'{BASE}/auth/login', json={'username':'admin','password':_admin_password()})
token = r.json()['data']['access_token']
h = {'Authorization': f'Bearer {token}'}

print('=== /cases/stats ===')
r = requests.get(f'{BASE}/cases/stats', headers=h)
print(json.dumps(r.json()['data'], indent=2, ensure_ascii=False)[:500])

print('\n=== /cases/?limit=1 (first item) ===')
r = requests.get(f'{BASE}/cases/?limit=1', headers=h)
item = r.json()['data']['results'][0]
print(json.dumps(item, indent=2, ensure_ascii=False)[:500])

print('\n=== /rules/stats ===')
r = requests.get(f'{BASE}/rules/stats', headers=h)
print(json.dumps(r.json()['data'], indent=2, ensure_ascii=False)[:500])

print('\n=== /rules/ (first 2 items) ===')
r = requests.get(f'{BASE}/rules/?limit=2', headers=h)
d = r.json()['data']
print('keys:', list(d.keys()))
if 'rules' in d:
    print(json.dumps(d['rules'][0], indent=2, ensure_ascii=False)[:500])

print('\n=== /cases/case-001/remediation ===')
r = requests.post(f'{BASE}/cases/case-001/remediation', headers=h, json={'context':'test','style':'concise'})
print(json.dumps(r.json()['data'], indent=2, ensure_ascii=False)[:500])
