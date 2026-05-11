"""
Switch to faster embedding model - nomic-embed-text
Replace qwen3-embedding with nomic-embed-text for 10x speedup
"""

import subprocess, time, os, json, requests

print("=" * 50)
print("Embedding Model Switch")
print("=" * 50)

# Step 1: Check current model
print("\n[1] Current embedding model:")
try:
    r = requests.get('http://localhost:11434/api/tags', timeout=5)
    models = r.json().get('models', [])
    for m in models:
        if 'embed' in m.get('name', '').lower():
            print(f"  {m['name']}: {round(m.get('size',0)/1024/1024/1024, 2)}GB")
except Exception as e:
    print(f"  Error: {e}")

# Step 2: Pull new model
print("\n[2] Pulling nomic-embed-text (274MB)...")
print("  This will download ~274MB (fast)")
result = subprocess.run(['ollama', 'pull', 'nomic-embed-text'], 
    capture_output=True, text=True, timeout=300)
print(f"  Result: {result.returncode}")
if result.stdout:
    print(f"  Output: {result.stdout[:200]}")

# Step 3: Verify
print("\n[3] Verifying...")
time.sleep(2)
r = requests.get('http://localhost:11434/api/tags', timeout=5)
models = r.json().get('models', [])
for m in models:
    if 'nomic' in m.get('name', '').lower():
        print(f"  ✅ Installed: {m['name']}")
        break
else:
    print("  ❌ Not found")

# Step 4: Test speed
print("\n[4] Speed comparison test...")
test_text = "这是一条审计法规测试文本"

# Test current
print("  Testing qwen3-embedding...")
t0 = time.time()
try:
    r = requests.post('http://localhost:11434/api/embeddings', 
        json={'model': 'qwen3-embedding:latest', 'prompt': test_text}, timeout=30)
    t1 = time.time()
    print(f"    qwen3-embedding: {t1-t0:.2f}s")
except Exception as e:
    print(f"    Error: {e}")

# Test new
print("  Testing nomic-embed-text...")
t0 = time.time()
try:
    r = requests.post('http://localhost:11434/api/embeddings', 
        json={'model': 'nomic-embed-text', 'prompt': test_text}, timeout=30)
    t1 = time.time()
    dim = len(r.json().get('embedding', []))
    print(f"    nomic-embed-text: {t1-t0:.2f}s (dim={dim})")
except Exception as e:
    print(f"    Error: {e}")

print("\n[5] Next steps:")
print("  1. Update rebuild script to use 'nomic-embed-text'")
print("  2. Re-run vector rebuild (will be ~10x faster)")
print("  3. Update config to use new model")

print("\n" + "=" * 50)