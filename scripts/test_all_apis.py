import json
import sys

import requests

from app.core.config import get_settings


def _admin_password() -> str:
    """口令不写死在这里：见 `app/core/config.py:7` 的约定（`DEFAULT_ADMIN_PASSWORD` → 本机 `data/.generated_admin_password`）."""
    return get_settings().default_admin_password

BASE = 'http://localhost:8000/api/v1'

def login():
    r = requests.post(f'{BASE}/auth/login', json={'username':'admin','password':_admin_password()})
    d = r.json()
    if d.get('code') != 0:
        print('LOGIN FAILED:', d)
        sys.exit(1)
    return d['data']['access_token']

def test(method, path, expected=200, **kwargs):
    url = f'{BASE}{path}'
    r = getattr(requests, method)(url, **kwargs)
    ok = r.status_code == expected
    try:
        d = r.json()
    except Exception:
        d = {}
    msg = d.get('message','') if isinstance(d, dict) else ''
    detail = ''
    if ok and isinstance(d, dict) and 'data' in d:
        data = d['data']
        if isinstance(data, dict):
            if 'total' in data:
                detail = f"total={data['total']}"
            elif 'nodes' in data:
                detail = f"nodes={len(data['nodes'])} edges={len(data['edges'])}"
            elif 'results' in data:
                detail = f"results={len(data['results'])}"
            elif 'stats' in data:
                detail = f"stats={data['stats']}"
            else:
                detail = f"keys={list(data.keys())[:4]}"
        elif isinstance(data, list):
            detail = f"list_len={len(data)}"
    mark = 'OK' if ok else 'FAIL'
    print(f'  [{mark}] {method.upper():5s} {path:55s} -> {r.status_code} {detail}')
    if not ok:
        print(f'         {msg} {str(d)[:150]}')
    return ok

token = login()
h = {'Authorization': f'Bearer {token}'}
print('=== Login OK ===\n')

print('--- Knowledge Base ---')
test('get', '/knowledge/items?limit=5', headers=h)
test('get', '/knowledge/categories', headers=h)
test('get', '/knowledge/search?q=预算法', headers=h)

print('\n--- Knowledge Graph ---')
test('get', '/graph/stats', headers=h)
test('get', '/graph/graph-data?limit=100', headers=h)
test('get', '/graph/entities?limit=5', headers=h)
test('post', '/graph/build/from-knowledge-base', headers=h, json={})
test('get', '/graph/path?src=law-1&dst=CASE_2026_001', headers=h)
test('get', '/graph/relations?limit=5', headers=h)
test('post', '/graph/reset', headers=h, json={})
test('post', '/graph/build/from-knowledge-base', headers=h, json={})
test('get', '/graph/stats', headers=h)

print('\n--- Dashboard ---')
test('get', '/dashboard/overview', headers=h)
test('get', '/dashboard/v2/overview', headers=h)

PROJ_ID = '70a8706d-9ff2-452a-ab0f-cd46e8b3b230'

print('--- Workpapers (need project_id) ---')
test('get', f'/workpapers/?project_id={PROJ_ID}&limit=5', headers=h)

print('\n--- Cases & Rules ---')
test('get', '/cases/?limit=20', headers=h)
test('get', '/cases/stats', headers=h)
test('get', '/rules/', headers=h)
test('get', '/rules/stats', headers=h)

print('\n--- Other APIs ---')
test('get', '/backup/list', headers=h)
test('get', '/documents/?limit=5', headers=h)
test('get', '/reports/?limit=5', headers=h)
test('get', '/system/config', headers=h)
test('get', '/sampling/methods', headers=h)
test('get', '/masking/rules', headers=h)
test('get', '/crossref/stats', headers=h)
test('get', '/dbconn/', headers=h)
test('get', f'/state/projects/{PROJ_ID}', headers=h)

print('\n=== Done ===')
