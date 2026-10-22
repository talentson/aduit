"""M10：把 descendant_pids 退化成"只收直接孩子"，然后真起 HUSH 看 :PORT 上会不会留残留。

这一条回答的是 R-H29 最硬的那句：真服务（uvicorn --workers 1）那棵树上的监听者到底在第几层，
"只拆直接 child"会不会真的留下一个活监听。跑完按 md5 还原。
"""
import hashlib
import subprocess
from pathlib import Path

ROOT = Path(r"D:/工作/audit")
HS = ROOT / "scripts" / "hush_server.py"
OUT = ROOT / ".superpowers" / "tmp" / "t7"

OLD = """            if ppid == parent and child not in seen:
                seen.add(child)
                out.append(child)
                queue.append(child)"""
NEW = """            if ppid == parent and child not in seen:
                seen.add(child)
                out.append(child)
                # 变异 M10：不再往深层走，只登记直接孩子"""

original = HS.read_bytes()
before = hashlib.md5(original).hexdigest()
text = original.decode("utf-8")
assert text.count(OLD) == 1, text.count(OLD)
HS.write_bytes(text.replace(OLD, NEW, 1).encode("utf-8"))
try:
    proc = subprocess.run(
        [str(ROOT / ".venv" / "Scripts" / "python.exe"), "-X", "utf8",
         str(ROOT / ".superpowers/tmp/t7/probe_tree.py"), "--port", "8124"],
        cwd=str(ROOT), capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=400,
        env={**subprocess.os.environ, "PROBE_PORT": "8124",
             "PROBE_PORT_FILE": str(OUT / "probe_port_8124.txt")},
    )
    (OUT / "mut_M10_probe.log").write_text(proc.stdout + "\n---STDERR---\n" + proc.stderr,
                                          encoding="utf-8", newline="\n")
    print(f"M10 只登记直接孩子 -> rc={proc.returncode}")
    for line in proc.stdout.splitlines():
        if "监听行" in line or "进程树" in line or "|" in line or "port-file" in line or "child rc" in line:
            print("   ", line)
finally:
    HS.write_bytes(original)
    assert hashlib.md5(HS.read_bytes()).hexdigest() == before, "还原失败！"
    print(f"M10 还原 md5={before} OK")
