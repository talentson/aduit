import requests, json, sys

r = requests.get('http://127.0.0.1:11434/api/tags', timeout=10)
data = json.loads(r.text)
print("=== 当前可用模型 ===")
for m in data.get('models', []):
    size_gb = m['size'] / 1e9
    params = m.get('details', {}).get('parameter_size', '?')
    print(f"  {m['name']:35s} {params:8s} {size_gb:.1f}GB")

print()
target = 'qwen2.5:14b'
has = any(target in m['name'] for m in data.get('models', []))
print(f"{target} 可用: {has}")

if not has:
    target2 = 'qwen2.5:7b'
    has2 = any(target2 in m['name'] for m in data.get('models', []))
    print(f"{target2} 可用: {has2}")
    
    if not has2:
        print("\n尝试拉取 qwen2.5:7b...")
        resp = requests.post('http://127.0.0.1:11434/api/pull',
                           json={'name': 'qwen2.5:7b', 'stream': True},
                           stream=True, timeout=3600)
        for line in resp.iter_lines(decode_unicode=True):
            if line:
                try:
                    d = json.loads(line)
                    s = d.get('status', '')
                    if s.startswith('pulling'):
                        c = d.get('completed', 0)
                        t = d.get('total', 0)
                        if t:
                            print(f"\r  下载: {c/t*100:.0f}%", end='')
                    elif 'success' in s.lower():
                        print("\n  ✓ 拉取完成!")
                except:
                    pass