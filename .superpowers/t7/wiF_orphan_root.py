"""Task 7 修复轮 2 WI-F 的证据本：`orphanAdvice()` 印的处置命令必须指向**自家子树根**，
链被 `ORPHAN_WALK_LIMIT` 截断时不许再印"走到顶层"。

复审 N-2 开火过一次（`.superpowers/tmp/t7/wiE_minor_f_playwright.log`，2026-10-23 03:17）：
处置对象印的是 `taskkill /F /T /PID 28612`，而链上 28612 那一行是
`"node" "…\\@playwright\\test\\cli.js" test e2e/tests/audit-journey.spec.ts` —— 那是**正在跑的 Playwright CLI**，
不是 HUSH 的子树；同一句还把"跑满 5 层"印成"走到顶层"。根因（现读码）：
`const top = chain.rows[chain.rows.length - 1]` 取的是"上走走到的最高一层"，`owned` 只用来判
"是不是孤儿"、没用来选"该杀哪棵"。

本脚本的五条都要求**能红**，不是只演示正例：

  1. 把 `frontend/e2e/hush-port.ts` 用 esbuild 打成 `.mjs`（产品文件一个字节不改），node 直调
     `occupantSentence()` ⇒ 三条便宜对照：
       - 到顶对照：`netstat` 现量 :445 的监听 PID（System=4，`ppid=0`）⇒ 必须印 `已到会话顶层`；
       - 反面对照：`.venv/… -m http.server 8000`（**非 HUSH** 占用者）⇒ 必须印 `**这条不是自家孤儿**`，
         并且**整段不出现 taskkill**；
       - 自家孤儿对照：见 2。
  2. 活体正例：照 tracked 的 `wiE_minor_f.py` 那对 F1 锚点（`globalThis.__hushE2E ??` → `undefined ??`）
     逼出"teardown 拿不到 child + 链里混着正在跑的 Playwright CLI"那一形状，跑一趟真 Playwright。
     跑的同时每秒抓一次全量进程表，**用 Python 自己走链**独立算出"最后一个命令行匹配自家签名的那一行"
     = 期望处置对象（判据不靠日志自证）；同时把 npx 的后代集记下来（R-H48：动手之前先证明是自己造的）。
  3. 真红对照：把 `rootIdx` 改回 `chain.rows.length - 1`（= 复审那条 bug），同一步 2 再跑一遍 ⇒
     同一套断言**必须**红，且红的方式正是"处置对象 = Playwright CLI 的 PID"。读字节→改→跑→写回→比 md5。
  4. 反面对照也走一遍**产品路径**（globalSetup 的占用拒绝那一支），整本日志 taskkill 必须 0 命中。
  5. 端口卫生：只动本轮现场量到、且能证明是本轮造的 PID（杀之前先看它在不在本轮后代集里）；
     存量 8136/8137/8138 首尾各量一次并逐行比对；绝不按镜像名批量杀。

口令：本脚本不注入口令（真跑那一份由 globalSetup 自己生成的随机值走 env），也不打印任何 env 值。
"""

import hashlib
import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(r"D:/工作/audit")
FE = ROOT / "frontend"
HP = FE / "e2e" / "hush-port.ts"
TD = FE / "e2e" / "global-teardown.ts"
OUT = ROOT / ".superpowers" / "tmp" / "t7fix2"
PY = ROOT / ".venv" / "Scripts" / "python.exe"

PORT = 8000
TOP_PORT = 445
SPEC = "e2e/tests/audit-journey.spec.ts"
LEGACY_PORTS = ("8136", "8137", "8138")
WALK_LIMIT = 5  # 与 hush-port.ts 的 ORPHAN_WALK_LIMIT 同一个值

F1_OLD = "    globalThis.__hushE2E ??"
F1_NEW = "    (undefined as HushE2EState | undefined) ??"
ROOT_OLD = "      const rootIdx = ownedIdx[ownedIdx.length - 1]"
# 注意：变异行必须是**合法 TS** —— 第一遍我写成 Python 的 `#` 注释，esbuild 直接 Syntax error，
# 于是"真红对照"红在了编译期（拿不到任何文案），那不是判据能红，是脚本自己写坏了靶。
ROOT_NEW = "      const rootIdx = chain.rows.length - 1  // MUTATED: 复审那条 bug（取走到的最高一层）"

# 本脚本**这一轮**造过的全部 PID（每个 live_run 的采样后代都并进来）。
# 为什么要有全局这一份：harvest 发生在某一遍跑完之后，那一刻的进程表里可能已经没有那一遍的
# 采样根了（npx 早就退出）；"本轮造的"这个事实只能在活着的时候取证，所以必须累计保存。
ALL_ROUND: set[str] = set()

HUSH_EXEC = re.compile(r"[\\/]run_human_journey\.py")
HUSH_UVICORN = re.compile(rf"uvicorn app\.main:app --host 127\.0\.0\.1 --port {PORT}(\s|$)")
DISPOSAL_RE = re.compile(r"taskkill(?: /[A-Za-z])+ /PID (\d+)")
FOOTER_RE = re.compile(r"进程链（Get-CimInstance 现场量的，([^）]*)）")


def netstat() -> str:
    return subprocess.run(["netstat", "-ano"], capture_output=True).stdout.decode(
        "cp936", errors="replace"
    )


def listener_pids(port: int) -> list[str]:
    pat = re.compile(rf"^\s*TCP\s+\S+:{port}\s+\S+\s+LISTENING\s+(\d+)", re.IGNORECASE)
    return [m.group(1) for ln in netstat().splitlines() if (m := pat.match(ln))]


def legacy_rows() -> list[str]:
    return [ln.strip() for ln in netstat().splitlines()
            if any(f":{p} " in ln for p in LEGACY_PORTS) and "LISTENING" in ln]


def run(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True)


def text_of(res: subprocess.CompletedProcess) -> str:
    out = (res.stdout or b"").decode("cp936", errors="replace").strip()
    err = (res.stderr or b"").decode("cp936", errors="replace").strip()
    return f"stdout[{out}] stderr[{err}]"


def process_snapshot() -> dict[str, tuple[str, str]]:
    """pid -> (ppid, commandline)。一次 CIM 全量，本地走链（别一层一查）。"""
    ps = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-CimInstance Win32_Process | "
          "ForEach-Object { '{0}|{1}|{2}' -f $_.ProcessId, $_.ParentProcessId, $_.CommandLine }")
    out = run(["powershell", "-NoProfile", "-Command", ps]).stdout.decode("utf-8", errors="replace")
    table: dict[str, tuple[str, str]] = {}
    for ln in out.splitlines():
        parts = ln.split("|", 2)
        if len(parts) >= 2 and parts[0].strip().isdigit():
            table[parts[0].strip()] = (parts[1].strip(), parts[2] if len(parts) > 2 else "")
    return table


def looks_like_hush(cmdline: str) -> bool:
    """与 hush-port.ts 的 `looksLikeHush()` 同一条判据；Python 侧独立实现，用来交叉验证产品选的那一行。"""
    return bool(HUSH_EXEC.search(cmdline) or HUSH_UVICORN.search(cmdline))


def chain_of(pid: str, table: dict[str, tuple[str, str]], limit: int = 12) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    cur, seen = str(pid), set()
    while cur and cur not in seen and len(rows) < limit:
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


def descendants_of(pid: str, table: dict[str, tuple[str, str]]) -> set[str]:
    """`pid` 的全部后代（照 `scripts/hush_server.py::descendant_pids` 的语义：BFS + 环路保护）。"""
    out: set[str] = set()
    queue = [str(pid)]
    while queue:
        parent = queue.pop(0)
        for child, (ppid, _) in table.items():
            if ppid == parent and child not in out:
                out.add(child)
                queue.append(child)
    return out


def expected_root(rows: list[dict[str, str]]) -> str:
    """链上**最后一个**命令行匹配自家签名的 PID（自下而上收集 ⇒ 它就是自家那棵的根）。量不到 ⇒ ''。"""
    found = [r["pid"] for r in rows if not r["missing"] and looks_like_hush(r["cmdline"])]
    return found[-1] if found else ""


def node_cli_pid(rows: list[dict[str, str]]) -> str:
    for r in rows:
        if "@playwright" in r["cmdline"] and "cli.js" in r["cmdline"]:
            return r["pid"]
    return ""


def write(path: Path, body: str) -> None:
    path.write_text(body, encoding="utf-8", newline="\n")


DRIVER_SRC = """import { listeningPids, occupantSentence } from './hush-port.mjs'
const mode = process.argv[2]
if (mode === 'occupant') {
  console.log(occupantSentence(Number(process.argv[3])))
} else if (mode === 'listeners') {
  console.log(JSON.stringify(listeningPids(Number(process.argv[3]))))
} else {
  console.error('用法: driver.mjs occupant|listeners <port>')
  process.exit(9)
}
"""


def bundle() -> tuple[int, str]:
    # `--outfile=<路径>` 必须写成等号形式：这台机器上的 esbuild 0.x 对空格分隔的 --outfile 直接
    # 报 `Invalid build flag: "--outfile"`（第一遍就红在这儿，日志在 wiF_bundle.log）
    res = run(["npx.cmd", "esbuild", "e2e/hush-port.ts", "--bundle", "--format=esm",
               "--platform=node", f"--outfile={OUT / 'hush-port.mjs'}"], cwd=FE)
    return res.returncode, ((res.stdout or b"") + (res.stderr or b"")).decode("utf-8", errors="replace")


def drive(args: list[str]) -> tuple[int, str]:
    res = run(["node", str(OUT / "driver.mjs"), *args], cwd=OUT)
    body = (res.stdout or b"").decode("utf-8", errors="replace")
    body += (res.stderr or b"").decode("utf-8", errors="replace")
    return res.returncode, body


class Sampler(threading.Thread):
    """跑 Playwright 的同时每秒抓一次进程表：既留独立链读数，也累计**本轮后代集**（R-H48）。"""

    def __init__(self, npx_pid: str) -> None:
        super().__init__(daemon=True)
        self.npx_pid = npx_pid
        self.samples: list[dict[str, object]] = []
        self.round_pids: set[str] = {npx_pid}
        self.stop_flag = threading.Event()

    def run(self) -> None:
        while not self.stop_flag.is_set():
            table = process_snapshot()
            mine = {self.npx_pid} | descendants_of(self.npx_pid, table)
            self.round_pids |= mine
            ALL_ROUND.update(mine)
            for pid in listener_pids(PORT):
                rows = chain_of(pid, table)
                self.samples.append({
                    "ts": round(time.time(), 3),
                    "listener": pid,
                    "rows": rows,
                    "expected_root": expected_root(rows),
                    "node_cli": node_cli_pid(rows),
                    "root_in_round_pids": expected_root(rows) in self.round_pids,
                })
            self.stop_flag.wait(0.8)

    def halt(self) -> list[dict[str, object]]:
        self.stop_flag.set()
        self.join(timeout=60)
        return self.samples


def restore(path: Path, original: bytes, before_md5: str, label: str) -> bool:
    path.write_bytes(original)
    after = hashlib.md5(path.read_bytes()).hexdigest()
    ok = after == before_md5
    print(f"[{label} 还原] md5 {before_md5} -> {after} {'OK' if ok else '不OK'}")
    return ok


def kill_mine(pid: str, basis: str) -> str:
    res = run(["taskkill", "/F", "/T", "/PID", str(pid)])
    line = f"[处置] taskkill /F /T /PID {pid}（归属依据：{basis}）-> {text_of(res)[:150]}"
    print(line)
    return line


def judge(res: dict[str, object]) -> tuple[list[str], dict[str, object]]:
    body = str(res["body"])
    samples = res["samples"] or []
    with_node = [s for s in samples if s["node_cli"]]
    roots = [s["expected_root"] for s in with_node if s["expected_root"]]
    want_root = max(set(roots), key=roots.count) if roots else ""
    nodes = sorted({str(s["node_cli"]) for s in with_node})
    disposal = DISPOSAL_RE.findall(body)
    footer = FOOTER_RE.search(body)
    readings = {
        "期望处置对象（本轮 Python 独立走链算的）": want_root or "（没算出来）",
        "日志里的处置 PID": ",".join(disposal) or "（无）",
        "链上的 Playwright CLI PID（独立量）": ",".join(nodes) or "（没量到）",
        "链尾/截断文案": footer.group(1) if footer else "（没有那一行）",
        "采样数": len(samples),
        "want_root": want_root,
        "nodes": nodes,
        "disposal": disposal,
    }
    fails: list[str] = []
    if not want_root:
        fails.append("独立算不出期望处置对象（采样里没见到自家签名）")
    if not disposal:
        fails.append("日志里一条处置命令都没印")
    if want_root and disposal and sorted(set(disposal)) != [want_root]:
        fails.append(f"处置对象 {sorted(set(disposal))} != 自家子树根 {want_root}")
    if nodes and set(nodes) & set(disposal):
        fails.append(f"把 Playwright CLI（{sorted(set(nodes) & set(disposal))}）当处置对象 —— 就是 N-1 那一族")
    if "走到顶层" in body:
        fails.append("日志里出现『走到顶层』（N-2：截断被说成到顶）")
    if "自家孤儿子树根=" not in body:
        fails.append("没印『自家孤儿子树根=』这句")
    if with_node and "链到 5 层截断" not in body:
        fails.append("采样里链被截断（Playwright CLI 还在链上、上面还有父），文案却没说截断")
    return fails, readings


def harvest(tag: str, listeners_now: list[str], round_pids: set[str], table: dict[str, tuple[str, str]]) -> list[str]:
    """收尾的处置（R-H48：动手之前先证明是自己造的）。

    两条判据都要满足，而且 (a) 必须在**链上**判：本机实测 uvicorn 的重载器子进程（就是监听 :8000
    的那一行）命令行只有 `-m uvicorn app.main:app`，`--host/--port` 在父那一行 —— 按"监听者自己的
    命令行"判会把真孤儿读成别人的（第一遍就红在这儿：27768 被拒收，端口留了一夜形状的孤儿）。
    """
    lines: list[str] = []
    for pid in listeners_now:
        rows = chain_of(pid, table)
        root = expected_root(rows)
        root_cmdline = table.get(root, ("", ""))[1]
        a = bool(root)  # 链上存在自家签名那一行
        b = bool(root) and root in round_pids and pid in round_pids
        basis = (f"[{tag}] 监听 PID={pid}：链上自家签名最后一行(=自家子树根)={root or '（量不到）'}；"
                 f"判据(a) 链上匹配自家签名={a}（根的行现量={root_cmdline[:70]!r}）；"
                 f"判据(b) 根与监听者都在本轮进程集={b}")
        if a and b:
            res = run(["taskkill", "/F", "/T", "/PID", root])
            lines.append(basis + f" ⇒ 收：taskkill /F /T /PID {root} -> {text_of(res)[:110]}")
        elif a and not b:
            lines.append(basis + " ⇒ **印出来、不杀**（像 HUSH，但不在本轮进程集里 = 不是我这轮造的）")
        else:
            lines.append(basis + " ⇒ **不收**（命令行不匹配自家签名）")
    print("\n".join(lines))
    return lines


def main() -> int:
    started = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    # 自愈：本脚本真被打断过一次（任务被停 in 变异阶段），产品里会留着 `MUTATED` 那行 ——
    # esbuild 直接 Syntax error，红得毫无提示。起跑前先按锚点还原，并把这件事印进日志。
    for path, marker, mutated, anchor in (
        (HP, "MUTATED", ROOT_NEW, ROOT_OLD),
        (TD, "undefined as HushE2EState", F1_NEW, F1_OLD),
    ):
        now = path.read_text(encoding="utf-8")
        if mutated in now:
            path.write_text(now.replace(mutated, anchor, 1), encoding="utf-8", newline="\n")
            print(f"[0] {path.name} 里留着上一次的变异（{marker}）⇒ 已按锚点还原，这一遍重新起跑")
    print(f"[0] :{PORT} 起跑前监听 = {listener_pids(PORT) or '（空）'}")
    legacy_before = legacy_rows()
    print(f"[0] 存量 8136-8138 = {legacy_before}")
    if listener_pids(PORT):
        print(f"[0] :{PORT} 起跑前就不是空的（{listener_pids(PORT)}）—— 本脚本只能 BLOCKED，不拿别人的进程当靶")
        return 3
    if len(legacy_before) != 3:
        print(f"[0] 存量监听不是 3 条（实得 {len(legacy_before)}）—— 现场与台账不符，先停")
        return 3

    rc, out = bundle()
    write(OUT / "wiF_bundle.log", f"rc={rc}\n{out}")
    print(f"[1] esbuild rc={rc}")
    if rc != 0:
        return 3
    write(OUT / "driver.mjs", DRIVER_SRC)

    # ── 对照 A：到顶（真量：:445 的监听者是 System(4)，ppid=0 ⇒ 一行就到顶；出厂层数预算）──
    rc_top, top = drive(["occupant", str(TOP_PORT)])
    write(OUT / "wiF_top_control.txt", f"rc={rc_top}\n$ netstat :{TOP_PORT} = {listener_pids(TOP_PORT)}\n{top}")
    print(f"[2] 到顶对照 rc={rc_top}")
    for ln in top.splitlines():
        print("    " + ln.strip()[:170])

    # ── 对照 B：占着 :8000 的**不是** HUSH（本轮自己造的 http.server）──
    foreign = subprocess.Popen([str(PY), "-X", "utf8", "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                               cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.time() + 25
    while time.time() < deadline and not listener_pids(PORT):
        time.sleep(0.5)
    f_pids = listener_pids(PORT)
    table = process_snapshot()
    mine_f = {str(foreign.pid)} | descendants_of(str(foreign.pid), table)
    print(f"[3] 本轮自造非 HUSH 占用者：Popen pid={foreign.pid}，netstat 现量={f_pids}，"
          f"本轮后代集={sorted(mine_f)}，监听者是否本轮造的={set(f_pids) <= mine_f}")
    rc_fd, foreign_direct = drive(["occupant", str(PORT)])
    write(OUT / "wiF_foreign_direct.txt", f"rc={rc_fd}\n$ netstat :{PORT} = {f_pids}\n{foreign_direct}")
    for ln in foreign_direct.splitlines():
        print("    " + ln.strip()[:170])

    pw_foreign = subprocess.run(["npx.cmd", "playwright", "test", SPEC, "--reporter=line"],
                                cwd=str(FE), capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=300)
    foreign_log = pw_foreign.stdout + "\n---STDERR---\n" + (pw_foreign.stderr or "")
    foreign_log += f"\n---PORT-HYGIENE---\n$ netstat :{PORT} LISTENING = {listener_pids(PORT)}\n"
    foreign_log += f"$ 存量 8136-8138 = {legacy_rows()}\n"
    write(OUT / "wiF_foreign_playwright.log", foreign_log)
    print(f"[3] 非 HUSH 占用时的产品路径（globalSetup 占用拒绝）rc={pw_foreign.returncode}")
    kill_lines = []
    for pid in f_pids:
        if pid in mine_f:
            kill_lines.append(kill_mine(pid, f"本轮 Popen pid={foreign.pid} 或它的后代（现量后代集 {sorted(mine_f)}）"))
        else:
            kill_lines.append(f"[处置] PID {pid} 不在本轮后代集 {sorted(mine_f)} 里 —— **不收，不杀**")
    write(OUT / "wiF_foreign_cleanup.txt", f"$ netstat :{PORT} 现量 = {f_pids}\n" + "\n".join(kill_lines) + "\n")
    try:
        foreign.wait(timeout=30)
    except subprocess.TimeoutExpired:
        print("[3] 我自己 spawn 的那个还在 —— 硬等 5s 后如实记录（不换成 /IM 批量杀）")
        time.sleep(5)
    time.sleep(1.0)
    print(f"[3] 收完 :{PORT} = {listener_pids(PORT) or '（空）'}")

    # ── 活体正例 + 真红对照（同一套断言，跑两遍）──
    td_bytes = TD.read_bytes()
    td_md5 = hashlib.md5(td_bytes).hexdigest()
    td_text = td_bytes.decode("utf-8")
    assert td_text.count(F1_OLD) == 1, f"F1 锚点命中 {td_text.count(F1_OLD)} 次"
    hp_bytes = HP.read_bytes()
    hp_md5 = hashlib.md5(hp_bytes).hexdigest()
    hp_text = hp_bytes.decode("utf-8")
    assert hp_text.count(ROOT_OLD) == 1, f"rootIdx 锚点命中 {hp_text.count(ROOT_OLD)} 次"

    def live_run(tag: str) -> dict[str, object]:
        if listener_pids(PORT):
            print(f"[{tag}] 起跑前 :{PORT} 还有人听（{listener_pids(PORT)}）—— 先按归属判据收一轮")
            harvest(tag, listener_pids(PORT), ALL_ROUND, process_snapshot())
            time.sleep(1.5)
        if listener_pids(PORT):
            print(f"[{tag}] 还是占着 —— 它不在本轮进程集里（{sorted(ALL_ROUND)}），按 R-H48 一律不收，记 BLOCKED")
            return {"rc": 3, "body": "", "samples": [], "round_pids": set(ALL_ROUND), "blocked": True}
        TD.write_bytes(td_text.replace(F1_OLD, F1_NEW, 1).encode("utf-8"))
        try:
            proc = subprocess.Popen(["npx.cmd", "playwright", "test", SPEC, "--reporter=line"],
                                    cwd=str(FE), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    text=True, encoding="utf-8", errors="replace")
            sampler = Sampler(str(proc.pid))
            sampler.start()
            try:
                stdout, stderr = proc.communicate(timeout=300)
            except subprocess.TimeoutExpired:
                proc.kill()
                stdout, stderr = proc.communicate()
            samples = sampler.halt()
        finally:
            restore(TD, td_bytes, td_md5, f"{tag} F1")
        body = (stdout or "") + "\n---STDERR---\n" + (stderr or "")
        body += f"\n---PORT-HYGIENE---\n$ netstat :{PORT} LISTENING = {listener_pids(PORT)}\n"
        body += f"$ 存量 8136-8138 = {legacy_rows()}\n"
        write(OUT / f"{tag}_playwright.log", body)
        write(OUT / f"{tag}_samples.json", json.dumps(
            {"samples": samples, "round_pids": sorted(sampler.round_pids)}, ensure_ascii=False, indent=1))
        return {"rc": proc.returncode, "body": body, "samples": samples,
                "round_pids": set(sampler.round_pids), "blocked": False}

    good = live_run("wiF_orphan")
    fails_good, read_good = judge(good)
    print(f"[4] 活体正例 rc={good['rc']}")
    for k in ("期望处置对象（本轮 Python 独立走链算的）", "日志里的处置 PID",
              "链上的 Playwright CLI PID（独立量）", "链尾/截断文案", "采样数"):
        print(f"    {k} = {read_good[k]}")
    for ln in str(good["body"]).splitlines():
        if any(k in ln for k in ("孤儿子树根", "taskkill", "进程链", "截断", "cli.js")):
            print("    | " + ln.strip()[:170])
    left = listener_pids(PORT)
    root = str(read_good["want_root"])
    harvest_lines = harvest("wiF_orphan", left, good["round_pids"] | ALL_ROUND, process_snapshot())
    write(OUT / "wiF_orphan_cleanup.txt",
          f"$ netstat :{PORT} 现量 = {left}\n独立算出的自家子树根 = {root}\n"
          f"本轮进程集（跑的过程中累计）= {sorted(good['round_pids'] | ALL_ROUND)}\n"
          + "\n".join(harvest_lines) + "\n")
    time.sleep(1.5)
    print(f"[4] 正例处置后 :{PORT} = {listener_pids(PORT) or '（空）'}")

    HP.write_bytes(hp_text.replace(ROOT_OLD, ROOT_NEW, 1).encode("utf-8"))
    try:
        bad = live_run("wiF_mutated")
        fails_bad, read_bad = judge(bad)
        print(f"[5] 真红对照 rc={bad['rc']}（这一遍**期望** fails_bad 非空）")
        for k in ("期望处置对象（本轮 Python 独立走链算的）", "日志里的处置 PID",
                  "链上的 Playwright CLI PID（独立量）", "链尾/截断文案"):
            print(f"    {k} = {read_bad[k]}")
        left_bad = listener_pids(PORT)
        harvest_lines += harvest("wiF_mutated", left_bad, bad["round_pids"] | ALL_ROUND, process_snapshot())
    finally:
        restore(HP, hp_bytes, hp_md5, "wiF rootIdx 变异")
        # 还原之后补一次处置：真红那遍的 root 是**错的**（Playwright CLI），所以按判据本来就不该照它杀，
        # 但本轮后代集里的真孤儿仍然要收干净 —— 用还原后的正确 root 选择再收一遍。
        left_after_restore = listener_pids(PORT)
        if left_after_restore:
            harvest_lines += harvest("wiF_after_restore", left_after_restore, ALL_ROUND, process_snapshot())
        bundle()

    verdict = {
        "到顶对照：印『已到会话顶层』（真量，出厂预算）": "已到会话顶层" in top and "截断" not in top,
        "到顶对照：非 HUSH ⇒ 整段不出现 taskkill": "taskkill" not in top,
        "反面对照（直调）：印『这条不是自家孤儿』": "这条不是自家孤儿" in foreign_direct,
        "反面对照（直调）：整段不出现 taskkill": "taskkill" not in foreign_direct,
        "反面对照（产品路径）：占用拒绝那一支同一文案": "这条不是自家孤儿" in foreign_log,
        "反面对照（产品路径）：整本日志 taskkill 0 命中": "taskkill" not in foreign_log,
        "正例：处置对象 == 独立算出的自家子树根（断言全过）": not fails_good,
        "正例：Playwright CLI 的 PID 只出现在链上、不作为处置对象": bool(read_good["nodes"])
            and not (set(read_good["nodes"]) & set(read_good["disposal"])),
        "正例：链被截断时印『链到 5 层截断』，不印『走到顶层』": "链到 5 层截断" in str(good["body"]),
        "真红对照：同一套断言必须红（这才叫可重跑的 guard）": bool(fails_bad),
        "真红对照：红的原因正是『把 Playwright CLI 当处置对象』": bool(set(read_bad["nodes"]) & set(read_bad["disposal"])),
        "两处变异都还原成功（md5 逐字节一致）": hashlib.md5(TD.read_bytes()).hexdigest() == td_md5
            and hashlib.md5(HP.read_bytes()).hexdigest() == hp_md5,
        "收尾 :8000 空（两遍的孤儿都按归属判据收了）": not listener_pids(PORT),
        "存量 8136-8138 首尾逐行一致": legacy_rows() == legacy_before,
    }
    print(f"[6] 用时 {round(time.time() - started, 1)}s")
    for k, v in verdict.items():
        print(f"  [{'OK ' if v else '不OK'}] {k}")
    print("[6] 正例那遍的失败项（本该为空）:", "; ".join(fails_good) or "（无）")
    print("[6] 真红那遍**期望**的失败项（非空才是能红的证据）:", "; ".join(fails_bad) or "（无 —— 这一条就是问题）")
    write(OUT / "wiF_verdicts.json", json.dumps({
        "正例读数": read_good, "真红读数": read_bad,
        "正例失败项": fails_good, "真红失败项": fails_bad,
        "判定": {k: bool(v) for k, v in verdict.items()},
    }, ensure_ascii=False, indent=1))
    print(f"收尾 :{PORT} = {listener_pids(PORT) or '（空）'}；存量 = {legacy_rows()}")
    return 0 if all(verdict.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
