"""变异自证：把守卫的**触发条件**改成永假（不是删字符串），看新用例红不红。

姿势：读字节 → 改 → 跑 pytest → 写字节回去 → 比 md5。全程不碰 git（工作树里有并发会话）。
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:/工作/audit")
TARGET = ROOT / "app/services/chain_audit.py"
OLD = "            if counter.value > tail_seq:\n"
NEW = "            if False and counter.value > tail_seq:  # MUTATION\n"


def run_tests() -> tuple[int, str]:
    p = subprocess.run(
        [str(ROOT / ".venv/Scripts/python.exe"), "-X", "utf8", "-m", "pytest",
         "tests/test_chain_truncation_guard.py", "-q", "--no-header", "-rN"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    )
    tail = [l for l in (p.stdout + p.stderr).splitlines() if "passed" in l or "failed" in l or "error" in l]
    return p.returncode, " | ".join(tail[-2:])


def main() -> int:
    before = TARGET.read_bytes()
    md5_before = hashlib.md5(before).hexdigest()
    text = before.decode("utf-8")
    if text.count(OLD) != 1:
        print(f"锚点命中 {text.count(OLD)} 次，不是 1 —— 拒绝动手")
        return 2

    print("改前（守卫在位）:", *run_tests(), sep=" ")
    TARGET.write_text(text.replace(OLD, NEW), encoding="utf-8", newline="\n")
    try:
        rc, summary = run_tests()
        print(f"变异后（守卫永假）: rc={rc} {summary}")
        print("期望：恰好 1 条红（test_deleting_the_tail_row_is_reported_below_counter）")
    finally:
        TARGET.write_bytes(before)
        md5_after = hashlib.md5(TARGET.read_bytes()).hexdigest()
        print(f"还原比 md5: {md5_before[:12]} == {md5_after[:12]} -> "
              + ("一致" if md5_before == md5_after else "**不一致，立刻查**"))
    print("还原后:", *run_tests(), sep=" ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
