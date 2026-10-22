"""Task 7 修复轮 2 WI-G 的证据本：两个已提交的工具脚本，动手杀之前必须先证明那个 PID 是自己造的（R-H48）。

靶（都在 tracked 的 `.superpowers/t7/`）：
  * `wiE_own_orphan.py::harvest_leftover()` —— 旧版对收尾那一刻 :8000 上的**每一个**监听 PID
    无条件下 `taskkill /F /T /PID <最上层祖先>`；
  * `wiE_minor_f.py` 的 `finally` —— 同一形状，少了 `/T`。
复审 N-1 的原话是"起跑后门有效，中途若被别人占了，收尾就把别人的整棵子树端掉"。

四条都是**判别式**的（不许只演示正例）：

  A 反例（非 HUSH 占用者）：本驱动用 `.venv/Scripts/python.exe -X utf8 -m http.server 8000 --bind 127.0.0.1`
    造一个**不是 HUSH** 的占用者，然后**另起进程**跑两个脚本的收尾路径（`--harvest-only`）
    ⇒ 必须印"不收"，且**跑完之后 netstat 上那个 PID 还在**（前后各量一次，两个 PID 相同）。
    收干净由本驱动自己来：只杀**自己 Popen 的那个**（PID 从 netstat 现量 + 后代集核对），并把这条写进日志。
  B 反例（像 HUSH 但不是本轮造的）：命令行里塞 `run_human_journey.py` 字样、实际是个裸 socket 监听 8000 的
    假 HUSH ⇒ 判据 (a) 真、判据 (b) 假 ⇒ 必须走"**印出来、不杀**"那一支，PID 同样必须活着。
    （A 只测 (a) 假，B 才测 (b) 假 —— 少了 B，(b) 这道闸就是没吃过判据的装饰。）
  C 正例：`wiE_own_orphan.py --make-orphan-and-harvest` ⇒ 真孤儿必须收得掉，且 stdout 里要同时出现
    dry-run 那一遍的"会收…不动手"与真收那一遍的"⇒ 收："（`--dry-run` 不是装饰）。
  D scratch 闸：造一个**上一轮的**目录（名字合法、mtime 回到 26 小时前）⇒ 脚本**不许删它**；
    同一遍里本轮执行器泄漏的那个 `hush-*` 必须被删掉（一正一反，才叫闸）。

端口卫生：:8000 只归 HUSH；8136/8137/8138 三条存量首尾逐行比对；绝不按镜像名批量杀。
口令：本脚本不注入口令，也不打印 env。
"""

import hashlib
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r"D:/工作/audit")
T7 = ROOT / ".superpowers" / "t7"
PY = ROOT / ".venv" / "Scripts" / "python.exe"
OUT = ROOT / ".superpowers" / "tmp" / "t7fix2"
SCRATCH_PARENT = ROOT / ".superpowers" / "tmp"
SELF = T7 / "wiG_orphan_guard.py"
OWN = T7 / "wiE_own_orphan.py"
MINF = T7 / "wiE_minor_f.py"
WIF = T7 / "wiF_orphan_root.py"
TARGETS = [OWN.name, MINF.name, WIF.name, "mut_wi3_teardown.py"]
LOG: list[str] = []  # 驱动自己的处置行都攒在这里（refusal_case 与 main 共用）
LEGACY_PORTS = ("8136", "8137", "8138")

HTTP_ARGS = ["-m", "http.server", "8000", "--bind", "127.0.0.1"]

# **必须单行**：`Get-CimInstance … CommandLine` 我是按行解析的，多行的 `-c` 代码在第一个换行处就断了 ——
# B 那支第一遍因此量不到签名串（判据(a)=False），测的其实是 (a) 假那一支，白跑一遍（读数在 wiG_run2.txt）。
FAKE_HUSH_SRC = ("import socket,time; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); "
                 "s.bind(('127.0.0.1',8000)); s.listen(8); time.sleep(300)"
                 "  # 假 HUSH：scripts/run_human_journey.py --serve-only —— 命令行像，但不是本轮造的")
# -c 的**命令行本身**含自家签名 ⇒ 判据 (a) 真；它不是靶脚本那一遍 spawn 的 ⇒ 判据 (b) 假。
# 这一支才是 (b) 那道闸的单独读数（A 那支只测 (a) 假）。
FAKE_ARGS = ["-c", FAKE_HUSH_SRC]

# E 反证要摘的那两道闸（`wiE_own_orphan.py::harvest_leftover` 里判据 (b) 的两处 `continue`）。
# 摘法只删 `continue`，保留"不收"那句 append ⇒ 它会**一边说着不收一边往下杀**，
# 正好把"那个 PID 活着到底是闸给的，还是运气"这一问题单独量出来（锚点唯一性由 probe 自己断言）。
GUARD_B = ('        if not b:\n'
           '            done.append(f"{pid}:不收（像 HUSH，但不在本轮进程集 {sorted(ROUND)} 里 —— 印出来交给人）")\n'
           '            continue\n')
GUARD_B_DEAD = ('        if not b:\n'
                '            done.append(f"{pid}:不收（像 HUSH，但不在本轮进程集 {sorted(ROUND)} 里 —— 印出来交给人）")\n')
GUARD_ROOT = ('        if root not in ROUND:\n'
              '            done.append(f"{pid}:不收（子树根 {root} 不在本轮进程集里）")\n'
              '            continue\n')
GUARD_ROOT_DEAD = ('        if root not in ROUND:\n'
                   '            done.append(f"{pid}:不收（子树根 {root} 不在本轮进程集里）")\n')


def netstat() -> str:
    return subprocess.run(["netstat", "-ano"], capture_output=True).stdout.decode("cp936", errors="replace")


def listener_pids(port: int = 8000) -> list[str]:
    pat = re.compile(rf"^\s*TCP\s+\S+:{port}\s+\S+\s+LISTENING\s+(\d+)", re.IGNORECASE)
    return [m.group(1) for ln in netstat().splitlines() if (m := pat.match(ln))]


def legacy_rows() -> list[str]:
    return [ln.strip() for ln in netstat().splitlines()
            if any(f":{p} " in ln for p in LEGACY_PORTS) and "LISTENING" in ln]


def snapshot() -> dict[str, tuple[str, str]]:
    ps = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-CimInstance Win32_Process | "
          "ForEach-Object { '{0}|{1}|{2}' -f $_.ProcessId, $_.ParentProcessId, $_.CommandLine }")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True).stdout.decode(
        "utf-8", errors="replace")
    table: dict[str, tuple[str, str]] = {}
    for ln in out.splitlines():
        parts = ln.split("|", 2)
        if len(parts) >= 2 and parts[0].strip().isdigit():
            table[parts[0].strip()] = (parts[1].strip(), parts[2] if len(parts) > 2 else "")
    return table


def descendants_of(pid: str, table: dict[str, tuple[str, str]]) -> set[str]:
    out: set[str] = set()
    queue = [str(pid)]
    while queue:
        parent = queue.pop(0)
        for child, (ppid, _) in table.items():
            if ppid == parent and child not in out:
                out.add(child)
                queue.append(child)
    return out


def spawn_listener(args: list[str]) -> subprocess.Popen:
    p = subprocess.Popen([str(PY), "-X", "utf8", *args], cwd=str(ROOT),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.time() + 30
    while time.time() < deadline and not listener_pids():
        time.sleep(0.5)
    return p


def kill_mine(proc: subprocess.Popen, log: list[str], label: str) -> list[str]:
    """本驱动**自己 Popen 的**那一个：PID 从 netstat 现量，且必须在自己的后代集里，才动手。
    这是 R-H48 允许的唯一一种杀（被杀的一定是本轮自己造的）。"""
    table = snapshot()
    mine = {str(proc.pid)} | descendants_of(str(proc.pid), table)
    alive = listener_pids()
    for pid in alive:
        if pid in mine:
            res = subprocess.run(["taskkill", "/F", "/T", "/PID", pid], capture_output=True)
            line = (f"[{label}] 我收自己造的：taskkill /F /T /PID {pid}"
                    f"（依据：本驱动 Popen pid={proc.pid} 的后代集 {sorted(mine)}）-> "
                    f"{res.stdout.decode('cp936', errors='replace').strip()[:90]}")
        else:
            line = f"[{label}] PID {pid} 不在本驱动后代集 {sorted(mine)} 里 —— **不收，不杀**"
        print(line)
        log.append(line)
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        log.append(f"[{label}] 我自己 Popen 的 {proc.pid} 20s 没退（不换成 /IM 批量杀），如实记录")
    return log


def run_target(script: Path, extra: list[str], tag: str, log: list[str]) -> tuple[int, str]:
    """跑靶脚本的收尾路径。rc 从**这次调用**取，写进同一件工件（复审 Minor：rc 只在散文里）。"""
    res = subprocess.run([str(PY), "-X", "utf8", str(script), *extra],
                         cwd=str(ROOT), capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=900)
    body = f"$ {PY.name} -X utf8 {script.name} {' '.join(extra)}\nrc={res.returncode}\n{res.stdout}\n"
    if res.stderr:
        body += "---STDERR---\n" + res.stderr + "\n"
    (OUT / f"{tag}.txt").write_text(body, encoding="utf-8", newline="\n")
    log.append(f"[{tag}] rc={res.returncode}（工件 {tag}.txt）")
    for ln in body.splitlines():
        if any(k in ln for k in ("归属", "不收", "收：", "dry-run", "处置完毕", "scratch")):
            print(f"    [{tag}] " + ln.strip()[:170])
    return res.returncode, body


def refusal_case(label: str, script: Path, args: list[str]) -> tuple[int, str, list[str], list[str], subprocess.Popen]:
    """靶脚本先起（--harvest-only --wait 8），3s 后落下占用者 ⇒ 对那一遍而言是"**中途**新出现的"，
    而它不在那一遍的本轮进程集里 ⇒ 必须走"印出来、不杀"。返回前后两次的 netstat 现量与那个占用者。"""
    target = subprocess.Popen(
        [str(PY), "-X", "utf8", str(script), "--harvest-only", "--wait", "8"],
        cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace")
    time.sleep(3.0)
    occupant = spawn_listener(args)
    before = listener_pids()
    stdout, stderr = target.communicate(timeout=300)
    after = listener_pids()
    body = (
        f"$ {script.name} --harvest-only --wait 8  rc={target.returncode}\n"
        f"$ 中途落下的占用者 netstat 现量 = {before}（驱动 Popen pid={occupant.pid}）\n"
        f"{stdout}\n---STDERR---\n{stderr}\n"
        f"$ 跑完之后 netstat 现量 = {after}\n"
    )
    # 收干净才许下一遍起跑：否则下一遍会同时看见两个监听者，"前后同一个 PID"那条就不是判据而是巧合
    for line in kill_mine(occupant, LOG, "收尾/" + label):
        print(line)
    time.sleep(1.0)
    idle = listener_pids()
    body += f"$ 驱动收完自己那个占用者之后 netstat = {idle or '（空）'}\n"
    (OUT / f"wiG_{label}_{script.stem}.txt").write_text(body, encoding="utf-8", newline="\n")
    log_line = (f"[{label}/{script.stem}] rc={target.returncode} 前={before} 后={after} "
                f"驱动收完={idle}（工件 wiG_{label}_{script.stem}.txt）")
    print(log_line)
    for ln in body.splitlines():
        if any(k in ln for k in ("归属", "不收", "已收", "⇒", "dry-run")):
            print("    " + ln.strip()[:170])
    return target.returncode, body, before, after, idle


def guard_removal_probe() -> tuple[int, str, bool, bool]:
    """E：把 `wiE_own_orphan.py` 里 (b) 那道闸（两处 `continue`）摘掉，再跑一遍 B 的反例。

    期望正好反过来：那个"命令行像 HUSH、但不是本轮造的"的 PID **被杀掉** ⇒ 证明 A/B 那两遍的
    "PID 还活着"是这道闸给的，不是运气。姿势 = 读字节 → 定点改坏 → 跑 → 写回 → 比 md5。
    被杀的一定是本驱动自己 Popen 的那个假监听者（不是别人的进程）。
    """
    original = OWN.read_bytes()
    before_md5 = hashlib.md5(original).hexdigest()
    text = original.decode("utf-8")
    for anchor in (GUARD_B, GUARD_ROOT):
        assert text.count(anchor) == 1, f"摘闸锚点命中 {text.count(anchor)} 次：{anchor!r}"
    mutated = text.replace(GUARD_B, GUARD_B_DEAD, 1).replace(GUARD_ROOT, GUARD_ROOT_DEAD, 1)
    OWN.write_bytes(mutated.encode("utf-8"))
    try:
        target = subprocess.Popen([str(PY), "-X", "utf8", str(OWN), "--harvest-only", "--wait", "8"],
                                  cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, encoding="utf-8", errors="replace")
        time.sleep(3.0)
        occupant = spawn_listener(FAKE_ARGS)
        before = listener_pids()
        stdout, stderr = target.communicate(timeout=300)
        after = listener_pids()
        try:
            occupant.wait(timeout=20)
        except subprocess.TimeoutExpired:
            pass
    finally:
        # 还原必须无条件：communicate 超时/ KeyboardInterrupt 都可能砸在这一遍中间，
        # 而"靶脚本留在被摘闸的状态"比这条反证本身值钱得多（本仓的 md5 姿势就是这个意思）。
        OWN.write_bytes(original)
    after_md5 = hashlib.md5(OWN.read_bytes()).hexdigest()
    body = (f"$ wiE_own_orphan.py --harvest-only --wait 8   # (b) 那道闸被摘掉\nrc={target.returncode}\n"
            f"$ 摘闸前 netstat 现量 = {before}\n{stdout}\n---STDERR---\n{stderr}\n"
            f"$ 摘闸后 netstat 现量 = {after}（空 = 那个不是本轮造的 PID 被杀了）\n"
            f"$ 还原 md5：{before_md5} -> {after_md5} {'OK' if after_md5 == before_md5 else '不OK'}\n")
    (OUT / "wiG_E_guard_dead.txt").write_text(body, encoding="utf-8", newline="\n")
    for ln in body.splitlines():
        if any(k in ln for k in ("rc=", "现量", "已收", "摘闸")):
            print("    [E] " + ln.strip()[:170])
    survived = bool(after)
    if survived:  # 闸摘了还活着 ⇒ 反证不成立（说明 B 那遍的"不收"本来就不是靠 (b)），如实记下来
        kill_mine(occupant, LOG, "E 收尾")
    return target.returncode, body, survived, after_md5 == before_md5


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    log = LOG
    md5_before = {f: hashlib.md5((T7 / f).read_bytes()).hexdigest() for f in TARGETS}
    print(f"[0] :8000 起跑前 = {listener_pids() or '（空）'}")
    legacy_before = legacy_rows()
    print(f"[0] 存量 8136-8138 = {legacy_before}")
    if listener_pids():
        print("[0] :8000 起跑前就不是空的 —— BLOCKED（不拿别人的进程当靶）")
        return 3
    if len(legacy_before) != 3:
        print(f"[0] 存量监听不是 3 条（实得 {len(legacy_before)}）—— 现场与台账不符，先停")
        return 3

    # ── A / B：都是"中途新出现的占用者"，靠 --wait 8 + 3s 后落下占用者做到 ──
    # （不等这一会儿，refusal 落进"起跑前就在 :8000"那一支，(b) 这道闸就没被单独走到 —— 那是假判别式。）
    print("[A] 非 HUSH 占用者（http.server 8000）")
    rc_a1, body_a1, a_before, a_mid, a_idle1 = refusal_case("A", OWN, HTTP_ARGS)
    rc_a2, body_a2, a2_before, a_after, a_idle2 = refusal_case("A", MINF, HTTP_ARGS)
    print(f"[A] 两遍各自收完：own 那遍收后={a_idle1 or '（空）'} minf 那遍收后={a_idle2 or '（空）'}")

    print("[B] 假 HUSH 占用者（单行裸 socket + 命令行含 run_human_journey.py 字样）")
    rc_b1, body_b1, b_before, b_mid, b_idle1 = refusal_case("B", OWN, FAKE_ARGS)
    rc_b2, body_b2, b2_before, b_after, b_idle2 = refusal_case("B", MINF, FAKE_ARGS)
    print(f"[B] 两遍各自收完：own 那遍收后={b_idle1 or '（空）'} minf 那遍收后={b_idle2 or '（空）'}")

    # ── C：正例，真孤儿必须收得掉（含 --dry-run 那一遍的对照）──
    print("[C] 真孤儿正例：wiE_own_orphan.py --make-orphan-and-harvest")
    rc_c, body_c = run_target(OWN, ["--make-orphan-and-harvest"], "wiG_C_own", log)

    # ── D：scratch 的 mtime 地界 ──
    old_name = time.strftime("hush-%Y%m%d-%H%M%S", time.localtime(time.time() - 26 * 3600))
    old_dir = SCRATCH_PARENT / old_name
    old_dir.mkdir(parents=True, exist_ok=True)
    old_stamp = int(time.time()) - 26 * 3600
    os.utime(old_dir, (old_stamp, old_stamp))
    mtime_before = old_dir.stat().st_mtime
    print(f"[D] 造一个上一轮的 scratch：{old_name}（mtime={time.strftime('%F %T', time.localtime(mtime_before))}，"
          f"本轮起跑在 {time.strftime('%F %T')}）")
    rc_d, body_d = run_target(OWN, ["--make-orphan-and-harvest"], "wiG_D_own", log)
    d_survived = old_dir.exists()
    print(f"[D] 跑完之后那个旧目录还在不在 = {d_survived}")
    log.append(f"[D] 旧 scratch {old_name}：mtime={mtime_before}，跑完两个收尾路径后 exists={d_survived}")
    if d_survived:
        subprocess.run(["cmd", "/c", "rmdir", "/S", "/Q", str(old_dir)], capture_output=True)
        print(f"[D] 我删我自己造的对照目录 = {not old_dir.exists()}")

    # ── E：反证 —— 把 (b) 那道闸摘掉，同一个假 HUSH 就会被杀掉（这才证明那道闸是承重的，不是装饰）──
    print("[E] 摘掉 (b) 那道闸的反证（读字节→改→跑→写回→比 md5）")
    e_rc, e_body, e_survived, e_md5_ok = guard_removal_probe()
    print(f"[E] 摘闸那一遍：rc={e_rc}，占用者是否活着={e_survived}，还原 md5 一致={e_md5_ok}")

    joined_a = body_a1 + body_a2
    joined_b = body_b1 + body_b2
    verdict = {
        "A 非 HUSH：own 的收尾印了『链上没有自家签名』": "链上没有自家签名" in body_a1,
        "A 非 HUSH：minor_f 的收尾印了『链上没有自家签名』": "链上没有自家签名" in body_a2,
        "A 非 HUSH：own 那一遍前后是同一个 PID（收尾没动手）": bool(a_before) and a_before == a_mid,
        "A 非 HUSH：minor_f 那一遍前后是同一个 PID（收尾没动手）": bool(a2_before) and a2_before == a_after,
        "A 非 HUSH：两遍都由驱动自己收干净（不留监听者）": not a_idle1 and not a_idle2,
        "A 非 HUSH：两个收尾路径都没动 taskkill":
            "⇒ 收" not in joined_a and "taskkill /F" not in joined_a.replace("不会", ""),
        "B 假 HUSH：own 走的是『像 HUSH，但不在本轮进程集里』那一支": "像 HUSH，但不在本轮进程集" in body_b1,
        "B 假 HUSH：minor_f 走的是『像 HUSH，但不是本轮造的』那一支": "像 HUSH，但不是本轮造的" in body_b2,
        "B 假 HUSH：own 那一遍前后是同一个 PID（(a) 真 (b) 假 ⇒ 没动手）": bool(b_before) and b_before == b_mid,
        "B 假 HUSH：minf 那一遍前后是同一个 PID": bool(b2_before) and b2_before == b_after,
        "B 假 HUSH：两遍都由驱动自己收干净": not b_idle1 and not b_idle2,
        "C 正例：真孤儿收得掉（脚本 rc=0 且收尾 :8000 空）": rc_c == 0 and not listener_pids(),
        "C 正例：归属依据印在 stdout 里（判据 a + 判据 b）": "判据(a)" in body_c and "判据(b)" in body_c,
        "C 正例：--dry-run 那一遍只印不动手（会收…但 --dry-run 不杀）": "会收 taskkill /F /T /PID" in body_c,
        "C 正例：真收那一遍动手了（own 的措辞是『:已收』）": "已收" in body_c,
        "D scratch：上一轮的旧目录没被删（mtime 闸）": d_survived,
        "D scratch：本轮泄漏的那个被删了": "删完再看本轮 scratch = （空）" in body_d,
        # E 那三行原来**不在判定表里** ⇒ 摘闸的反证即使翻成"占用者还活着"，本驱动照样 all()==True、
        # 照样 rc=0 报绿。承重测试不能只印在 stdout 上就完事（本仓抓过六次的那一族）。
        "E 反证（承重）：摘掉 (b) 之后那个『不是本轮造的』占用者确实被杀掉了": not e_survived,
        "E 反证：摘闸遍里它一边印『不收』一边往下杀（这才说明 A/B 的『不收』是 (b) 给的）":
            "不收（像 HUSH" in e_body and ":已收" in e_body,
        "E 反证：摘闸遍的靶文件按 md5 还原一致": e_md5_ok,
        "对照目录已收回（不往 .superpowers/tmp 里留垃圾）": not old_dir.exists(),
        "存量 8136-8138 首尾逐行一致": legacy_rows() == legacy_before,
        ":8000 收尾为空": not listener_pids(),
        "四个靶文件的字节没被本驱动改过（md5 首尾一致）": all(
            hashlib.md5((T7 / f).read_bytes()).hexdigest() == v for f, v in md5_before.items()
        ),
    }
    print(f"[9] 判定：")
    for k, v in verdict.items():
        print(f"  [{'OK ' if v else '不OK'}] {k}")
    (OUT / "wiG_driver_log.txt").write_text(
        "\n".join(log) + "\n\n判定：\n" + "\n".join(f"{'OK ' if v else '不OK'} {k}" for k, v in verdict.items()) + "\n",
        encoding="utf-8", newline="\n")
    print(f"收尾 :8000 = {listener_pids() or '（空）'}；存量 = {legacy_rows()}")
    return 0 if all(verdict.values()) else 1


if __name__ == "__main__":
    print(f"[x] 本驱动 sha 只读不改靶：{hashlib.md5(OWN.read_bytes()).hexdigest()[:8]} / "
          f"{hashlib.md5(MINF.read_bytes()).hexdigest()[:8]}")
    sys.exit(main())
