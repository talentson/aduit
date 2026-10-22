"""修复轮 3 F-1 的判别式探针：`mut_wi3_teardown.py::harvest()` 的 R-H48 两道闸。

为什么单独写一本：完整跑 `mut_wi3_teardown.py` 要起三趟 Playwright（每趟 ~15s + 真服务），
而 F-1 的**缺陷面**就是"它会不会杀不是自己造的东西"—— 那不需要真孤儿，只需要三种占用者形态：

  1. 非 HUSH（`python -m http.server 8000`）        ⇒ 判据 (a) 假  ⇒ 不收，PID 必须还活着
  2. 假 HUSH（命令行含自家签名，但不在 ROUND 里）    ⇒ (a) 真 (b) 假 ⇒ 不收，PID 必须还活着
  3. 同一个假 HUSH，但把它的根**登记进 ROUND**        ⇒ (a)(b) 都真  ⇒ **杀**（这才叫闸在承重）

**只有 2 与 3 是同一个进程形态**（都是那本 `-c` 起的裸 socket，命令行里带自家签名），
差别只在 (b) —— 这一对才是"同一把尺的两态"，证明 (b) 承重。
1 是**另一种**占用者形态（`http.server`，命令行不含自家签名），它测的是 (a) 那一条腿：
(a) 假 ⇒ 不收。三遍合起来才把两条判据分别钉住，别说成"三遍只差一道判据"
（〔评审 N1〕第一版这段就是这么说过强的 —— "同一个形态"只对 2/3 成立。）
每个被杀的 PID 都是本探针自己 Popen 的那两个；起跑前 :8000 有人听着就直接中止，
不在别人的靶上做杀进程实验。
"""
import importlib
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".superpowers" / "t7"))
m = importlib.import_module("mut_wi3_teardown")

HTTP = [str(m.ROOT / ".venv" / "Scripts" / "python.exe"), "-X", "utf8", "-m",
        "http.server", "8000", "--bind", "127.0.0.1"]
FAKE_SRC = ("import socket,time; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); "
            "s.bind(('127.0.0.1',8000)); s.listen(8); time.sleep(300)"
            "  # 假 HUSH：scripts/run_human_journey.py --serve-only —— 命令行像，但不是本轮造的")
FAKE = [str(m.ROOT / ".venv" / "Scripts" / "python.exe"), "-X", "utf8", "-c", FAKE_SRC]

results = []


def occupy(argv):
    m.ROUND.clear()
    m.START_LISTENERS.clear()
    proc = subprocess.Popen(argv, cwd=str(m.ROOT))
    time.sleep(2.5)
    pids = m.netstat_pids()
    return proc, pids


def release(proc):
    if proc.poll() is None:
        subprocess.run(["taskkill", "/F", "/PID", str(proc.pid)], capture_output=True)
    time.sleep(1.0)


def case(name, argv, register_root):
    proc, pids = occupy(argv)
    report = ""
    try:
        if register_root:
            root, _trail = m.hush_root_and_trail(sorted(pids)[0]) if pids else (None, [])
            if root:
                m.ROUND.add(root)
                report = m.harvest(name)
            else:
                report = f"[{name}] 量不到根（这一遍作废，别当判据）"
        else:
            report = m.harvest(name)
    finally:
        alive_after = m.netstat_pids()
        if proc.poll() is None:          # 没收干净的（case 3 应该已经杀掉了）自己收，别留监听者
            release(proc)
    killed = proc.poll() is not None
    print(f"===== case {name} register_root={register_root} =====")
    print(report)
    print(f"[探针] 占用者起始={sorted(pids)} 收尾还在听={sorted(alive_after)} "
          f"进程存活={proc.poll() is None}")
    return pids, alive_after, report


print(f"[0] 起跑前 :8000 = {m.netstat_pids() or '（空）'}")
assert not m.netstat_pids(), "起跑前 :8000 上有人 —— 探针不跑（不在别人的靶上做杀进程实验）"

# 1 非 HUSH
p1, a1, r1 = case("1_nonhush", HTTP, False)
ok1 = ("不收（链上没有自家签名" in r1) and bool(a1)

# 2 假 HUSH：签名真、归属假
p2, a2, r2 = case("2_fakehush", FAKE, False)
ok2 = ("不在**本轮进程集" in r2 or "不在本轮进程集" in r2) and bool(a2)

# 3 同一个形态，登记进 ROUND ⇒ 必须杀得掉（证明 2 的"不收"是 (b) 给的）
p3, a3, r3 = case("3_owned", FAKE, True)
ok3 = ("处置：taskkill /T /PID" in r3) and (not a3)

m.ROUND.clear()
print("\n===== 判定 =====")
for label, ok in (("1 非 HUSH：不收且它还活着", ok1),
                  ("2 假 HUSH：(a)真(b)假 ⇒ 不收且它还活着", ok2),
                  ("3 同形态但根已登记进本轮 ⇒ 收得掉（闸是承重的）", ok3)):
    print(f"  [{'OK ' if ok else '不OK'}] {label}")
print(f"[探针] 收尾 :8000 = {m.netstat_pids() or '（空）'}")
rc = 0 if (ok1 and ok2 and ok3 and not m.netstat_pids()) else 1
print(f"probe_rc={rc}")
sys.exit(rc)
