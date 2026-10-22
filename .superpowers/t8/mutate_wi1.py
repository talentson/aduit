#!/usr/bin/env python3
"""Task 8 WI-1 的变异驱动：证明 F-10 / F-11 / F-12 三条判据各有牙（不是文案匹配的空真）。

姿势是本仓既有那一条（参考 .superpowers/tmp/mut_task5_fix5.py）：
读字节 → 打变异 → 跑那几条判据 → **写回原字节** → 比 md5。
任何一步抛异常都先把原字节写回，绝不把变异留在工作树里。

每条变异都在报告里对应一行"改坏 → 哪几条红"。
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

REPO = Path(r"D:/工作/audit")
BAT = REPO / "start.bat"
VITE = REPO / "frontend" / "vite.config.ts"
OUT = REPO / ".superpowers" / "tmp" / "t8"

TARGETS = ("f10_start_bat or f11_start_bat or f12_start_bat")

# (名字, 文件, 原文, 变异后, 期望红的判据)
MUTATIONS = [
    ("MUT-1 vite 换端口（F-12 方向 A）", VITE, "    port: 5173,", "    port: 3000,",
     {"test_f12_start_bat_advertises_the_port_vite_actually_listens_on"}),
    ("MUT-2 start.bat 前端探针回到 8080（F-12 方向 B）", BAT,
     "curl -s http://localhost:5173 >nul 2>&1", "curl -s http://localhost:8080 >nul 2>&1",
     {"test_f10_start_bat_does_not_advertise_the_wrong_frontend_port",
      "test_f12_start_bat_advertises_the_port_vite_actually_listens_on"}),
    ("MUT-3 摘掉老 venv\\ 兼容分支（F-11③ 的护栏）", BAT,
     'if not defined VENV_DIR if exist "venv\\Scripts\\activate.bat" set "VENV_DIR=venv"',
     'if not defined VENV_DIR if exist "other\\Scripts\\activate.bat" set "VENV_DIR=venv"',
     {"test_f11_start_bat_never_falls_back_to_the_system_python"}),
    ("MUT-4 把 pip 执行行加回去、文案不动（F-11④ 的牙）", BAT,
     'set "PY=%VENV_DIR%\\Scripts\\python.exe"',
     'set "PY=%VENV_DIR%\\Scripts\\python.exe"\npip install -r requirements.txt',
     {"test_f11_start_bat_never_falls_back_to_the_system_python"}),
    ("MUT-5 只把探测行改成老目录名（F-11②′ 的牙）", BAT,
     'if exist ".venv\\Scripts\\activate.bat" set "VENV_DIR=.venv"',
     'if exist "venv\\Scripts\\activate.bat" set "VENV_DIR=venv"',
     {"test_f11_start_bat_never_falls_back_to_the_system_python"}),
    ("MUT-6 后端探针改成一个陌生端口（F-12 的 stray 那一半）", BAT,
     "curl -s http://localhost:8000/api/_health_ping >nul 2>&1",
     "curl -s http://localhost:8123/api/_health_ping >nul 2>&1",
     {"test_f12_start_bat_advertises_the_port_vite_actually_listens_on"}),
]


def run_suite(tag: str) -> set[str]:
    """跑那三条判据，返回红了哪些（名字，不带参数化后缀）。"""
    out = OUT / f"mut_{tag}.txt"
    proc = subprocess.run(
        [str(REPO / ".venv" / "Scripts" / "python.exe"), "-X", "utf8", "-m", "pytest",
         "tests/test_human_journey_findings.py", "-q", "-p", "no:cacheprovider", "-k", TARGETS],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=600)
    out.write_text(f"$ pytest -k {TARGETS}\nexit_code={proc.returncode}\n\n{proc.stdout}\n{proc.stderr}",
                   encoding="utf-8", newline="\n")
    failed = set()
    for line in proc.stdout.splitlines():
        if line.startswith("FAILED "):
            failed.add(line.split("::", 1)[1].split(" ")[0])
    return failed


def main() -> int:
    originals: dict[Path, bytes] = {}
    for path in {m[1] for m in MUTATIONS}:
        originals[path] = path.read_bytes()
    rows: list[str] = []
    rc_all = 0
    for index, (name, path, needle, replacement, expected) in enumerate(MUTATIONS, start=1):
        text = originals[path].decode("utf-8")
        count = text.count(needle)
        if count != 1:
            rows.append(f"{name}: **锚点不唯一** count={count} ⇒ 这条变异无法定点，判据未验证")
            rc_all = 1
            continue
        mutated = text.replace(needle, replacement)
        path.write_bytes(mutated.encode("utf-8"))
        try:
            failed = run_suite(f"{index}")
        finally:
            path.write_bytes(originals[path])
        restored = hashlib.md5(path.read_bytes()).hexdigest() == hashlib.md5(originals[path]).hexdigest()
        verdict = "RED-AS-EXPECTED" if expected <= failed and failed else "NOT-RED"
        if not (expected <= failed and restored):
            rc_all = 1
        rows.append(
            f"{name}\n  期望红: {sorted(expected)}\n  实测红({len(failed)}): {sorted(failed)}\n"
            f"  还原: {'md5 一致' if restored else '!!! md5 不一致 !!!'}\n  判定: {verdict}")
    report = "\n".join(rows)
    (OUT / "mut_wi1_summary.txt").write_text(report, encoding="utf-8", newline="\n")
    print(report)
    print(f"\ndriver_exit={rc_all}")
    return rc_all


if __name__ == "__main__":
    raise SystemExit(main())
