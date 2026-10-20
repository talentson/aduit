import json

import requests

try:
    r = requests.get("http://127.0.0.1:11434/api/tags", timeout=10)
    models = r.json().get("models", [])
    print("可用模型:")
    for m in models:
        print(f"  {m['name']:30s} {m['size']/1e9:6.2f}GB")
    print(f"\n共 {len(models)} 个模型")
except Exception as e:
    print(f"Ollama 不可达: {e}")
    print("尝试启动 Ollama...")
    import subprocess
    subprocess.run(["powershell", "-Command", "Start-Process ollama -WindowStyle Hidden"], shell=True)
    import time
    time.sleep(5)
    try:
        r = requests.get("http://127.0.0.1:11434/api/tags", timeout=10)
        models = r.json().get("models", [])
        print("可用模型:")
        for m in models:
            print(f"  {m['name']:30s} {m['size']/1e9:6.2f}GB")
    except Exception as e2:
        print(f"Ollama 仍不可达: {e2}")
