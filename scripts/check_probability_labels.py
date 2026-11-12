"""展示层静态守卫：份额/刻度不许印成概率（重构批 3 Task 3，2026-11-10）。

为什么需要它：`DataCollection.tsx`、`Projects.tsx`、`Dashboard.tsx` 曾经把 0–1 的
相似度/份额乘 100 印成「置信度 78%」「可信度 100%」，而后端根本没有置信度列
（`audit_findings` 没有这一列，那几个数要么是相似度、要么是 `Math.random()`）。
读的人会把它当成"这条结论有多大把握"——这是判据层面的谎，不是排版问题。

判据的口径是**可执行那行**：先把注释剥掉，再判"这一行里同时出现 `置信度`/`可信度` 与 `%`"。
注释里出现这两个词是**允许**的——本仓的注释正是在解释"以前这里印过什么、为什么删掉"，
把它们一起判红会逼着下一次改动去删解释。

第一版按"行首是 `//` / `*`"判注释，在**未改动的真实文件**上就误报了一条：
`Projects.tsx:545` 是 `/** … */` 块注释的续行，行首既不是 `//` 也不是 `*`。
所以现在按状态机逐行剥注释（`/* … */` 跨行、`//` 到行尾），再判剥完之后剩下的代码段。
取舍写在明处：字符串里的 `//`（例如 URL）会把该行后半段当成注释截掉，这是**漏报**方向
（守卫偏松），不是误报方向；要更严就得上 AST，本判据不值那个成本。

用法：

    python scripts/check_probability_labels.py              # 默认三个靶子
    python scripts/check_probability_labels.py A.tsx B.tsx  # 显式路径（自证/变异用）

输出：stdout 只有一个整数（命中条数），逐条罪证打到 stderr —— 台账钉的是读数不是叙事。
退出码：0 = 零命中；1 = 有命中；2 = 靶子文件不存在（不能把"文件没了"读成"零命中"）。
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

DEFAULT_TARGETS = [
    REPO / "frontend/src/modules/audit/pages/DataCollection.tsx",
    REPO / "frontend/src/modules/audit/pages/Projects.tsx",
    REPO / "frontend/src/modules/dashboard/pages/Dashboard.tsx",
]

WORDS = ("置信度", "可信度")


def strip_comments(lines: list[str]) -> list[str]:
    """把每行剥成"只剩代码"的形式：`/* … */` 跨行屏蔽、`//` 到行尾屏蔽。"""
    out: list[str] = []
    in_block = False
    for raw in lines:
        code: list[str] = []
        i = 0
        while i < len(raw):
            if in_block:
                end = raw.find("*/", i)
                if end == -1:
                    i = len(raw)
                else:
                    in_block = False
                    i = end + 2
                continue
            start = raw.find("/*", i)
            line_end = raw.find("//", i)
            if line_end != -1 and (start == -1 or line_end < start):
                code.append(raw[i:line_end])
                i = len(raw)
            elif start != -1:
                code.append(raw[i:start])
                in_block = True
                i = start + 2
            else:
                code.append(raw[i:])
                i = len(raw)
        out.append("".join(code))
    return out


def scan(path: Path) -> list[tuple[int, str]]:
    """返回 [(行号, 剥完注释后的代码段)]；只有代码段里同时有词与 `%` 才算命中。"""
    lines = path.read_text(encoding="utf-8").splitlines()
    hits: list[tuple[int, str]] = []
    for no, code in enumerate(strip_comments(lines), 1):
        if "%" not in code:
            continue
        if any(word in code for word in WORDS):
            hits.append((no, code.strip()))
    return hits


def main(argv: list[str]) -> int:
    targets = [Path(a) for a in argv[1:]] or DEFAULT_TARGETS
    missing = [p for p in targets if not p.is_file()]
    if missing:
        for p in missing:
            print(f"靶子不存在：{p}", file=sys.stderr)
        return 2

    total = 0
    for path in targets:
        for no, code in scan(path):
            total += 1
            print(f"{path}:{no}: {code}", file=sys.stderr)

    print(total)
    return 0 if total == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
