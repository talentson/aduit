"""Task 7 修复轮 WI-B：teardown「吃 rc」那条契约的两条红证，同一遍真跑（旧版把 T1 印成常量）。

评审 I-4 的指控有两条，这里都按它要求的形状还：
  1. 旧脚本第 45 行字面写着 `rc1, hits1 = (1, [])  # T1 已跑过并见红` —— 证据脚本自己在印一个常量。
     现在 `rc1/hits1`、`rc2/hits2` 全部来自**本次** `run()`，判定行还要求两份日志都在盘上。
  2. 应有工件 `tmp/t7/T2_playwright.log` 不存在。这一遍把它跑出来。

T1（超时硬杀）：`EXIT_TIMEOUT_MS` 90_000 → 1 ⇒ 等不到退出 ⇒ 走硬杀那一支。
   本轮改动（global-teardown.ts:71 加了 `typeof child.exitCode === 'number'`）之后的判据是：
   抛错里**只有**「我不得不硬杀」与「拆场后 :8000 仍有进程在监听」两条，**不再出现 rc=null**
   —— 硬杀之后 `exitCode` 是 null，旧代码拿它当"非 0 rc"，凭空指控一行根本不会出现的 stdout。
T2（rc 被强制成 1、文案仍印 PASS）：`_emit_serve_only_verdict` 的 `code = exit_code(checks)` → `code = 1`
   ⇒ 执行器自己声称拆场干净（PASS），但 rc=1。抛错必须点名 `rc=1` —— 这就是"读码不读文案"的红证。
   锚点是**两行**（单行 `code = exit_code(checks)` 在文件里命中 2 次，另一处是 `_emit()`），
   唯一性检查照旧不许绕过。

T1 按设计会在钉住的 :8000 上留一棵孤儿树（执行器被硬杀，自己的 shutdown() 没机会跑）。
收它走裁定 R-H48 那两条判据（`harvest()`）：**先证明那是本轮造的**才动手 ——
(a) 链上有命令行匹配自家签名的行，取其中**最靠上的那一行 = 子树根**（不是"走到的最上层"，
那个在实测里是正在跑的 Playwright CLI）；(b) 那个根在 `ROUND` 里，即本轮 spawn 的进程
或**它活着时**被登记下来的后代。任一条不满足就印出来交给人。`--dry-run` 同判据、只印不杀。
绝不按镜像名批量杀。
"""

import hashlib
import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

# R-H48 的两条判据要用的两份现场状态：
#   ROUND          = 本轮自己 spawn 的进程 + **它们还活着时**抓到的后代（判据 b 的依据）
#   START_LISTENERS= 起跑前就在 :8000 上的 PID（那些一定不是本轮造的，永远不收）
#   DRY            = --dry-run：走同一套判据、只印不杀
ROUND: set[str] = set()
START_LISTENERS: set[str] = set()
DRY = "--dry-run" in sys.argv

ROOT = Path(r"D:/工作/audit")
FE = ROOT / "frontend"
TS = FE / "e2e" / "global-teardown.ts"
JH = ROOT / "scripts" / "run_human_journey.py"
OUT = ROOT / ".superpowers" / "tmp" / "t7"
PORT = 8000

T1_OLD = "const EXIT_TIMEOUT_MS = 90_000"
T1_NEW = "const EXIT_TIMEOUT_MS = 1"
T2_OLD = (
    '    bad = [f"{c.name}={c.status}" for c in checks if c.status != CHECK_PASS]\n'
    "    code = exit_code(checks)"
)
T2_NEW = (
    '    bad = [f"{c.name}={c.status}" for c in checks if c.status != CHECK_PASS]\n'
    "    code = 1"
)


def sh(argv: list[str]) -> str:
    """取子进程输出：这台机器的 taskkill/netstat 是 GBK 控制台码页，
    按 utf-8 硬解会在读线程里抛 UnicodeDecodeError（本轮第一遍真抛了，读数还是对的，
    但不该让下一次重跑靠运气）—— 按字节取回来再 cp936→utf-8 两路降级。"""
    proc = subprocess.run(argv, capture_output=True)
    out = b"".join([proc.stdout or b"", proc.stderr or b""])
    for enc in ("utf-8", "cp936"):
        try:
            return out.decode(enc)
        except UnicodeDecodeError:
            continue
    return out.decode("utf-8", errors="replace")


def netstat_rows(which: str = "LISTENING") -> list[str]:
    out = sh(["netstat", "-ano"])
    return [ln.strip() for ln in out.splitlines() if f":{PORT} " in ln and which in ln]


def proc_info(pid: str) -> dict | None:
    """Get-CimInstance 量单个 PID 的父 PID / 命令行 / 创建时间（量不到就 None，不猜）。"""
    ps = (
        "Get-CimInstance Win32_Process -Filter \"ProcessId=%s\" | "
        "Select-Object ProcessId,ParentProcessId,CommandLine,CreationDate | ConvertTo-Json -Compress" % pid
    )
    raw = sh(["powershell", "-NoProfile", "-Command", ps]).strip()
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if isinstance(data, list):
        data = data[0] if data else None
    return data if isinstance(data, dict) else None


def fmt_created(value: str) -> str:
    """ConvertTo-Json 把 CreationDate 序列化成 /Date(毫秒)/ —— 换成人能读的本地时间戳。"""
    text = str(value or "")
    digits = "".join(ch for ch in text if ch.isdigit())
    if not digits:
        return text or "（没量到）"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(int(digits) / 1000))


def netstat_pids() -> set[str]:
    return {ln.split()[-1] for ln in netstat_rows()}


def children_map() -> dict[str, str]:
    """一趟 CIM 全量拿 pid→ppid。查不到就返回空表 —— 空表只让登记变少，**绝不**据此去杀东西。"""
    ps = ("Get-CimInstance Win32_Process | ForEach-Object { '{0}|{1}' -f $_.ProcessId, $_.ParentProcessId }")
    table: dict[str, str] = {}
    for line in sh(["powershell", "-NoProfile", "-Command", ps]).splitlines():
        parts = line.strip().split("|", 1)
        if len(parts) == 2 and parts[0].strip().isdigit():
            table[parts[0].strip()] = parts[1].strip()
    return table


def watch_round(root_pid: str, stop: "threading.Event") -> None:
    """R-H48 判据 (b) 的**取证时刻**：本轮的 node 还活着时，一趟趟把它的后代登记进 ROUND。

    孩子一死，进程表里那条父子关系就查不回来 —— 等 T1 把执行器硬杀掉之后再想"这是我造的吗"
    已经没有答案了（这正是 `scripts/hush_server.py::descendant_pids` 同一个口径）。
    """
    while not stop.is_set():
        try:
            table = children_map()
        except Exception:  # noqa: BLE001 - 登记不到只会让后面**不杀**，不会误杀
            stop.wait(1.0)
            continue
        changed = True
        while changed:
            changed = False
            for pid, ppid in table.items():
                if ppid in ROUND and pid not in ROUND:
                    ROUND.add(pid)
                    changed = True
        stop.wait(1.0)


# R-H48 判据 (a)：命令行像不像 HUSH 自己起的（与 hush-port.ts::looksLikeHush 同一条，两侧各自实现）。
SIG_EXEC = re.compile(r"[\\/]run_human_journey\.py")
SIG_UVICORN = re.compile(r"uvicorn app\.main:app --host 127\.0\.0\.1 --port %d(\s|$)" % PORT)


def hush_root_and_trail(pid: str) -> tuple[str | None, list[str]]:
    """自下而上走链，返回**最靠上的那一行自家进程**（子树根）与逐层读数。

    旧版 `topmost_ancestor()` 返回"走到的最上层"，那在实测里是正在跑的 Playwright CLI ——
    拿它当处置对象就是复审 N-1 那一族。链顶不是子树根，这两个问题是不同的问题。
    """
    trail: list[str] = []
    rows: list[tuple[str, str]] = []          # (pid, commandline)
    current, seen = str(pid), set()
    root: str | None = None
    for _ in range(5):
        info = proc_info(current)
        if not info:
            trail.append(f"    PID {current} 已经查不到（链到此为止）⇒ 量不到就不杀")
            break
        cmd = str(info.get("CommandLine") or "")
        ppid = str(info.get("ParentProcessId") or "")
        trail.append(f"    {current} ppid={ppid} 建于={fmt_created(info.get('CreationDate'))} :: {cmd[:110]}")
        rows.append((current, cmd))
        seen.add(current)
        if not ppid or ppid == "0" or ppid in seen:
            break
        current = ppid
    for pid_row, cmd in reversed(rows):       # rows 自下而上 ⇒ 反向第一个匹配 = 最靠上的那一行自家进程
        if SIG_EXEC.search(cmd) or SIG_UVICORN.search(cmd):
            root = pid_row
            break
    return root, trail


def harvest(label: str) -> str:
    """T1 造出的孤儿按 R-H48 收：**先证明那是本轮造的**，证明不了就印出来交给人。

    旧版这一句是散文：它对收尾那一刻 :8000 的**每个**监听 PID 走到"最上层活祖先"就 `taskkill /T`，
    既不查命令行、也不查归属，还会往上升一级去杀别人的整棵树（那棵树的根常常是 node/CLI）。
    """
    report = [f"[{label}] 现场 netstat :{PORT} = {netstat_rows() or '（空）'}"]
    rows = netstat_rows()
    if not rows:
        report.append(f"[{label}] 没有残留要收")
        return "\n".join(report)
    for row in rows:
        pid = row.split()[-1]
        root, trail = hush_root_and_trail(pid)
        report.extend(trail)
        basis_a = "命令行匹配自家签名" if root else "链上没有自家签名的行"
        basis_b = (f"子树根 {root} 在本轮进程集里" if root and root in ROUND
                   else f"子树根 {root or '（量不到）'} **不在**本轮进程集（{sorted(ROUND) or '空'}）里")
        if not root:
            report.append(f"[{label}] {pid}:不收（{basis_a} ⇒ 不是 HUSH 的，量出来的）")
            continue
        if root not in ROUND:
            report.append(f"[{label}] {pid}:不收（{basis_a} 但 {basis_b} —— 像 HUSH 不等于我造的，交给人）")
            continue
        if pid in START_LISTENERS:
            report.append(f"[{label}] {pid}:不收（起跑前就在 :{PORT} 上，本轮没造过它）")
            continue
        if DRY:
            report.append(f"[{label}] {pid}:--dry-run（会收 taskkill /T /PID {root}，这一遍不动手）")
            continue
        report.append(f"[{label}] {pid} → 自家子树根={root}（{basis_a}；{basis_b}）处置：taskkill /T /PID {root}")
        report.append(f"[{label}] taskkill /T /PID {root} -> {sh(['taskkill', '/T', '/PID', root]).strip().splitlines()[:2]}")
        time.sleep(1.5)
        if netstat_rows():
            report.append(f"[{label}] 还在听 → taskkill /F /T /PID {root} -> "
                          f"{sh(['taskkill', '/F', '/T', '/PID', root]).strip().splitlines()[:2]}")
            time.sleep(1.0)
    report.append(f"[{label}] 收完 netstat :{PORT} = {netstat_rows() or '（空 = 已无人监听）'}")
    return "\n".join(report)


def run(label: str) -> tuple[int, list[str]]:
    # 后代必须在这一遍**活着的时候**登记（见 watch_round），所以这里从 subprocess.run 换成 Popen。
    proc = subprocess.Popen(
        ["npx.cmd", "playwright", "test", "e2e/tests/audit-journey.spec.ts", "--reporter=line"],
        cwd=str(FE), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace",
    )
    ROUND.add(str(proc.pid))
    stop = threading.Event()
    watcher = threading.Thread(target=watch_round, args=(str(proc.pid), stop), daemon=True)
    watcher.start()
    try:
        out, err = proc.communicate(timeout=900)
    finally:
        stop.set()
        watcher.join(timeout=5)
    listen = netstat_rows()
    body = f"$ cd frontend && playwright test e2e/tests/audit-journey.spec.ts --reporter=line\n{out}\n---STDERR---\n{err}\n"
    body += "\n---PORT-HYGIENE---\n$ netstat -ano | grep '127.0.0.1:%d' | grep LISTENING\n" % PORT
    body += ("\n".join(listen) if listen else "（空 = :%d 已无人监听）" % PORT) + "\n"
    body += f"本轮进程集登记（判据 b 的依据）= {sorted(ROUND)}\n"
    body += f"rc={proc.returncode}\n"          # WI-H：退出码写进工件本身，别只留在我的终端
    (OUT / f"{label}_playwright.log").write_text(body, encoding="utf-8", newline="\n")
    hits = [ln.rstrip() for ln in (out + err).splitlines()
            if any(k in ln for k in ("拆场结论", "拆场干净", "硬杀", "监听", "passed", "failed"))]
    return proc.returncode, hits


def mutate(path: Path, old: str, new: str, label: str) -> tuple[int, list[str]]:
    original = path.read_bytes()
    before = hashlib.md5(original).hexdigest()
    text = original.decode("utf-8")
    assert text.count(old) == 1, f"{label} 锚点命中 {text.count(old)} 次"
    path.write_bytes(text.replace(old, new, 1).encode("utf-8"))
    try:
        rc, hits = run(label)
        print(f"[{label}] rc={rc}")
        for h in hits:
            print("    " + h.strip())
        return rc, hits
    finally:
        path.write_bytes(original)
        after = hashlib.md5(path.read_bytes()).hexdigest()
        assert after == before, f"{label} 还原失败"
        print(f"   [{label} 还原 md5={before} OK]")


def fresh_scratch_dirs(started: float) -> list[str]:
    """只认**本轮这次硬杀**留下的 scratch：必须是目录、名字是 `hush-<yyyymmdd-hhmmss>`、mtime 不早于起跑。

    两个写法都错过，都记在案：第一版是宽 glob `hush-*`，把 2026-10-22 遗留的 hush-probe-… 一起删了
    （越界）；第二版改成 `name[5:].isdigit()`，可时间戳中间那个横杠让它对真名字**永远不成立**
    （假严格，一条也匹配不到）—— 反例是 WI-E 现场量到的 `hush-20261023-031313`。"""
    return sorted(
        p.name for p in (ROOT / ".superpowers" / "tmp").glob("hush-*")
        if p.is_dir() and re.fullmatch(r"hush-\d{8}-\d{6}", p.name) and p.stat().st_mtime >= started
    )


def main() -> int:
    started = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    print(f"起跑前 netstat :{PORT} = {netstat_rows() or '（空）'}")
    START_LISTENERS.update(netstat_pids())
    if START_LISTENERS:
        # 与另两本脚本同一口径：起跑前就有人听着 ⇒ 别人在用这个靶，本轮不拿它当自己的孤儿，也不起跑。
        print(f"[0] :{PORT} 起跑前已被 {sorted(START_LISTENERS)} 占着 —— BLOCKED，不在别人的靶上跑变异")
        return 3

    rc1, hits1 = mutate(TS, T1_OLD, T1_NEW, "T1")
    print(harvest("T1"))
    leftovers = fresh_scratch_dirs(started)
    print(f"[T1] 本轮硬杀留下的执行器 scratch（设计如此，逐个删）= {leftovers or '（空）'}")
    for name in leftovers:
        subprocess.run(["cmd", "/c", "rmdir", "/S", "/Q", str(ROOT / ".superpowers" / "tmp" / name)],
                       capture_output=True)
    print(f"[T1] 删完再看本轮 scratch = {fresh_scratch_dirs(started) or '（空）'}")

    rc2, hits2 = mutate(JH, T2_OLD, T2_NEW, "T2")

    rc3, hits3 = run("wiB_clean")
    print(f"[wiB_clean] rc={rc3}")
    for h in hits3:
        print("    " + h.strip())

    joined1, joined2, joined3 = ("\n".join(x) for x in (hits1, hits2, hits3))
    checks = [
        ("T1 rc≠0", rc1 != 0),
        ("T1 见 1 passed（测试体自己是绿的）", "1 passed" in joined1),
        ("T1 抛错里有『我不得不硬杀』", "我不得不硬杀" in joined1),
        ("T1 抛错里有『仍有进程在监听』", "仍有进程在监听" in joined1),
        ("T1 抛错里不再出现 rc=null（本轮改动要买的那一条）", "rc=null" not in joined1),
        ("T2 rc≠0", rc2 != 0),
        ("T2 抛错点名 rc=1", "HUSH 自己报拆场不干净（rc=1）" in joined2),
        ("T2 执行器 stdout 那行仍是 PASS（读码不读文案的红证）", "# HUSH 拆场结论: PASS" in joined2),
        ("干净跑 rc=0", rc3 == 0),
        ("干净跑 1 passed", "1 passed" in joined3),
        ("干净跑拆场干净", "拆场干净" in joined3),
        ("两份红证日志都在盘上", all((OUT / f"{n}_playwright.log").exists() for n in ("T1", "T2"))),
        ("T1/T2 的 rc 来自本次 run（都非 0，不是脚本里的常量）", rc1 != 0 and rc2 != 0),
    ]
    for name, ok in checks:
        print(f"  [{'OK ' if ok else '不OK'}] {name}")
    print(f"收尾 netstat :{PORT} = {netstat_rows() or '（空）'}")
    print("判定：", "全部满足" if all(ok for _, ok in checks) else "有没满足的项，见上")
    return 0 if all(ok for _, ok in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
