import subprocess, sys

files = [
    r"E:\audit\app\core\error_handling.py",
    r"E:\audit\app\services\llm\providers\openai.py",
    r"E:\audit\app\services\vector_index.py",
    r"E:\audit\app\services\hybrid_search.py",
    r"E:\audit\app\services\knowledge/crud.py",
    r"E:\audit\app\services\llm/manager.py",
    r"E:\audit\app\services\llm\providers\base.py",
    r"E:\audit\app\services\llm\providers\baidu.py",
    r"E:\audit\app\services\ai_cache.py",
    r"E:\audit\app\database\models_pkg\core.py",
]

ok = 0
fail = 0
for f in files:
    r = subprocess.run([sys.executable, "-m", "py_compile", f], capture_output=True, text=True)
    if r.returncode == 0:
        print("[PASS] " + f)
        ok += 1
    else:
        err = r.stderr.strip().split("\n")[-1] if r.stderr else "unknown"
        print("[FAIL] " + f + ": " + err)
        fail += 1

print("\nTotal: %d passed, %d failed" % (ok, fail))
sys.exit(0 if fail == 0 else 1)