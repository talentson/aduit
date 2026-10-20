import sys

sys.path.insert(0, '.')
from pathlib import Path

from app.services.case_library import build_sample_library

lib = build_sample_library()
print(f'After build_sample_library: {lib.size}')
print(f'IDs: {list(lib._cases.keys())}')

f = Path("knowledge_base/cases/cases.json")
print(f'File exists: {f.exists()}')
loaded = lib.load_from_file(f)
print(f'Loaded from file: {loaded}')
print(f'After load: {lib.size}')
print(f'IDs: {list(lib._cases.keys())}')

import json

print('\nFirst file case ID from JSON:')
raw = json.loads(f.read_text(encoding='utf-8'))
print(f'  type: {type(raw)}, len: {len(raw) if isinstance(raw, list) else "N/A"}')
if isinstance(raw, list) and raw:
    print(f'  first item keys: {list(raw[0].keys())[:6]}')
    print(f'  first item case_id: {raw[0].get("case_id")}')
    print(f'  first item title: {raw[0].get("title")}')
    # check for domain/severity values
    for i, item in enumerate(raw[:3]):
        print(f'  item {i}: case_id={item.get("case_id")}, title={item.get("title", "")[:30]}, domain={item.get("domain")}, severity={item.get("severity")}')

print('\nSearch test:')
results = lib.search(query='', limit=50)
print(f'search("") returned {len(results)} results')
for c in results[:5]:
    print(f'  {c.case_id}: {c.title[:30]}')
