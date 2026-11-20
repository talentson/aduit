import json
import traceback

import requests

from app.core.config import get_settings


def _admin_password() -> str:
    """口令不写死在这里：见 `app/core/config.py:7` 的约定（`DEFAULT_ADMIN_PASSWORD` → 本机 `data/.generated_admin_password`）."""
    return get_settings().default_admin_password

r = requests.post('http://localhost:8000/api/v1/auth/login', json={'username':'admin','password':_admin_password()})
token = r.json()['data']['access_token']
h = {'Authorization': f'Bearer {token}'}

r = requests.get('http://localhost:8000/api/v1/cases/?limit=50', headers=h)
d = r.json()
print(json.dumps(d, indent=2, ensure_ascii=False)[:2000])
