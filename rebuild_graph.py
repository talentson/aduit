"""重建知识图谱并验证质量."""
import json

import requests

from app.core.config import get_settings


def _admin_password() -> str:
    """口令不写死在这里：见 `app/core/config.py:7` 的约定（`DEFAULT_ADMIN_PASSWORD` → 本机 `data/.generated_admin_password`）."""
    return get_settings().default_admin_password

BASE = 'http://127.0.0.1:8000/api/v1'
r = requests.post(f'{BASE}/auth/login', json={'username': 'admin', 'password': _admin_password()})
H = {'Authorization': f'Bearer {r.json()["data"]["access_token"]}'}

# 获取所有知识库条目
r = requests.get(f'{BASE}/knowledge/items', params={'page_size': 100}, headers=H)
items = r.json()['data'].get('items', [])
print(f'知识库条目: {len(items)}')

# 清空图谱并重建
kb = [{'id': i['id'], 'title': i['title'], 'content': i['content'], 'category': i['category']} for i in items]
r = requests.post(f'{BASE}/graph/build/from-knowledge-base', json={'items': kb}, headers=H)
result = r.json().get('data', r.json())
print(f'构建结果: documents={result.get("documents")}, entities={result.get("entities_added")}, relations={result.get("relations_added")}, laws={result.get("laws_referenced")}, saved={result.get("saved")}')

# 获取图谱数据
r = requests.get(f'{BASE}/graph/graph-data', headers=H)
gd = r.json()['data']
nodes = gd.get('nodes', [])
edges = gd.get('edges', [])
print(f'\n图谱: {len(nodes)} 节点, {len(edges)} 边')

# 节点类型分布
type_dist = {}
for n in nodes:
    t = n.get('type', '?')
    type_dist[t] = type_dist.get(t, 0) + 1
print(f'节点类型: {json.dumps(type_dist, ensure_ascii=False)}')

# 关系类型分布
rel_dist = {}
for e in edges:
    t = e.get('type', '?')
    rel_dist[t] = rel_dist.get(t, 0) + 1
print(f'关系类型: {json.dumps(rel_dist, ensure_ascii=False)}')

# 验证数据质量：检查无垃圾节点
bad_names = [n['name'] for n in nodes if len(n['name']) <= 1 or n['name'] in ('::', '发现方法:', '相关法:')]
print(f'\n垃圾节点: {len(bad_names)}')
if bad_names:
    for b in bad_names[:5]:
        print(f'  - "{b}"')

# 按类型展示前3个节点
for t in ['法规', '案例', '方法', '问题', '控制点']:
    samples = [n for n in nodes if n.get('type') == t][:3]
    if samples:
        print(f'\n[{t}] 样例:')
        for s in samples:
            print(f'  - {s["name"]}')
