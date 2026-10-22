"""Task 7 修复轮 WI-A 的红证 + 口令 grep（一次性工件，形状照 mut_m9_and_final.py）。

为什么需要一个「把口令沉到仓外文件」的观测垫片：本轮 admin 口令是 globalSetup 里
`Math.random()` 生成的，跑完没人知道它是什么 —— 而 WI-A 的验收要的是「对日志与附件
grep 本轮口令，必须 0 命中」。不印它、不猜它，只能在跑的那一刻把它量下来：临时多写一个
`.superpowers/tmp/t7/.wiA_pw`（被 .gitignore 的 `tmp/` 挡住：不进 git、不进任何日志、
跑完立刻删），随后只拿它做 grep -c，任何一处打印都只印**计数**。垫片不碰旅程形状。

两条变异各自按 md5 存底还原：
  SINK —— global-setup.ts 的观测垫片（唯一作用是 appendFileSync 那一行）。
  M9   —— 用户名那一句的定位器换成 getByLabel（子串命中「记住用户名」的 checkbox）。
"""

import hashlib
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:/工作/audit")
FE = ROOT / "frontend"
SPEC = FE / "e2e" / "tests" / "audit-journey.spec.ts"
SETUP = FE / "e2e" / "global-setup.ts"
OUT = ROOT / ".superpowers" / "tmp" / "t7"
SINK = OUT / ".wiA_pw"
TESTRESULTS = FE / "e2e" / "test-results"

IMPORT_OLD = "import { existsSync, mkdtempSync, readFileSync } from 'node:fs'"
IMPORT_NEW = "import { appendFileSync, existsSync, mkdtempSync, readFileSync } from 'node:fs'"
PASS_OLD = "  const adminPassword = `Hush@e2e${Math.random().toString(36).slice(2, 12)}aB7`"
SINK_STMT = (
    "\n  // WI-A 观测垫片：把本轮口令写进仓外文件，只为事后能 grep「日志里到底有没有它」。跑完即删。\n"
    "  if (process.env.HUSH_PW_SINK) appendFileSync(process.env.HUSH_PW_SINK, adminPassword + String.fromCharCode(10))"
)
M9_OLD = "await expect(page.getByPlaceholder('用户名')).toHaveValue(user)"
M9_NEW = "await expect(page.getByLabel('用户名')).toHaveValue(user)"


def md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def apply(path: Path, pairs: list[tuple[str, str]]) -> bytes:
    """施加一组定点替换；每个锚点必须唯一命中（不许绕过唯一性检查）。返回改前的原始字节。"""
    original = path.read_bytes()
    text = original.decode("utf-8")
    for old, new in pairs:
        assert text.count(old) == 1, f"{path.name} 锚点命中 {text.count(old)} 次：{old[:48]}"
        text = text.replace(old, new, 1)
    path.write_bytes(text.encode("utf-8"))
    return original


def netstat_8000() -> str:
    proc = subprocess.run(
        ["netstat", "-ano"], capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    rows = [ln.strip() for ln in proc.stdout.splitlines() if ":8000 " in ln and "LISTENING" in ln]
    return "\n".join(rows) if rows else "（空 = :8000 已无人监听）"


def run_playwright(label: str) -> int:
    """跑一趟并把 netstat 读数写进同一份日志（约束 6：每次跑完现场量 :8000）。"""
    proc = subprocess.run(
        ["npx.cmd", "playwright", "test", "e2e/tests/audit-journey.spec.ts", "--reporter=line"],
        cwd=str(FE),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=900,
        env={**os.environ, "HUSH_PW_SINK": str(SINK)},
    )
    body = proc.stdout + "\n---STDERR---\n" + proc.stderr
    body += "\n---PORT-HYGIENE---\n$ netstat -ano | grep '127.0.0.1:8000' | grep LISTENING\n"
    body += netstat_8000() + "\n"
    (OUT / f"{label}_playwright.log").write_text(body, encoding="utf-8", newline="\n")
    tail = [ln for ln in proc.stdout.splitlines() if ln.strip()][-4:]
    print(f"[{label}] rc={proc.returncode}\n    " + " || ".join(tail), flush=True)
    print(f"[{label}] netstat :8000 -> {netstat_8000().splitlines()[0][:100]}", flush=True)
    return proc.returncode


def grep_count(value: str, target: Path) -> int:
    if not target.exists():
        return 0
    if target.is_dir():
        return sum(grep_count(value, f) for f in target.rglob("*") if f.is_file())
    return target.read_bytes().count(value.encode("utf-8"))


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    SINK.unlink(missing_ok=True)
    baseline_setup, baseline_spec = md5(SETUP), md5(SPEC)

    # 1) SINK 垫片 + M9 变异：红必须还落在「用户名」那一句上。
    backups = [
        apply(SETUP, [(IMPORT_OLD, IMPORT_NEW), (PASS_OLD, PASS_OLD + SINK_STMT)]),
        apply(SPEC, [(M9_OLD, M9_NEW)]),
    ]
    try:
        rc9 = run_playwright("wiA_M9")
    finally:
        SETUP.write_bytes(backups[0])
        SPEC.write_bytes(backups[1])
        print(f"[还原] global-setup.ts md5={md5(SETUP)} == {baseline_setup} -> "
              f"{'OK' if md5(SETUP) == baseline_setup else '漂移！'}")
        print(f"[还原] audit-journey.spec.ts md5={md5(SPEC)} == {baseline_spec} -> "
              f"{'OK' if md5(SPEC) == baseline_spec else '漂移！'}")

    # 2) 干净跑（只带 SINK 垫片；旅程一字未动）。
    backups = [apply(SETUP, [(IMPORT_OLD, IMPORT_NEW), (PASS_OLD, PASS_OLD + SINK_STMT)])]
    try:
        rc_clean = run_playwright("wiA_clean")
    finally:
        SETUP.write_bytes(backups[0])
        assert md5(SETUP) == baseline_setup, "global-setup.ts 还原漂移"
        print(f"[还原] global-setup.ts md5={md5(SETUP)} -> OK")

    # 3) 口令 grep：本轮两趟各自的真口令（值不印），只印计数。
    if not SINK.exists():
        print("[口令grep] 没量到口令（SINK 不存在）—— 这一条记 BLOCKED，不折成 0 命中")
        return 3
    passwords = [ln for ln in SINK.read_text(encoding="utf-8").splitlines() if ln]
    print(f"[口令grep] 读到 {len(passwords)} 条本轮口令（值不印，跑完即删）")
    targets = [OUT / "wiA_M9_playwright.log", OUT / "wiA_clean_playwright.log", TESTRESULTS]
    hits = 0
    for idx, pw in enumerate(passwords, start=1):
        for tgt in targets:
            n = grep_count(pw, tgt)
            hits += n
            print(f"    grep -c <口令#{idx}，{len(pw)} 字符> {tgt.relative_to(ROOT)} = {n}")
    SINK.unlink()
    print(f"[口令grep] 合计命中 = {hits}；SINK 已删（还在盘上={SINK.exists()}）")

    ok = rc9 != 0 and rc_clean == 0 and hits == 0
    print("判定：M9 必须 rc≠0、干净跑必须 rc=0、口令命中必须 0 ——", "OK" if ok else "不 OK")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
