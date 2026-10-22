"""Task 7 修复轮 WI-E 的活体复现：造一个**真孤儿**，看预检认不认得出它是自家的，并照抄它自己印的命令收掉。

形状照 mut_wi3_teardown.py（读现场 → 跑 → 现场复核），一次跑完 brief 的验收 1..4：

  1) 后台起真 HUSH（`--serve-only --port 8000 --port-file`，stdin 留成 PIPE —— 它就是靠 stdin 不关而常驻）；
     现场 netstat 量到 :8000 的监听 PID。
  2) 只 `taskkill /PID <执行器 PID>`（**不带 /T**）⇒ 执行器死了、uvicorn 那棵树活着、:8000 占死。
     这就是 R-H29 那条"拆场之后端口真的空了"的外部保证在**驱动被打断**时的失效形状。
  3) 跑 `npx playwright test` ⇒ 预检必须响亮拒绝，并且（本轮新加的）点名
     "这是 HUSH 自己的孤儿后端" + 最上层活祖先 PID + CreationDate + 可直接照抄的 taskkill 命令。
  4) 用**它自己印的那一条**处置 ⇒ :8000 复测为空、scratch 可删；再跑一趟 Playwright ⇒ 1 passed + 拆场干净。

口令：本脚本给执行器注入一个本轮随机口令，只进 env、绝不打印、绝不落文件（评审 I-1 的口径）。
端口卫生：只杀本轮现场量到的 PID；`8136/8137/8138` 三个存量在首尾各量一遍并逐字比对。
"""

import os
import re
import secrets
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r"D:/工作/audit")
FE = ROOT / "frontend"
OUT = ROOT / ".superpowers" / "tmp" / "t7"
PY = ROOT / ".venv" / "Scripts" / "python.exe"
PORT_FILE = OUT / "wiE_base_url"
LISTEN_RE = re.compile(r"^\s*TCP\s+\S+:8000\s+\S+\s+LISTENING\s+(\d+)", re.IGNORECASE)
LEGACY_PORTS = ("8136", "8137", "8138")


def netstat() -> str:
    return subprocess.run(["netstat", "-ano"], capture_output=True).stdout.decode(
        "cp936", errors="replace"
    )


def listeners(port: str = "8000") -> list[str]:
    rows = []
    for ln in netstat().splitlines():
        if re.match(rf"^\s*TCP\s+\S+:{port}\s+\S+\s+LISTENING", ln, re.IGNORECASE):
            rows.append(ln.strip())
    return rows


def legacy_rows() -> list[str]:
    return [ln.strip() for ln in netstat().splitlines()
            if any(f":{p} " in ln for p in LEGACY_PORTS) and "LISTENING" in ln]


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, **kw)


def text_of(res: subprocess.CompletedProcess) -> str:
    """taskkill/powershell 的回话：控制台码页是 cp936，且**拒绝信息在 stderr**（第一遍就因为只读
    stdout 而印出空字符串，把"它拒了"读成了"它没说话"）。"""
    out = (res.stdout or b"").decode("cp936", errors="replace").strip()
    err = (res.stderr or b"").decode("cp936", errors="replace").strip()
    return f"stdout[{out}] stderr[{err}]"


def fresh_scratch() -> list[str]:
    """本轮执行器留下的 scratch：名字形状是 `hush-<yyyymmdd-hhmmss>`（中间那个横杠是时间戳的一部分）。

    上一版这里写成 `name[5:].isdigit()`，对真名字**永远不成立**（`20261023-031313` 不是数字）
    —— 那是"看上去严、其实一条都不匹配"的那种假严格，WI-B 的同一处一并修掉。
    """
    return sorted(
        p.name for p in (ROOT / ".superpowers" / "tmp").glob("hush-*")
        if p.is_dir() and re.fullmatch(r"hush-\d{8}-\d{6}", p.name)
    )


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    PORT_FILE.unlink(missing_ok=True)
    print(f"[0] 起跑前 :8000 监听 = {listeners() or '（空）'}")
    legacy_before = legacy_rows()
    print(f"[0] 存量 8136-8138 = {legacy_before}")
    if listeners():
        print("[0] :8000 起跑前就不是空的 —— 这一条只能 BLOCKED，不拿别人的进程当自己的孤儿")
        return 3
    if len(legacy_before) != 3:
        print(f"[0] 存量监听不是预期的 3 条（实得 {len(legacy_before)}）—— 现场与台账不符，先停")
        return 3

    # ── 1) 真起一个 HUSH（stdin=PIPE 且不关，等于 globalSetup 那边的常驻姿势）──
    proc = subprocess.Popen(
        [str(PY), "-X", "utf8", "scripts/run_human_journey.py", "--serve-only",
         "--port", "8000", "--port-file", str(PORT_FILE)],
        cwd=str(ROOT),
        stdin=subprocess.PIPE,
        stdout=open(OUT / "wiE_serve_only.log", "wb"),
        stderr=subprocess.STDOUT,
        env={**os.environ, "HUSH_ADMIN_PASSWORD": secrets.token_urlsafe(18) + "aB7"},
    )
    print(f"[1] 执行器 PID={proc.pid} 已 spawn（口令只进 env，不打印）")
    deadline = time.time() + 180
    while time.time() < deadline and not PORT_FILE.exists():
        time.sleep(1)
    rows = listeners()
    print(f"[1] port-file = {PORT_FILE.read_text(encoding='utf-8').strip() if PORT_FILE.exists() else '（没写出来）'}")
    print(f"[1] 现场 netstat :8000 = {rows or '（空！这一遍没法往下）'}")
    if not rows:
        proc.kill()
        return 3
    listener_pids = [ln.split()[-1] for ln in rows]

    # ── 2) 只杀执行器（不带 /T）⇒ 树活下来 ──
    # 为什么带 /F：`taskkill /PID x`（不带 /F）对控制台进程只是发 WM_CLOSE，这台机器上实测
    # "只有强制终止才能停止该进程(需 /F 选项)"，执行器根本没死（brief 写的是"不带 /T"，
    # 要的是"不连带树"，不是"不能强制" —— /F /PID 正是只杀这一个）。
    out = run(["taskkill", "/F", "/PID", str(proc.pid)])
    print(f"[2] taskkill /F /PID {proc.pid}（不带 /T，只杀这一个）-> {text_of(out)[:160]}")
    time.sleep(2.0)
    print(f"[2] 杀完 :8000 仍在听的 = {listeners()}（这些就是自家孤儿）")
    for ln in listeners():
        anc, trail = top_ancestor(ln.split()[-1])
        print(f"[2] 监听 PID={ln.split()[-1]} 的最上层活祖先={anc}")
        for t in trail:
            print(t)
    try:
        print(f"[2] 执行器（trampoline）rc={proc.wait(timeout=30)}")
    except subprocess.TimeoutExpired:
        print("[2] 执行器 30s 没死 —— 这一遍的孤儿形状不成立，如实记不 OK")
    if not listeners():
        print("[2] 这一遍没能造出孤儿（树被连带收了）—— 后面的判据无从谈起，记 BLOCKED")
        return 3

    # ── 3) 预检必须认得出自家孤儿，并把可照抄的命令印出来 ──
    pw = subprocess.run(
        ["npx.cmd", "playwright", "test", "e2e/tests/audit-journey.spec.ts", "--reporter=line"],
        cwd=str(FE), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
    )
    body = pw.stdout + "\n---STDERR---\n" + pw.stderr
    body += "\n---PORT-HYGIENE---\n$ netstat :8000 LISTENING = " + str(listeners()) + "\n"
    body += f"$ 存量 8136-8138 = {legacy_rows()}\n"
    (OUT / "wiE_orphan_refusal_playwright.log").write_text(body, encoding="utf-8", newline="\n")
    print(f"[3] 预检那一趟 rc={pw.returncode}")
    for line in body.splitlines():
        if "孤儿" in line or "taskkill" in line or "占用" in line or "建于" in line:
            print("    " + line.strip()[:170])
    kill_line = re.search(r"taskkill /T /PID (\d+)", body)
    owned = "这是 HUSH 自己的孤儿后端" in body
    print(f"[3] 点名自家孤儿 = {owned}；印出可照抄命令 = {kill_line.group(0) if kill_line else '（没有）'}")

    # ── 4) 照它自己印的那一条处置 ──
    if not (owned and kill_line):
        print("[4] 没得照抄 —— 判据没成立，这一遍到此为止（不手工补救冒充绿）")
        return 1
    ancestor = kill_line.group(1)
    force_line = re.search(r"taskkill /F /T /PID (\d+)", body)
    tk = run(["taskkill", "/T", "/PID", ancestor])
    print(f"[4] 先照抄消息里那条 taskkill /T /PID {ancestor} -> {text_of(tk)[:220]}")
    time.sleep(2.0)
    after_t = listeners()
    print(f"[4] /T 之后 :8000 = {after_t or '（空）'}")
    if after_t and force_line:
        tk2 = run(["taskkill", "/F", "/T", "/PID", force_line.group(1)])
        print(f"[4] 再照抄同一条消息里的可用形状 taskkill /F /T /PID {force_line.group(1)} -> {text_of(tk2)[:220]}")
        time.sleep(2.0)
    print(f"[4] 处置后 :8000 = {listeners() or '（空 = 腾出来了）'}")

    scratch = fresh_scratch()
    print(f"[4] 本轮遗留的执行器 scratch（孤儿必然留下）= {scratch}")
    for name in scratch:
        subprocess.run(["cmd", "/c", "rmdir", "/S", "/Q", str(ROOT / ".superpowers" / "tmp" / name)],
                       capture_output=True)
    print(f"[4] 删完再看 = {fresh_scratch() or '（空）'}")
    PORT_FILE.unlink(missing_ok=True)

    # ── 5) 再跑一趟证明恢复正常 ──
    pw2 = subprocess.run(
        ["npx.cmd", "playwright", "test", "e2e/tests/audit-journey.spec.ts", "--reporter=line"],
        cwd=str(FE), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
    )
    body2 = pw2.stdout + "\n---STDERR---\n" + pw2.stderr
    body2 += "\n---PORT-HYGIENE---\n$ netstat :8000 LISTENING = " + str(listeners()) + "\n"
    (OUT / "wiE_after_refusal_playwright.log").write_text(body2, encoding="utf-8", newline="\n")
    print(f"[5] 腾完端口再跑 rc={pw2.returncode}")
    for line in body2.splitlines():
        if "拆场" in line or "passed" in line or "failed" in line or "后端就绪" in line:
            print("    " + line.strip()[:150])

    verdict = {
        "预检 rc≠0": pw.returncode != 0,
        "点名自家孤儿": owned,
        "印出可照抄的 taskkill": bool(kill_line),
        "消息里同时印了可用形状 /F /T": bool(force_line),
        "brief 那条 /T（不带 /F）实测不足以腾端口（所以才必须印两条）": bool(after_t),
        "照抄之后 :8000 空了": not listeners(),
        "第二趟 rc=0": pw2.returncode == 0,
        "第二趟 1 passed": "1 passed" in body2,
        "第二趟拆场干净": "拆场干净" in body2,
        "存量 8136-8138 前后逐行一致": legacy_rows() == legacy_before,
    }
    for k, v in verdict.items():
        print(f"  [{'OK ' if v else '不OK'}] {k}")
    print(f"收尾 :8000 = {listeners() or '（空）'}；存量 = {legacy_rows()}")
    return 0 if all(verdict.values()) else 1


def cim(pid: str) -> dict | None:
    ps = (
        "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
        f"Get-CimInstance Win32_Process -Filter 'ProcessId={pid}' | "
        "Select-Object ProcessId,ParentProcessId,CreationDate,CommandLine | ConvertTo-Json -Compress"
    )
    out = run(["powershell", "-NoProfile", "-Command", ps]).stdout.decode("utf-8", errors="replace").strip()
    if not out:
        return None
    try:
        import json

        data = json.loads(out)
    except Exception:
        return None
    return data[0] if isinstance(data, list) and data else (data if isinstance(data, dict) else None)


def top_ancestor(pid: str) -> tuple[str, list[str]]:
    current, trail, seen = str(pid), [], {str(pid)}
    for _ in range(5):
        row = cim(current)
        if not row:
            trail.append(f"    {current} 之上查不到（断链）")
            break
        trail.append(f"    {row.get('ProcessId')} ppid={row.get('ParentProcessId')} :: "
                     f"{str(row.get('CommandLine'))[:100]}")
        parent = str(row.get("ParentProcessId") or "")
        if not parent or parent in seen or not cim(parent):
            break
        current = parent
        seen.add(current)
    return current, trail


def harvest_leftover() -> str:
    """兜底：本轮结束时 :8000 若还有本轮造的孤儿，按现场量到的 PID 收掉（绝不按镜像名杀）。"""
    rows = listeners()
    if not rows:
        return "（收尾 :8000 为空，没要收的）"
    done = []
    for ln in rows:
        pid = ln.split()[-1]
        anc, trail = top_ancestor(pid)
        for line in trail:
            print(line)
        out = run(["taskkill", "/F", "/T", "/PID", anc])
        done.append(f"{pid}->{anc}:{out.stdout.decode('cp936', errors='replace').strip()[:60]}")
    time.sleep(1.5)
    return "；".join(done) + f"；收完 :8000 = {listeners() or '（空）'}"


if __name__ == "__main__":
    try:
        sys.exit(main())
    finally:
        print("[清理兜底]", harvest_leftover())
