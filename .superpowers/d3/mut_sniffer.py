"""把 D3 修复的**行为**退回旧版（不限候选集 + 无条件采纳嗅探结果），看哪条用例红。

这是"判据能不能红"的证明：如果退回去还是全绿，那四条用例就是自我循环，
而我对 csv 嗅探这件事说的所有话都没有仪器支撑。
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:/工作/audit")
TARGET = "app/services/data_collector.py"

NEW = (
    "        try:\n"
    '            dialect = sniffer.sniff(content[:4096], delimiters=",;\\t|")\n'
    '            if dialect.delimiter in (",", ";", "\\t", "|"):\n'
    "                delimiter = dialect.delimiter\n"
    "        except Exception:\n"
    "            pass\n"
)
OLD = (
    "        try:\n"
    "            dialect = sniffer.sniff(content[:4096])\n"
    "            delimiter = dialect.delimiter\n"
    "        except Exception:\n"
    "            pass\n"
)


def run() -> tuple[int, str]:
    p = subprocess.run(
        [str(ROOT / ".venv/Scripts/python.exe"), "-X", "utf8", "-m", "pytest",
         "tests/test_data_collector_csv.py", "-q", "--no-header", "--tb=line",
         "-p", "no:cacheprovider"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    )
    out = (p.stdout + p.stderr).splitlines()
    keep = [l for l in out if l.startswith("FAILED") or "passed" in l or "failed" in l]
    return p.returncode, "\n".join(keep)[:900]


def main() -> int:
    p = ROOT / TARGET
    before = p.read_bytes()
    md5_before = hashlib.md5(before).hexdigest()
    text = before.decode("utf-8")
    if text.count(NEW) != 1:
        print(f"新代码锚点命中 {text.count(NEW)} 次，不是 1 —— 拒绝动手")
        return 2
    p.write_text(text.replace(NEW, OLD), encoding="utf-8", newline="\n")
    try:
        rc, summary = run()
        print(f"退回旧实现：rc={rc}\n{summary}")
        print("期望：test_single_column... 与 test_used_delimiter... 至少一条红")
    finally:
        p.write_bytes(before)
        md5_after = hashlib.md5(p.read_bytes()).hexdigest()
        print(f"还原比 md5: {md5_before[:12]} == {md5_after[:12]} -> "
              + ("一致" if md5_before == md5_after else "**不一致，立刻查**"))
    rc, summary = run()
    print(f"还原后：rc={rc} {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
