#!/usr/bin/env python3
"""
Fix silent exception swallowing - v3 (iterative per-block).
Processes one except block at a time per file, re-parses after each modification.
"""

import ast
import os
import sys
import re
from collections import defaultdict
from typing import List, Optional, Tuple

APP_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")


def has_logger_call(body: List) -> bool:
    for stmt in body:
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            func = stmt.value.func
            if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
                if func.value.id == "logger" and func.attr in (
                    "warning", "error", "info", "debug", "exception", "critical",
                ):
                    return True
    return False


def detect_silent_pattern(body: List) -> Optional[str]:
    if len(body) != 1:
        return None
    stmt = body[0]
    if isinstance(stmt, ast.Pass):
        return "pass"
    if isinstance(stmt, ast.Continue):
        return "continue"
    if isinstance(stmt, ast.Return):
        val = stmt.value
        if val is None:
            return "return_none"
        if isinstance(val, ast.Dict) and len(val.keys) == 0:
            return "return_empty_dict"
        if isinstance(val, ast.List) and len(val.elts) == 0:
            return "return_empty_list"
        if isinstance(val, ast.Constant):
            if val.value == "":
                return "return_empty_str"
            if val.value is False:
                return "return_false"
    return None


def get_exception_name(handler: ast.ExceptHandler) -> str:
    if handler.type is None:
        return "Exception"
    if isinstance(handler.type, ast.Name):
        return handler.type.id
    if isinstance(handler.type, ast.Tuple):
        names = []
        for elt in handler.type.elts:
            if isinstance(elt, ast.Name):
                names.append(elt.id)
        return ", ".join(names) if names else "Exception"
    return "Exception"


def find_first_silent_except(source: str) -> Optional[dict]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    result = None
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            if has_logger_call(node.body):
                continue
            pattern = detect_silent_pattern(node.body)
            if pattern:
                if result is None or node.lineno < result["lineno"]:
                    result = {
                        "lineno": node.lineno,
                        "pattern": pattern,
                        "exc_name": get_exception_name(node),
                        "has_as_name": node.name is not None,
                        "body_lineno": node.body[0].lineno,
                        "body_col_offset": node.body[0].col_offset,
                    }
    return result


def check_logger_in_source(source: str) -> Tuple[bool, bool, str]:
    has_import = False
    has_getlogger = False
    logger_name = "logger"
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False, False, "logger"
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "logging":
                    has_import = True
        elif isinstance(node, ast.ImportFrom):
            if node.module and "logging" in node.module:
                has_import = True
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and isinstance(node.value, ast.Call):
                    func = node.value.func
                    if (isinstance(func, ast.Attribute) and func.attr == "getLogger"
                            and isinstance(func.value, ast.Name) and func.value.id == "logging"):
                        has_getlogger = True
                        logger_name = target.id
                    elif isinstance(func, ast.Name) and func.id == "getLogger":
                        has_getlogger = True
                        logger_name = target.id
    return has_import, has_getlogger, logger_name


def find_import_insert_pos(source: str) -> int:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return 0
    last_import_end = 0
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            end = getattr(node, 'end_lineno', node.lineno)
            if end > last_import_end:
                last_import_end = end
    return last_import_end


def count_silent_in_file(fpath: str) -> List[dict]:
    try:
        with open(fpath, "r", encoding="utf-8", errors="ignore") as fp:
            src = fp.read()
        tree = ast.parse(src)
    except Exception:
        return []
    findings = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            if has_logger_call(node.body):
                continue
            pattern = detect_silent_pattern(node.body)
            if pattern:
                findings.append({"pattern": pattern})
    return findings


def fix_file(fpath: str, dry_run: bool = False) -> Tuple[int, dict, bool]:
    with open(fpath, "r", encoding="utf-8", errors="ignore") as fp:
        source = fp.read()

    try:
        ast.parse(source)
    except SyntaxError:
        return 0, {}, True

    module_rel = os.path.relpath(fpath, APP_DIR).replace("\\", "/").replace("/", ".").replace(".py", "")

    total_fixed = 0
    pattern_counts = defaultdict(int)

    if dry_run:
        findings = count_silent_in_file(fpath)
        for f in findings:
            pattern_counts[f["pattern"]] += 1
        return len(findings), dict(pattern_counts), True

    max_iterations = 50
    iteration = 0

    while iteration < max_iterations:
        iteration += 1

        with open(fpath, "r", encoding="utf-8", errors="ignore") as fp:
            source = fp.read()

        finding = find_first_silent_except(source)
        if finding is None:
            break

        has_import, has_getlogger, logger_name = check_logger_in_source(source)

        lines = source.splitlines(True)
        orig_source = source

        except_lineno = finding["lineno"]
        body_lineno = finding["body_lineno"]
        body_col = finding["body_col_offset"]
        pattern = finding["pattern"]
        exc_name = finding["exc_name"]

        indent = " " * body_col

        if pattern == "pass":
            log_text = f'{indent}{logger_name}.warning(f"[{module_rel}] Unhandled {exc_name}: {{exc}}", exc_info=True)\n'
        else:
            log_text = f'{indent}{logger_name}.warning(f"[{module_rel}] Silent {exc_name}: {{exc}}", exc_info=True)\n'

        except_idx = except_lineno - 1
        except_line = lines[except_idx]

        if not finding["has_as_name"]:
            if re.search(r'except\s*:', except_line):
                new_except = re.sub(r'except\s*:', 'except Exception as exc:', except_line)
            elif re.search(r'except\s+\S.*:', except_line):
                new_except = re.sub(r'(except\s+\S.*?)\s*:', r'\1 as exc:', except_line)
            else:
                new_except = except_line
            lines[except_idx] = new_except

        insert_idx = body_lineno - 1
        lines.insert(insert_idx, log_text)

        needs_import = not has_import or not has_getlogger
        if needs_import:
            insert_pos = find_import_insert_pos(source)
            to_insert = []
            if not has_import:
                to_insert.append("import logging\n")
            if not has_getlogger:
                to_insert.append(f"{logger_name} = logging.getLogger(__name__)\n")
            if to_insert:
                to_insert.append("\n")
            for j, line_text in enumerate(to_insert):
                lines.insert(insert_pos + j, line_text)

        new_source = "".join(lines)
        try:
            ast.parse(new_source)
        except SyntaxError:
            with open(fpath, "w", encoding="utf-8") as fp:
                fp.write(orig_source)
            if total_fixed > 0:
                return total_fixed, dict(pattern_counts), True
            return 1, {}, False

        with open(fpath, "w", encoding="utf-8") as fp:
            fp.write(new_source)

        total_fixed += 1
        pattern_counts[pattern] += 1

    if total_fixed == 0:
        return 0, {}, True
    return total_fixed, dict(pattern_counts), True


def main():
    dry_run = "--dry-run" in sys.argv

    py_files = []
    for root, dirs, files in os.walk(APP_DIR):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for f in files:
            if f.endswith(".py"):
                py_files.append(os.path.join(root, f))

    print(f"Scanning {len(py_files)} Python files under app/...")

    total_before = defaultdict(int)
    per_module = defaultdict(lambda: defaultdict(int))
    for fpath in sorted(py_files):
        findings = count_silent_in_file(fpath)
        for f in findings:
            total_before[f["pattern"]] += 1
            module = os.path.relpath(fpath, APP_DIR).split(os.sep)[0] if os.sep in os.path.relpath(fpath, APP_DIR) else "root"
            per_module[module][f["pattern"]] += 1

    total_silent = sum(total_before.values())
    print(f"\n--- Phase 1: Scan Results ---")
    print(f"Total silent exception blocks: {total_silent}")
    for pattern, count in sorted(total_before.items(), key=lambda x: -x[1]):
        print(f"  {pattern}: {count}")

    print(f"\nPer-module breakdown (top 20):")
    module_totals = sorted([(m, sum(c.values())) for m, c in per_module.items()], key=lambda x: -x[1])
    for m, t in module_totals[:20]:
        details = ", ".join(f"{k}={v}" for k, v in sorted(per_module[m].items(), key=lambda x: -x[1]))
        print(f"  {m}: {t} ({details})")

    if total_silent == 0:
        print("\nNo silent exceptions found. Nothing to fix.")
        return

    print(f"\n--- Phase 3: Applying Fixes ---")
    total_fixed = 0
    files_modified = 0
    syntax_failures = []

    for fpath in sorted(py_files):
        count, patterns, ok = fix_file(fpath, dry_run=dry_run)
        if count > 0:
            total_fixed += count
            files_modified += 1
            rel = os.path.relpath(fpath, APP_DIR)
            details = ", ".join(f"{k}={v}" for k, v in sorted(patterns.items()))
            status = "OK" if ok else "PARTIAL" if patterns else "REVERTED"
            print(f"  [{status}] {rel}: {count} ({details})")
            if not ok and not patterns:
                syntax_failures.append(fpath)

    print(f"\n--- Phase 4: Verification ---")
    after_counts = defaultdict(int)
    for fpath in sorted(py_files):
        findings = count_silent_in_file(fpath)
        for f in findings:
            after_counts[f["pattern"]] += 1
    after_total = sum(after_counts.values())

    print(f"Before: {total_silent} silent exception blocks")
    print(f"After:  {after_total} silent exception blocks")
    print(f"Fixed:  {total_silent - after_total} blocks")
    print(f"Files modified: {files_modified}")

    if after_total > 0:
        print(f"\nRemaining silent blocks by pattern:")
        for pattern, count in sorted(after_counts.items(), key=lambda x: -x[1]):
            print(f"  {pattern}: {count}")

    if syntax_failures:
        print(f"\n{len(syntax_failures)} files fully reverted due to syntax issues")

    syntax_errors = 0
    for fpath in sorted(py_files):
        try:
            with open(fpath, "r", encoding="utf-8", errors="ignore") as fp:
                ast.parse(fp.read())
        except SyntaxError:
            syntax_errors += 1
    print(f"\nSyntax check: {len(py_files) - syntax_errors}/{len(py_files)} files OK")


if __name__ == "__main__":
    main()
