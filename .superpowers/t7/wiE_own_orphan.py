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

── 修复轮 2（WI-G，裁定 R-H48）：动手杀之前必须先证明那个 PID 是自己造的 ──

上面那句"端口卫生"以前是**散文**：`harvest_leftover()` 对收尾那一刻 :8000 上的**每一个**监听 PID
无条件下 `taskkill /F /T`（还杀的是"最上层祖先"= 复审 N-1 里那个 Playwright CLI），
起跑前的门（`:80` 现场量 listeners，非空就 `return 3`）只管起跑，**中途被别人占了就在收尾端掉别人的树**。
现在这四处一起改：

  (a) 命令行匹配自家签名（`run_human_journey.py` / `uvicorn app.main:app --host 127.0.0.1 --port 8000`）
      —— 与 `frontend/e2e/hush-port.ts::looksLikeHush()` 同一条判据；
  (b) 该 PID 在**本轮进程集** `ROUND` 里 = 本轮自己 spawn 的那个 `proc.pid`，或它**还活着时**抓到的后代
      （语义照 `scripts/hush_server.py::descendant_pids`：孩子一死，进程表里那条父子关系就查不回来，
      所以必须在执行器活着的时候先把孙子登记下来）；
  只满足 (a) 不满足 (b)（"像 HUSH 但不是我这轮造的"）⇒ **印出来、不杀**。
  杀之前重取一次 `listeners()`：起跑前就在的那一个 PID 一律不收；处置对象是**自家子树根**，不是最上层祖先。
  `fresh_scratch()` 补 `st_mtime >= started` 那道闸（语义照 `mut_wi3_teardown.py::fresh_scratch_dirs`：
  早的宽 glob 删过别人 2026-10-22 的 scratch，`name[5:].isdigit()` 那一版又对真名字永远不成立）。
  `--dry-run`（默认 false）走同一条判据、只印不杀；`--harvest-only` 单跑收尾那一段，方便反例可重跑。
"""

import argparse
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

HUSH_EXEC = re.compile(r"[\\/]run_human_journey\.py")
HUSH_UVICORN = re.compile(r"uvicorn app\.main:app --host 127\.0\.0\.1 --port 8000(\s|$)")
CHAIN_LIMIT = 12
ROUND: set[str] = set()
START_LISTENERS: set[str] = set()
STARTED = 0.0  # 本轮起跑时刻（fresh_scratch 的 mtime 地界就靠它）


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


def looks_like_hush(cmdline: str) -> bool:
    """判据 (a)：命令行像不像 HUSH 自己起的。与 `hush-port.ts::looksLikeHush()` 同一条，两侧各自实现。"""
    return bool(HUSH_EXEC.search(cmdline) or HUSH_UVICORN.search(cmdline))


def snapshot() -> dict[str, tuple[str, str]]:
    """pid -> (ppid, commandline)。一次 CIM 全量（照 `scripts/hush_server.py::process_table` 的姿势，
    只是这里连命令行一起要 —— 判据 (a) 靠它）。查不到就是查不到：返回空表，调用方据此**不杀**。"""
    ps = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-CimInstance Win32_Process | "
          "ForEach-Object { '{0}|{1}|{2}' -f $_.ProcessId, $_.ParentProcessId, $_.CommandLine }")
    out = run(["powershell", "-NoProfile", "-Command", ps]).stdout.decode("utf-8", errors="replace")
    table: dict[str, tuple[str, str]] = {}
    for ln in out.splitlines():
        parts = ln.split("|", 2)
        if len(parts) >= 2 and parts[0].strip().isdigit():
            table[parts[0].strip()] = (parts[1].strip(), parts[2] if len(parts) > 2 else "")
    return table


def descendants_of(pid: str, table: dict[str, tuple[str, str]]) -> set[str]:
    """照 `scripts/hush_server.py::descendant_pids` 的语义：BFS + 环路保护，返回全部后代。"""
    out: set[str] = set()
    queue = [str(pid)]
    while queue:
        parent = queue.pop(0)
        for child, (ppid, _) in table.items():
            if ppid == parent and child not in out:
                out.add(child)
                queue.append(child)
    return out


def register_round(spawned_pid: str) -> set[str]:
    """判据 (b) 的取证时刻：**孩子还活着的时候**把它和它的后代一起登记进本轮进程集。"""
    table = snapshot()
    mine = {str(spawned_pid)} | descendants_of(str(spawned_pid), table)
    ROUND.update(mine)
    return mine


def chain_rows(pid: str, table: dict[str, tuple[str, str]]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    cur, seen = str(pid), set()
    while cur and cur not in seen and len(rows) < CHAIN_LIMIT:
        seen.add(cur)
        if cur not in table:
            rows.append({"pid": cur, "ppid": "", "cmdline": "", "missing": "1"})
            break
        ppid, cmdline = table[cur]
        rows.append({"pid": cur, "ppid": ppid, "cmdline": cmdline, "missing": ""})
        if not ppid or ppid == "0":
            break
        cur = ppid
    return rows


def hush_root(pid: str, table: dict[str, tuple[str, str]]) -> str:
    """自家子树根 = 链上**最后一个**命令行匹配自家签名的那一行（链自下而上收集）。量不到 ⇒ ''。"""
    rows = chain_rows(pid, table)
    found = [r["pid"] for r in rows if not r["missing"] and looks_like_hush(r["cmdline"])]
    return found[-1] if found else ""


def ownership_basis(pid: str, table: dict[str, tuple[str, str]]) -> tuple[bool, bool, str]:
    """返回 (a 链上匹配自家签名, b 本轮造的, 给人看的依据)。两条**都**满足才算自家的（R-H48）。

    (a) 必须在**链上**判，不能只看监听者自己的命令行：本机实测 uvicorn 重载器的子进程（就是拿住
    :8000 的那一行）命令行只有 `-X utf8 -m uvicorn app.main:app`，`--host/--port` 在父那一行 ——
    只看自己那一行会把**真孤儿读成别人的**（WI-G 第一遍就红在这儿：27768 被拒收，端口留着没人收）。
    """
    root = hush_root(pid, table)
    a = bool(root)
    b = bool(root) and root in ROUND and pid in ROUND
    cmdline = table.get(pid, ("", ""))[1]
    root_cmdline = table.get(root, ("", ""))[1] if root else ""
    lines = [
        f"  [归属] 监听 PID={pid} 判据(a) 链上匹配自家签名 = {a}（监听者自己的行={cmdline[:70]!r}）",
        f"  [归属] 自家子树根 = {root or '（量不到）'}（根那一行的命令行={root_cmdline[:80]!r}）",
        f"  [归属] 监听 PID={pid} 判据(b) 在本轮进程集里 = {b}"
        f"（根 {root in ROUND if root else False} / 监听者 {pid in ROUND}；本轮进程集={sorted(ROUND)}）",
        f"  [归属] 监听 PID={pid} 起跑前就在 :8000 上 = {pid in START_LISTENERS}（在 ⇒ 一定不是本轮造的）",
    ]
    return a, b, "\n".join(lines)


def fresh_scratch(started: float) -> list[str]:
    """本轮执行器留下的 scratch：名字形状是 `hush-<yyyymmdd-hhmmss>`（中间那个横杠是时间戳的一部分），
    **并且** mtime 不早于本轮起跑（WI-G：上一版只按名字删，把别人上一轮的目录也算成我的）。

    两个写法都错过，都记在案：第一版是宽 glob `hush-*`，把 2026-10-22 遗留的目录一起删了（越界）；
    第二版改成 `name[5:].isdigit()`，对真名字 `20261023-031313` **永远不成立**（假严格）。
    """
    return sorted(
        p.name for p in (ROOT / ".superpowers" / "tmp").glob("hush-*")
        if p.is_dir() and re.fullmatch(r"hush-\d{8}-\d{6}", p.name) and p.stat().st_mtime >= started
    )


def main(dry_run: bool = False) -> int:
    global STARTED
    STARTED = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    PORT_FILE.unlink(missing_ok=True)
    print(f"[0] 起跑前 :8000 监听 = {listeners() or '（空）'}")
    START_LISTENERS.update(ln.split()[-1] for ln in listeners())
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
    # 取证时刻在执行器**还活着**的时候：它一死，进程表里那条父子关系就查不回来（hush_server.py
    # 的 `descendant_pids` 文档里写的就是这件事）—— 收尾要杀的每一个 PID 都得在这一刻登记过。
    mine = register_round(str(proc.pid))
    print(f"[1] 本轮进程集登记（spawn pid + 活着时抓到的后代）= {sorted(mine)}")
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
        pid = ln.split()[-1]
        table = snapshot()
        print(f"[2] 监听 PID={pid} 的自家子树根={hush_root(pid, table) or '（量不到）'}"
              f"（不是'最上层祖先'那个没量过的数 —— 修复轮 2 WI-F/N-2）")
        for r in chain_rows(pid, table):
            print(f"    {r['pid']} ppid={r['ppid']} :: {r['cmdline'][:100]}"
                  + ("〔查不到这一行，链到此为止〕" if r["missing"] else ""))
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

    # ── 4) 照它自己印的那一条处置（照抄之前先过 R-H48 的归属判据）──
    if not (owned and kill_line):
        print("[4] 没得照抄 —— 判据没成立，这一遍到此为止（不手工补救冒充绿）")
        return 1
    ancestor = kill_line.group(1)
    a_ok, b_ok, basis = ownership_basis(ancestor, snapshot())
    print(basis)
    if not (a_ok and b_ok and ancestor in ROUND):
        print(f"[4] 产品印的处置对象 {ancestor} 没通过本轮归属判据 —— **不照抄、不杀**（R-H48 优先于'照抄'）")
        return 1
    force_line = re.search(r"taskkill /F /T /PID (\d+)", body)
    if dry_run:
        print(f"[4] --dry-run：本该照抄 taskkill /T /PID {ancestor}（可用形状 /F /T /PID "
              f"{force_line.group(1) if force_line else '—'}），这一遍不动手")
        after_t = listeners()
    else:
        tk = run(["taskkill", "/T", "/PID", ancestor])
        print(f"[4] 先照抄消息里那条 taskkill /T /PID {ancestor} -> {text_of(tk)[:220]}")
        time.sleep(2.0)
        after_t = listeners()
        print(f"[4] /T 之后 :8000 = {after_t or '（空）'}")
        if after_t and force_line and force_line.group(1) == ancestor:
            tk2 = run(["taskkill", "/F", "/T", "/PID", force_line.group(1)])
            print(f"[4] 再照抄同一条消息里的可用形状 taskkill /F /T /PID {force_line.group(1)} -> {text_of(tk2)[:220]}")
            time.sleep(2.0)
        elif after_t and force_line:
            # 评审 F-3：`force_line` 是从**日志文本**里再 parse 出来的一个 PID，直接进 taskkill 就是
            # "没验证过就动手"。今天这两个值由产品文案构造保证相同，但"今天相同"不是判据 ——
            # 文案哪天印出两个不同的 PID，这里就会杀一个从没通过归属判据的目标。
            # 正解是只杀证明过的那一个，不一致就停下来把两边都印出来。
            print(f"[4] 消息里的可用形状点名 {force_line.group(1)}，与已过归属判据的处置对象 {ancestor} "
                  f"**不一致 ⇒ 不照抄**（R-H48：只杀证明过的那个）。:8000 还占着，交给人处置")
    print(f"[4] 处置后 :8000 = {listeners() or '（空 = 腾出来了）'}")

    scratch = fresh_scratch(STARTED)
    print(f"[4] 本轮遗留的执行器 scratch（mtime 不早于 {STARTED}）= {scratch}")
    if dry_run:
        print("[4] --dry-run：scratch 的删除也跳过（同一条 mtime 地界，两种动作一起验）")
    else:
        for name in scratch:
            subprocess.run(["cmd", "/c", "rmdir", "/S", "/Q", str(ROOT / ".superpowers" / "tmp" / name)],
                           capture_output=True)
        print(f"[4] 删完再看 = {fresh_scratch(STARTED) or '（空）'}")
    PORT_FILE.unlink(missing_ok=True)

    # ── 5) 再跑一趟证明恢复正常（--dry-run 那一遍故意留着孤儿，所以这一步只在真跑时做）──
    if dry_run:
        pw2, body2 = None, ""
        print("[5] --dry-run：不跑第二趟（端口被本轮故意留着的那棵占着，跑也是占用拒绝）")
    else:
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
        "处置对象过了 R-H48 归属判据（命令行 + 本轮进程集）": a_ok and b_ok and ancestor in ROUND,
        "存量 8136-8138 前后逐行一致": legacy_rows() == legacy_before,
    }
    if dry_run:
        verdict["--dry-run：收尾没动手（:8000 仍由本轮那棵占着，交给 finally 的 dry-run 判据）"] = bool(listeners())
    else:
        verdict["照抄之后 :8000 空了"] = not listeners()
        verdict["第二趟 rc=0"] = pw2 is not None and pw2.returncode == 0
        verdict["第二趟 1 passed"] = "1 passed" in body2
        verdict["第二趟拆场干净"] = "拆场干净" in body2
    for k, v in verdict.items():
        print(f"  [{'OK ' if v else '不OK'}] {k}")
    print(f"收尾 :8000 = {listeners() or '（空）'}；存量 = {legacy_rows()}")
    return 0 if all(verdict.values()) else 1


def harvest_leftover(dry_run: bool = False) -> str:
    """兜底：本轮结束时 :8000 若还有**本轮造的**孤儿，收掉。

    修复轮 2（R-H48）之前这里是"对收尾那一刻的每一个监听 PID 无条件下 `taskkill /F /T /PID <最上层祖先>`"，
    连归属都不查 —— 起跑前那道门（`[0]`）只管起跑，中途被别人占了就在收尾端掉别人的整棵树，
    而"最上层祖先"正是复审 N-1 里那个正在跑的 Playwright CLI。现在：
      * 处置对象 = **自家子树根**（`hush_root`），不再是祖先链的顶；
      * 杀之前**重取**一次 listeners，并逐条走 (a) 命令行 + (b) 本轮进程集 两条判据，
        只满足 (a) 的（"像 HUSH 但不是我这轮造的"）⇒ **印出来、不杀**；
      * 起跑前就在 :8000 上的那个 PID 一律不收；
      * `--dry-run` 走同一条判据、只印不杀。
    绝不按镜像名批量杀。
    """
    rows = listeners()
    if not rows:
        return "（收尾 :8000 为空，没要收的）"
    table = snapshot()
    if not table:
        return "（CIM 进程表量不到 —— 归属无从证明，这一遍一个都不杀，如实交给人）"
    done: list[str] = []
    for ln in rows:
        pid = ln.split()[-1]
        a, b, basis = ownership_basis(pid, table)
        print(basis)
        if pid in START_LISTENERS:
            done.append(f"{pid}:不收（起跑前就在 :8000 上，本轮没造过它）")
            continue
        if not a:
            done.append(f"{pid}:不收（链上没有自家签名 ⇒ 不是 HUSH 的，量出来的）")
            continue
        if not b:
            done.append(f"{pid}:不收（像 HUSH，但不在本轮进程集 {sorted(ROUND)} 里 —— 印出来交给人）")
            continue
        root = hush_root(pid, table)
        if not root:
            done.append(f"{pid}:不收（自家子树根量不到）")
            continue
        if root not in ROUND:
            done.append(f"{pid}:不收（子树根 {root} 不在本轮进程集里）")
            continue
        if dry_run:
            done.append(f"{pid}:dry-run（会收 taskkill /F /T /PID {root}，但 --dry-run 不杀）")
            continue
        out = run(["taskkill", "/F", "/T", "/PID", root])
        done.append(f"{pid}->{root}:已收 {out.stdout.decode('cp936', errors='replace').strip()[:60]}"
                    f"（依据：命令行匹配 + 在本轮进程集里）")
    time.sleep(1.5)
    return "；".join(done) + f"；收完 :8000 = {listeners() or '（空）'}"


def make_orphan_and_harvest(dry_run: bool) -> int:
    """造一个真孤儿 + 走收尾，**不跑 Playwright**（WI-G 的正例与 `--dry-run` 演示都在这一支）。

    这一支里 dry-run 是**内置演示**的：先 `harvest_leftover(dry_run=True)`（只印判据、必须还活着），
    再 `harvest_leftover(dry_run=False)`（必须收掉）。外层那个 `--dry-run` 只影响 `finally` 的兜底，
    不让它把真孤儿留在 :8000 上 —— 那样下一轮（另一个进程、另一份 ROUND）按 R-H48 就再也收不了了。
    """
    global STARTED
    STARTED = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    PORT_FILE.unlink(missing_ok=True)
    print(f"[M] 起跑前 :8000 = {listeners() or '（空）'}")
    if listeners():
        print("[M] :8000 起跑前不是空的 —— BLOCKED，不拿别人的进程当自己的孤儿")
        return 3
    START_LISTENERS.update(ln.split()[-1] for ln in listeners())
    legacy_before = legacy_rows()
    proc = subprocess.Popen(
        [str(PY), "-X", "utf8", "scripts/run_human_journey.py", "--serve-only",
         "--port", "8000", "--port-file", str(PORT_FILE)],
        cwd=str(ROOT), stdin=subprocess.PIPE,
        stdout=open(OUT / "wiE_serve_only.log", "wb"), stderr=subprocess.STDOUT,
        env={**os.environ, "HUSH_ADMIN_PASSWORD": secrets.token_urlsafe(18) + "aB7"},
    )
    print(f"[M] 执行器 PID={proc.pid} 已 spawn（口令只进 env，不打印）")
    deadline = time.time() + 240
    while time.time() < deadline and not PORT_FILE.exists():
        time.sleep(1)
    mine = register_round(str(proc.pid))
    print(f"[M] 本轮进程集登记（spawn pid + 还活着时的后代）= {sorted(mine)}")
    rows = listeners()
    print(f"[M] 现场 :8000 = {rows or '（空！没起来，这一遍没法往下）'}")
    if not rows:
        proc.kill()
        return 3
    out = run(["taskkill", "/F", "/PID", str(proc.pid)])
    print(f"[M] 硬杀执行器（只杀这一个，不带 /T）-> {text_of(out)[:150]}")
    time.sleep(2.0)
    print(f"[M] 杀完 :8000 = {listeners()}（这就是自家孤儿）")

    dry_summary = harvest_leftover(dry_run=True)
    print("[M] dry-run 演示：", dry_summary)
    survivors = listener_pids_of_orphan()
    print(f"[M] --dry-run 那一遍之后 :8000 = {survivors or '（空 —— 那 dry-run 就是假的）'}")
    real_summary = harvest_leftover(dry_run=dry_run)
    print("[M] 真收：", real_summary)
    sweep = fresh_scratch(STARTED)
    print(f"[M] 本轮 scratch（mtime 不早于 {STARTED}）= {sweep}")
    for name in sweep:
        subprocess.run(["cmd", "/c", "rmdir", "/S", "/Q", str(ROOT / ".superpowers" / "tmp" / name)],
                       capture_output=True)
    print(f"[M] 删完再看本轮 scratch = {fresh_scratch(STARTED) or '（空）'}")
    PORT_FILE.unlink(missing_ok=True)

    verdict = {
        "dry-run 那一遍真的没动手（孤儿还在）": bool(survivors),
        "真收那一遍把孤儿收掉了（:8000 空）": not listener_pids_of_orphan(),
        "处置依据随返回值带出（真收那遍有『依据：命令行匹配 + 在本轮进程集里』，dry-run 那遍有『会收』）":
            "依据：" in real_summary and "会收 taskkill" in dry_summary,
        "存量 8136-8138 首尾逐行一致": legacy_rows() == legacy_before,
    }
    for k, v in verdict.items():
        print(f"  [{'OK ' if v else '不OK'}] {k}")
    return 0 if all(verdict.values()) else 1


def listener_pids_of_orphan() -> list[str]:
    return [ln.split()[-1] for ln in listeners()]


def harvest_only(dry_run: bool, wait_s: float = 0.0) -> int:
    """只跑收尾那一段（WI-G 的反例不必重跑四步复现，也就不会碰 :8000 以外的东西）。
    这一遍**没有 spawn 过任何进程** ⇒ 本轮进程集是空的 ⇒ 正确行为就是"一个都不收"。

    `--wait N`：先记下起跑时的监听集，睡 N 秒再收尾。反例要的是"**中途**新出现的占用者"，
    不等这一会儿，那条 refusal 就落在"起跑前就在 :8000"那一支，而不是"不在本轮进程集里"——
    (b) 这道闸就没被单独走到（brief 要的是 (a) 真、(b) 假那一支）。"""
    STARTED = time.time()  # noqa: F841  这一遍的 mtime 地界（harvest-only 不 spawn，也没有 scratch 要判）
    START_LISTENERS.update(ln.split()[-1] for ln in listeners())
    if wait_s:
        print(f"[H] --wait {wait_s}s：起跑集合记为 {sorted(START_LISTENERS) or '（空）'}，现在等中途新出现的占用者")
        time.sleep(wait_s)
    print(f"[H] --harvest-only：本轮进程集 ROUND={sorted(ROUND) or '（空 —— 这一遍没 spawn 过任何东西）'}")
    print(f"[H] 起跑前 :8000 监听集 = {sorted(START_LISTENERS) or '（空）'}")
    print(f"[H] scratch 判据用的起跑时刻 = {STARTED}（mtime 早于它的 hush-* 目录一律不删）")
    print("[H] 处置 =", harvest_leftover(dry_run=dry_run))
    print(f"[H] 收尾 :8000 = {listeners() or '（空）'}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="WI-E 活体复现（修复轮 2 起：动手之前先证明 PID 是本轮造的）")
    parser.add_argument("--dry-run", action="store_true",
                        help="收尾的杀路径只印判据与'会收哪一棵'，不真的 taskkill")
    parser.add_argument("--harvest-only", action="store_true",
                        help="跳过四步复现，只跑收尾的归属判据（反例可重跑）")
    parser.add_argument("--wait", type=float, default=0.0,
                        help="harvest-only 用：记下起跑集合后等 N 秒再收尾（造『中途新出现的占用者』）")
    parser.add_argument("--make-orphan-and-harvest", action="store_true",
                        help="只造真孤儿 + 走收尾（不跑 Playwright）：WI-G 的正例与 --dry-run 的对照都在这一支")
    ns = parser.parse_args()
    if ns.make_orphan_and_harvest:
        try:
            sys.exit(make_orphan_and_harvest(dry_run=ns.dry_run))
        finally:
            print("[清理兜底]", harvest_leftover(dry_run=ns.dry_run))
    if ns.harvest_only:
        sys.exit(harvest_only(dry_run=ns.dry_run, wait_s=ns.wait))
    try:
        sys.exit(main(dry_run=ns.dry_run))
    finally:
        print("[清理兜底]", harvest_leftover(dry_run=ns.dry_run))
