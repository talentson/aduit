"""把 `_approve_cas` 的谓词退回"只按 id 无条件写"，看新用例红不红。

红 ⇒ 这四条真的在守并发不变量；不红 ⇒ 它们是自我循环，我就没有权利说"修好了"。
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:/工作/audit")
TARGET = "app/api/findings.py"

OLD = """            AuditFinding.id == finding_id,
            or_(
                AuditFinding.reviewed.is_(False),
                AuditFinding.reviewed_by.is_(None),
                AuditFinding.reviewed_by == actor,
            ),
"""
NEW = """            AuditFinding.id == finding_id,
            # MUTATION: 去掉比较-交换的谓词，退回「无条件覆盖」
"""


def run() -> str:
    p = subprocess.run(
        [str(ROOT / ".venv/Scripts/python.exe"), "-X", "utf8", "-m", "pytest",
         "tests/test_review_concurrency.py", "-q", "--no-header", "--tb=line",
         "-p", "no:cacheprovider"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    )
    out = (p.stdout + p.stderr).splitlines()
    return "\n".join([l for l in out if l.startswith("FAILED")
                      or "passed" in l or "failed" in l])[:700]


def main() -> int:
    fp = ROOT / TARGET
    before = fp.read_bytes()
    md5_before = hashlib.md5(before).hexdigest()
    text = before.decode("utf-8")
    if text.count(OLD) != 1:
        print(f"谓词锚点命中 {text.count(OLD)} 次，不是 1 —— 拒绝动手")
        return 2
    fp.write_text(text.replace(OLD, NEW), encoding="utf-8", newline="\n")
    try:
        print("去掉 CAS 谓词之后：")
        print(run())
    finally:
        fp.write_bytes(before)
        ok = hashlib.md5(fp.read_bytes()).hexdigest() == md5_before
        print(f"还原比 md5: {md5_before[:12]} -> {'一致' if ok else '**不一致，立刻查**'}")
    print("还原之后：")
    print(run())
    return 0


if __name__ == "__main__":
    sys.exit(main())
