import json
import traceback

import requests

r = requests.post('http://localhost:8000/api/v1/auth/login', json={'username':'admin','password':'Audit@2026!'})
token = r.json()['data']['access_token']
h = {'Authorization': f'Bearer {token}'}

r = requests.get('http://localhost:8000/api/v1/cases/?limit=50', headers=h)
d = r.json()
print(json.dumps(d, indent=2, ensure_ascii=False)[:2000])
