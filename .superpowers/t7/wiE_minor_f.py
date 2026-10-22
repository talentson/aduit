"""Task 7 修复轮 WI-E 的第二半：把 globalTeardown 的 env 回退分支**逼到真的走一遍**。

评审 Minor f 说的是 `global-teardown.ts` 那段回退：以前 `started` 硬写 true、`dir` 可能是空串，
于是"没起过服务"的状态会被拿去判 rc，而空 dir 让第 4 步的 `if (state.dir)` 为假 —— 目录泄漏一路静默，
最后还打印"拆场干净"。这条分支今天不可达（setup/teardown 同进程），但**写了就该写对**。
不可达的分支没法靠"看代码"证明，所以这里用两条变异把它逼成可达并留红证：

  F1  把 `globalThis.__hushE2E ??` 换成 `undefined ??` ⇒ 只能走 env 回退那一支；
  F2  把 `dir: process.env.HUSH_E2E_SCRATCH ?? '',` 换成 `dir: '',` ⇒ dir 是空串。

期望（本轮改完的形状）：started 由 port-file 是否存在派生 ⇒ 判据仍然"认为起过服务"；
dir 为空 ⇒ 第 4 步必须 push 一条"目录泄漏"的问题 ⇒ 整跑 rc≠0，且**不再**打印"拆场干净"。

── 修复轮 2（WI-G，裁定 R-H48）：收尾那一支以前无条件下 taskkill ──

复审 N-1 点的第二处就是这里：`finally` 里 `rows = netstat_8000()` 之后直接
`taskkill /F /PID rows[0] 的 PID` —— "收尾那一刻 :8000 上是谁就杀谁"，不查归属。
这一本还专门把处置对象的选错（Playwright CLI 被当成孤儿根）印进了日志（`wiE_minor_f_playwright.log`），
自己却拿着同一把没查归属的刀。现在：
  * 跑 Playwright 用 Popen，边跑边每秒抓全量进程表，把**本轮 npx 的后代**累计进 `ROUND`
    （执行器是 globalSetup 在 playwright 进程里 spawn 的，本脚本手里只有 npx 的 pid ——
    这就是"脚本手里有 proc.pid"那一句在本文件的实际形状，取证必须在孩子还活着的时候）；
  * 收尾重取一次 listeners，逐个走两条判据：(a) 链上存在自家签名那一行（=自家子树根，
    **不是**监听者自己的命令行 —— uvicorn 重载器的子进程只有 `-m uvicorn app.main:app`），
    (b) 根与监听者都在 `ROUND` 里。只满足 (a) ⇒ **印出来、不杀**；
  * 处置对象 = 自家子树根，用 `/F /T`（旧版 `/F /PID` 只杀监听者那一层，父还活着 = 边拆边长）；
  * `--dry-run` 走同一条判据、只印不杀；`--harvest-only` 单跑收尾（反例可重跑，不必再逼一次 env 回退分支）。
"""

import argparse
import hashlib
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(r"D:/工作/audit")
FE = ROOT / "frontend"
TD = FE / "e2e" / "global-teardown.ts"
OUT = ROOT / ".superpowers" / "tmp" / "t7"

F1_OLD = "    globalThis.__hushE2E ??"
F1_NEW = "    (undefined as HushE2EState | undefined) ??"
F2_OLD = "          dir: process.env.HUSH_E2E_SCRATCH ?? '',"
F2_NEW = "          dir: '',"

HUSH_EXEC = re.compile(r"[\\/]run_human_journey\.py")
HUSH_UVICORN = re.compile(r"uvicorn app\.main:app --host 127\.0\.0\.1 --port 8000(\s|$)")
CHAIN_LIMIT = 12
ROUND: set[str] = set()
START_LISTENERS: set[str] = set()


def netstat_8000() -> list[str]:
    out = subprocess.run(["netstat", "-ano"], capture_output=True).stdout.decode("cp936", errors="replace")
    return [ln.strip() for ln in out.splitlines() if ":8000 " in ln and "LISTENING" in ln]


def listener_pids() -> list[str]:
    return [ln.split()[-1] for ln in netstat_8000()]


def snapshot() -> dict[str, tuple[str, str]]:
    """pid -> (ppid, commandline)。量不到 ⇒ 空表 ⇒ 归属无从证明 ⇒ 一个都不杀。"""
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
    """照 `scripts/hush_server.py::descendant_pids` 的语义（BFS + 环路保护）。"""
    out: set[str] = set()
    queue = [str(pid)]
    while queue:
        parent = queue.pop(0)
        for child, (ppid, _) in table.items():
            if ppid == parent and child not in out:
                out.add(child)
                queue.append(child)
    return out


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
    """自家子树根 = 链上最后一个命令行匹配自家签名的那一行。量不到 ⇒ ''。"""
    found = [r["pid"] for r in chain_rows(pid, table)
             if not r["missing"] and (HUSH_EXEC.search(r["cmdline"]) or HUSH_UVICORN.search(r["cmdline"]))]
    return found[-1] if found else ""


class Sampler(threading.Thread):
    def __init__(self, npx_pid: str) -> None:
        super().__init__(daemon=True)
        self.npx_pid = npx_pid
        self.stop_flag = threading.Event()

    def run(self) -> None:
        while not self.stop_flag.is_set():
            ROUND.update({self.npx_pid} | descendants_of(self.npx_pid, snapshot()))
            self.stop_flag.wait(0.8)

    def halt(self) -> None:
        self.stop_flag.set()
        self.join(timeout=60)


def harvest(dry_run: bool) -> str:
    """收尾：只对**本轮造的**孤儿动手（两条判据都要过），其余一律印出来交给人。"""
    rows = listener_pids()
    if not rows:
        return "（收尾 :8000 为空，没要收的）"
    table = snapshot()
    if not table:
        return "（CIM 进程表量不到 —— 归属无从证明，一个都不杀）"
    done: list[str] = []
    for pid in rows:
        root = hush_root(pid, table)
        basis = (f"  [F 归属] 监听 PID={pid}：自家子树根={root or '（量不到）'}；"
                 f"判据(a) 链上匹配自家签名={bool(root)}；判据(b) 在进程集里 = "
                 f"根 {root in ROUND if root else False} / 监听者 {pid in ROUND}；"
                 f"起跑前就在 = {pid in START_LISTENERS}；本轮进程集={sorted(ROUND)}")
        if pid in START_LISTENERS:
            done.append(basis + " ⇒ 不收（起跑前就在 :8000 上）")
        elif not root:
            done.append(basis + " ⇒ 不收（链上没有自家签名 ⇒ 不是 HUSH 的）")
        elif not (root in ROUND and pid in ROUND):
            done.append(basis + " ⇒ **印出来、不杀**（像 HUSH，但不是本轮造的）")
        elif dry_run:
            done.append(basis + f" ⇒ --dry-run：会收 taskkill /F /T /PID {root}，这一遍不动手")
        else:
            out = subprocess.run(["taskkill", "/F", "/T", "/PID", root], capture_output=True)
            done.append(basis + f" ⇒ 收：taskkill /F /T /PID {root} -> "
                           f"{out.stdout.decode('cp936', errors='replace').strip()[:90]}")
    print("\n".join(done))
    time.sleep(1.5)
    return f"处置完毕；收尾 :8000 = {netstat_8000() or '（空）'}"


def run_playwright(mutated_text: str, tag: str) -> tuple[int, str]:
    original = TD.read_bytes()
    before = hashlib.md5(original).hexdigest()
    TD.write_bytes(mutated_text.encode("utf-8"))
    try:
        proc = subprocess.Popen(
            ["npx.cmd", "playwright", "test", "e2e/tests/audit-journey.spec.ts", "--reporter=line"],
            cwd=str(FE), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace")
        sampler = Sampler(str(proc.pid))
        sampler.start()
        try:
            stdout, stderr = proc.communicate(timeout=600)
        except subprocess.TimeoutExpired:
            proc.kill()
            stdout, stderr = proc.communicate()
        sampler.halt()
        body = (stdout or "") + "\n---STDERR---\n" + (stderr or "")
        rows = netstat_8000()
        body += "\n---PORT-HYGIENE---\n$ netstat :8000 LISTENING = " + str(rows or "（空）") + "\n"
        (OUT / f"{tag}_playwright.log").write_text(body, encoding="utf-8", newline="\n")
        return proc.returncode, body
    finally:
        TD.write_bytes(original)
        after = hashlib.md5(TD.read_bytes()).hexdigest()
        assert after == before, f"还原失败 {before} -> {after}"
        print(f"[F 还原 md5={before} OK]")


def main(dry_run: bool = False) -> int:
    START_LISTENERS.update(listener_pids())
    print(f"[F] 起跑前 :8000 监听 = {listener_pids() or '（空）'}（记进起跑集合，收尾一律不收这些）")
    text = TD.read_bytes().decode("utf-8")
    for old in (F1_OLD, F2_OLD):
        assert text.count(old) == 1, f"锚点命中 {text.count(old)} 次：{old!r}"
    mutated = text.replace(F1_OLD, F1_NEW, 1).replace(F2_OLD, F2_NEW, 1)
    print("[F] 两条变异已施加（globalThis 换成 undefined + dir 强制空串）")
    rc, body = run_playwright(mutated, "wiE_minor_f")
    print(f"[F] rc={rc}")
    for ln in body.splitlines():
        if any(k in ln for k in ("拆场", "scratch", "passed", "failed", "泄漏", "拿不到 child")):
            print("    " + ln.strip()[:170])
    printed_clean = [ln for ln in body.splitlines() if ln.strip().startswith("[hush] 拆场干净")]
    verdict = {
        "整跑必须 rc≠0（目录泄漏不再静默）": rc != 0,
        "问题里点名 scratch 目录拿不到": "拿不到 globalSetup 建的 scratch 目录" in body,
        "说了是泄漏而不是装作干净": "不装作拆干净了" in body,
        "没有真的打印过『[hush] 拆场干净』那一行": not printed_clean,
        "测试体自己仍然是绿的（红来自拆场，不来自旅程）": "1 passed" in body,
        "回退分支确实走到了（打印了拿不到 child）": "拿不到 child" in body,
    }
    for k, v in verdict.items():
        print(f"  [{'OK ' if v else '不OK'}] {k}")
    return 0 if all(verdict.values()) and rc != 0 else 1


def harvest_only(dry_run: bool, wait_s: float = 0.0) -> int:
    """只跑收尾的归属判据（WI-G 的反例就靠这一支：本遍没 spawn 过 ⇒ ROUND 是空的 ⇒ 一个都不准收）。

    `--wait N` 的理由与 `wiE_own_orphan.py` 同一句：不等这一会儿，反例落进"起跑前就在 :8000"那一支，
    (b) 这道闸就没被单独走到。"""
    START_LISTENERS.update(listener_pids())
    if wait_s:
        print(f"[F] --wait {wait_s}s：起跑集合记为 {sorted(START_LISTENERS) or '（空）'}，现在等中途新出现的占用者")
        time.sleep(wait_s)
    print(f"[F] --harvest-only：本轮进程集 ROUND={sorted(ROUND) or '（空 —— 这一遍没 spawn 过任何东西）'}")
    print(f"[F] --harvest-only：起跑前 :8000 监听集={sorted(START_LISTENERS) or '（空）'}")
    print("[F] 处置 =", harvest(dry_run=dry_run))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="WI-E 第二半（修复轮 2 起：动手之前先证明 PID 是本轮造的）")
    parser.add_argument("--dry-run", action="store_true", help="收尾的杀路径只印判据，不真的 taskkill")
    parser.add_argument("--harvest-only", action="store_true", help="跳过变异复现，只跑收尾的归属判据")
    parser.add_argument("--wait", type=float, default=0.0,
                        help="harvest-only 用：记下起跑集合后等 N 秒再收尾（造『中途新出现的占用者』）")
    ns = parser.parse_args()
    if ns.harvest_only:
        sys.exit(harvest_only(dry_run=ns.dry_run, wait_s=ns.wait))
    try:
        sys.exit(main(dry_run=ns.dry_run))
    finally:
        print("[F 清理兜底]", harvest(dry_run=ns.dry_run))
