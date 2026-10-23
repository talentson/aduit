"""F-16 那两条判据的**可红性**证明（Task 9 T9-2 第 3 条要求"要么可红、要么降级"）。

形状与本仓既有变异一致：**读字节 → 改 → 跑 → 写回 → 比 md5**，全程不碰 git
（`git stash`/`checkout` 在并发会话同树下是禁忌，见 R-H9；这里只动 `frontend/e2e/global-teardown.ts`
一个文件，且 `finally` 里无条件还原）。跑的是 **pytest 本体**，不是判据函数 ——
" predicate 会翻转"不等于"这条用例真的会红"，Task 7 之后我不再接受前者冒充后者。

用法：.venv/Scripts/python.exe -X utf8 .superpowers/t9/mut_f16.py
"""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TARGET = REPO / "frontend" / "e2e" / "global-teardown.ts"
PY = str(REPO / ".venv" / "Scripts" / "python.exe")

MUTATIONS: list[tuple[str, str, bytes, bytes]] = [
    (
        "MY-a 摘掉 typeof number 守卫",
        "把 `typeof child.exitCode === 'number' && ` 删掉 ⇒ 硬杀后 rc=null 会被读成'拆场不干净'",
        b"typeof child.exitCode === 'number' && ",
        b"",
    ),
    (
        "MY-b 把中文文案当判据",
        "在判 rc 之前先 `stdout.includes('拆场不干净')` ⇒ 执行器改一句话就静默失效",
        b"if (state.started && typeof child.exitCode === 'number' && child.exitCode !== 0) {",
        b"if (stdout.includes('\xe6\x8b\x86\xe5\x9c\xba\xe4\xb8\x8d\xe5\xb9\xb2\xe5\x87\x80')) {"
        b" if (state.started && typeof child.exitCode === 'number' && child.exitCode !== 0) {",
    ),
]


def run_f16() -> tuple[int, str]:
    proc = subprocess.run(
        [PY, "-X", "utf8", "-m", "pytest", "tests/test_human_journey_findings.py",
         "-k", "f16", "-q", "-p", "no:cacheprovider"],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
    )
    tail = [ln for ln in (proc.stdout + proc.stderr).splitlines() if ln.strip()][-1:]
    return proc.returncode, (tail[0] if tail else "(无输出)")


def main() -> int:
    original = TARGET.read_bytes()
    original_md5 = hashlib.md5(original).hexdigest()
    print(f"原件 md5 = {original_md5}  长度 = {len(original)} 字节")
    rc_base, line_base = run_f16()
    print(f"[基线] 未变异跑 -k f16 → rc={rc_base}  {line_base}")
    failures = 0
    for name, why, needle, replacement in MUTATIONS:
        if needle not in original:
            print(f"[跳过] {name}：靶子不在文件里 —— 形状变了，先改这本脚本")
            failures += 1
            continue
        mutated = original.replace(needle, replacement, 1)
        try:
            TARGET.write_bytes(mutated)
            rc, line = run_f16()
        finally:
            TARGET.write_bytes(original)
        restored_md5 = hashlib.md5(TARGET.read_bytes()).hexdigest()
        verdict = "红（判据有效）" if rc != 0 else "绿（**这条判据是装饰**）"
        if rc == 0:
            failures += 1
        print(f"[{name}] rc={rc} → {verdict}  {line}")
        print(f"          理由：{why}")
        print(f"          还原后 md5 = {restored_md5}  与原件一致 = {restored_md5 == original_md5}")
    print("判定 =", "全部可红，还原无残留" if failures == 0 else f"{failures} 处不合格")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
