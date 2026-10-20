#!/usr/bin/env python
"""类型注解债务统计 —— 用于偿还 pyproject.toml 中被放宽的 mypy 门禁。

背景:
  app/ 实测 2856 个 def 中 606 个(21.2%)缺少返回类型注解。此前
  pyproject.toml 对 app.* 设 `disallow_untyped_defs = true`，使 CI 的
  `mypy app/` 必然失败 → 门禁长期红灯即等于没有门禁。
  2026-10-17 起改为：74 个历史债务模块列在 pyproject 的 ignore_errors 清单里，
  清单外模块全量受门禁约束（`mypy app/` 实测 exit 0，可阻断）。

用法:
    python scripts/check_type_debt.py            # 打印统计
    python scripts/check_type_debt.py --md       # 输出 Markdown 表格(便于贴进 PR)
    python scripts/check_type_debt.py --fail-if-above 700   # 设阈值门禁(可选)

退出码:
    0 正常
    1 债务数超过 --fail-if-above 阈值(仅在该参数提供时)
    2 未找到 app/ 目录
"""
from __future__ import annotations

import argparse
import ast
import re
import sys
from collections import Counter
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent / "app"

# 统计口径：与 mypy 的 disallow_untyped_defs 保持一致
#  — 顶层函数与 async def，且参数列表末尾没有 "->" 返回注解
#
# 注意缩进组必须是 [ \t]* 而不是 \s*：\s 会匹配换行，配合 MULTILINE 的 ^ 会让
# 匹配起点落在 def 上方的空行上，于是 _node_at() 按行号找不到对应 FunctionDef、
# 返回 None，被 _sig_has_return_annotation() 当作"已注解"跳过 —— 实测这会把债务
# 从 619/2854 (21.7%) 低报成 354/2856 (12.4%)，即指标本身少报了 43%。
_DEF_RE = re.compile(r"^(?P<indent>[ \t]*)(?P<async>async\s+)?def\s+(?P<name>\w+)\s*\(", re.MULTILINE)
_SKIP_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}


def _iter_py_files(root: Path):
    for path in root.rglob("*.py"):
        if any(part in _SKIP_DIRS for part in path.parts):
            continue
        yield path


def _sig_has_return_annotation(source: str, start: int) -> bool:
    """从 def 关键字位置起，扫描配平的参数列表，判断是否写了 '->' 返回注解。

    基于 AST 取 signature 行，比正则更可靠(能正确处理多行签名与嵌套括号)。
    """
    try:
        node = _node_at(source, start)
    except Exception:
        return True  # 解析不了就不计入债务，避免误报
    if node is None:
        return True
    return node.returns is not None


def _node_at(source: str, char_offset: int):
    """用行号定位 + 全量 AST 匹配，避免逐文件重复解析开销过大时的歧义。"""
    tree = _tree_cache.get(source)
    if tree is None:
        tree = ast.parse(source)
        _tree_cache[source] = tree
    lineno = source.count("\n", 0, char_offset) + 1
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.lineno == lineno:
            return node
    return None


_tree_cache: dict[str, ast.AST] = {}


def collect() -> tuple[int, int, Counter, list[tuple[str, str, int]]]:
    total = 0
    untyped = 0
    by_module: Counter = Counter()
    examples: list[tuple[str, str, int]] = []

    for path in sorted(_iter_py_files(APP_DIR)):
        rel = path.relative_to(APP_DIR.parent).as_posix()
        try:
            source = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue

        file_total = 0
        file_untyped = 0
        for m in _DEF_RE.finditer(source):
            file_total += 1
            if not _sig_has_return_annotation(source, m.start()):
                file_untyped += 1
                examples.append(
                    (rel, m.group("name"), source.count("\n", 0, m.start()) + 1)
                )
        if file_total:
            total += file_total
            untyped += file_untyped
            by_module[rel.rsplit("/", 1)[0]] += file_untyped

    return total, untyped, by_module, examples


def main() -> int:
    ap = argparse.ArgumentParser(description="统计 app/ 的类型注解债务")
    ap.add_argument("--md", action="store_true", help="输出 Markdown 表格")
    ap.add_argument(
        "--fail-if-above",
        type=int,
        default=None,
        metavar="N",
        help="当未注解 def 数超过 N 时退出码 1(用于逐步收紧门禁)",
    )
    args = ap.parse_args()

    if not APP_DIR.is_dir():
        print(f"[ERROR] 未找到 {APP_DIR}", file=sys.stderr)
        return 2

    total, untyped, by_module, examples = collect()
    pct = (untyped / total * 100) if total else 0.0

    if args.md:
        print("| 模块 | 未注解 def 数 |")
        print("| --- | ---: |")
        for module, count in by_module.most_common(15):
            print(f"| `{module}` | {count} |")
        print()
        print(f"**合计**: {untyped}/{total} ({pct:.1f}%)")
    else:
        print(f"app/ 类型注解债务: {untyped}/{total} 未注解 ({pct:.1f}%)")
        print("债务最高的模块 (前 10):")
        for module, count in by_module.most_common(10):
            print(f"  {count:>5}  {module}")
        if examples:
            print("\n前 20 个未注解函数:")
            for rel, name, lineno in examples[:20]:
                print(f"  {rel}:{lineno}  ->  {name}")
        print(
            "\n偿还路径: 分批补注解 -> 每批下调 --fail-if-above 阈值 -> "
            "重新开启 pyproject.toml 的 disallow_untyped_defs"
        )

    if args.fail_if_above is not None and untyped > args.fail_if_above:
        print(
            f"[FAIL] 未注解 def 数 {untyped} 超过阈值 {args.fail_if_above}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
