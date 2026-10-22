#!/usr/bin/env python3
"""修 §0 里两句我写错的读数（都在 2026-10-23 重量过）：

1. `grep -cF 'venv\\Scripts' start.bat` 在**新**文件上是 4（`:54/:55/:60/:75`），不是 R-H47
   在旧文件上量到的 2；完整字面量 `venv\\Scripts\\activate.bat` 才是 2。
2. "用 `--base-url` 会往那个库注册账户"这句话的出处是台账 `j6b_…` 行的 hint，
   不是"第 31 行"（那是我自己那份工件的行号，读者没有那份文件）。
"""
from __future__ import annotations

from pathlib import Path

DOC = Path(r"D:/工作/audit/docs/OPERATIONS.md")

OLD_BULLET = [
    "* Git Bash 里跑 `grep` 数反斜杠字面量要用 `grep -cF`：",
    r"  实测 `grep -c 'venv\\Scripts' start.bat` = **0**（假读数），",
    r"  `grep -cF 'venv\Scripts' start.bat` = **2**（真读数）。R-H47 记过一次同族假红。",
]
NEW_BULLET = [
    "* Git Bash 里数反斜杠字面量要用 `grep -cF`（用 `-c` 不带 `-F` 时 `\\S` 是未定义转义，",
    "  会量出**假 0**），而且**每次重量**：2026-10-23 现量 `start.bat` ⇒",
    r"  `grep -c 'venv\Scripts' start.bat` = 0（假），`grep -cF 'venv\Scripts' start.bat` = 4",
    r"  （`:54`/`:55`/`:60`/`:75` 四行），`grep -cF 'venv\Scripts\activate.bat' start.bat` = 2",
    "  （只有那两个存在性探测行）。R-H47 给的 2 是**改前**文件上 `-cF 'venv\\Scripts'` 的数，",
    "  同一个命令在新文件上现在是 4 —— 这类数隔天就必须重量，别抄上一轮的读数。",
]


def main() -> int:
    text = DOC.read_text(encoding="utf-8")
    lines = text.split("\n")

    # 1) 替换那条 grep bullet（整块逐行匹配，命中必须恰好一次）
    hits = [i for i in range(len(lines) - len(OLD_BULLET) + 1)
            if lines[i:i + len(OLD_BULLET)] == OLD_BULLET]
    assert len(hits) == 1, f"grep bullet 锚点命中 {hits}（要求恰好 1）"
    lines[hits[0]:hits[0] + len(OLD_BULLET)] = NEW_BULLET

    # 2) 修 --base-url 那句的出处
    needle = "台账第 31 行自己写着"
    replacement = "那句话写在台账 `j6b_second_approver_available` 行的 hint 里："
    assert text.count(needle) == 1, text.count(needle)
    text = "\n".join(lines).replace(needle, replacement)

    DOC.write_bytes(text.encode("utf-8"))
    raw = DOC.read_bytes()
    print("patched; bytes", len(raw), "CRLF", raw.count(b"\r\n"), "LF", raw.count(b"\n"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
