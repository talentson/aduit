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
收它只用现场量到的 PID：先 netstat 取监听 PID，再沿 Get-CimInstance 的 ParentProcessId 走到
**最上层的活祖先**，`taskkill /T /PID <那个 PID>`（不动就不掉时补 /F）。绝不按镜像名批量杀。
"""

import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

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


def topmost_ancestor(pid: str) -> tuple[str, list[str]]:
    """沿 ParentProcessId 往上走（最多 5 层、见到断链就停），返回（最上层活祖先，逐层读数）。"""
    trail = []
    current = str(pid)
    seen = {current}
    for _ in range(5):
        info = proc_info(current)
        if not info:
            trail.append(f"    PID {current} 已经查不到（链到此为止）")
            break
        cmd = str(info.get("CommandLine") or "")[:110]
        trail.append(
            "    %s ppid=%s 建于=%s :: %s"
            % (info.get("ProcessId"), info.get("ParentProcessId"),
               fmt_created(info.get("CreationDate")), cmd)
        )
        parent = str(info.get("ParentProcessId") or "")
        if not parent or parent in seen:
            break
        if not proc_info(parent):
            trail.append(f"    父 {parent} 已不在进程表里 ⇒ {current} 就是最上层活祖先")
            break
        current = parent
        seen.add(current)
    return current, trail


def harvest(label: str) -> str:
    """T1 造出的孤儿按约束 6 收掉：只杀本轮现场量到的 PID，前后读数都留字。"""
    report = [f"[{label}] 现场 netstat :{PORT} = {netstat_rows() or '（空）'}"]
    rows = netstat_rows()
    if not rows:
        report.append(f"[{label}] 没有残留要收")
        return "\n".join(report)
    for row in rows:
        pid = row.split()[-1]
        ancestor, trail = topmost_ancestor(pid)
        report.extend(trail)
        report.append(f"[{label}] 监听 PID={pid} → 最上层活祖先={ancestor}，处置：taskkill /T /PID {ancestor}")
        out = sh(["taskkill", "/T", "/PID", ancestor])
        report.append(f"[{label}] taskkill /T /PID {ancestor} -> {out.strip().splitlines()[:2]}")
        time.sleep(1.5)
        if netstat_rows():
            out = sh(["taskkill", "/F", "/T", "/PID", ancestor])
            report.append(f"[{label}] 还在听 → taskkill /F /T /PID {ancestor} -> {out.strip().splitlines()[:2]}")
            time.sleep(1.0)
    report.append(f"[{label}] 收完 netstat :{PORT} = {netstat_rows() or '（空 = 已无人监听）'}")
    return "\n".join(report)


def run(label: str) -> tuple[int, list[str]]:
    proc = subprocess.run(
        ["npx.cmd", "playwright", "test", "e2e/tests/audit-journey.spec.ts", "--reporter=line"],
        cwd=str(FE), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900
    )
    listen = netstat_rows()
    body = proc.stdout + "\n---STDERR---\n" + proc.stderr
    body += "\n---PORT-HYGIENE---\n$ netstat -ano | grep '127.0.0.1:%d' | grep LISTENING\n" % PORT
    body += ("\n".join(listen) if listen else "（空 = :%d 已无人监听）" % PORT) + "\n"
    (OUT / f"{label}_playwright.log").write_text(body, encoding="utf-8", newline="\n")
    hits = [ln.rstrip() for ln in (proc.stdout + proc.stderr).splitlines()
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
