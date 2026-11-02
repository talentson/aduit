# -*- coding: utf-8 -*-
"""docx 回读与 md diff：手改 docx 的保护通道（规格 §4"手改 docx 的保护"）。

docx 是产出物不是事实源。使用者可能在 Word 里直接改了一份 docx，
`render_docx.py` 遇到"docx 比 md 新"会拒绝覆盖（退出码 5），本脚本负责把改动
读回来并与 md 比对，差异列给使用者逐条确认后才合回 md。

CLI（计划"脚本 CLI 契约（权威）"）：
    python scripts/read_docx.py --docx DOCX_PATH [--root R]
    python scripts/read_docx.py --docx DOCX_PATH --md MD_PATH [--root R]
退出码：0 成功（有差异也是 0——差异是本脚本的正常产物，不是错误）/
3 业务根目录缺失 / 4 输入有误（路径缺失、文件不可读）。
stdout 只打印 ASCII（本机控制台代码页 GBK），中文明细写入 `_系统\\日志\\`。
"""
from __future__ import annotations

import argparse
import difflib
import re
import sys
import zipfile
from datetime import datetime
from pathlib import Path

from auditengine import lib as lib
from auditengine import render as rd

try:
    import docx as dd
    from docx.oxml.ns import qn
    from docx.opc.exceptions import PackageNotFoundError
    from docx.table import Table
    from docx.text.paragraph import Paragraph
except ImportError:  # pragma: no cover - 本机已装 python-docx 1.2.0
    dd = None

DIFF_STATUSES = ("only_in_docx", "only_in_md", "changed")

_WS_RE = re.compile(r"\s+")
_HEADING_PREFIX_RE = re.compile(r"^#{1,6}\s*")
_BULLET_PREFIX_RE = re.compile(r"^[-*+]\s+")
_QUOTE_PREFIX_RE = re.compile(r"^>\s?")


class ReadInputError(Exception):
    """docx/md 路径不存在或文件读不出（退出码 4）。"""


def _ascii(text) -> str:
    return str(text).encode("ascii", "backslashreplace").decode("ascii")


def _open(path, what: str):
    p = Path(path)
    if not p.is_file():
        raise ReadInputError(f"{what} 不存在：{p}")
    return p


# ------------------------------------------------------------------ 抽取
def extract_labeled(docx_path) -> list[tuple[str, str]]:
    """(定位标签, 文本) 按真实文档顺序：段落与表格按 body 里出现的先后穿插。

    先遍历完段落再遍历表格会把"问题段"和"问题表"的顺序打乱，diff 就定位不准了。
    """
    path = _open(docx_path, "docx")
    if dd is None:  # pragma: no cover
        raise ReadInputError("python-docx 未安装，无法读取 docx")
    try:
        doc = dd.Document(str(path))
    except (PackageNotFoundError, zipfile.BadZipFile, KeyError, ValueError) as exc:
        raise ReadInputError(f"docx 无法解析（不是 Word 文档或已损坏）：{path}：{exc}")
    items: list[tuple[str, str]] = []
    para_no = table_no = 0
    body = doc.element.body
    for child in body.iterchildren():
        if child.tag == qn("w:p"):
            para_no += 1
            items.append((f"第{para_no}段", Paragraph(child, doc).text))
        elif child.tag == qn("w:tbl"):
            table_no += 1
            table = Table(child, doc)
            for r, row in enumerate(table.rows, start=1):
                items.append((f"表{table_no}第{r}行",
                              rd.format_row([c.text for c in row.cells])))
    return items


def extract(docx_path) -> list[str]:
    """按文档顺序输出段落文本与表格行（表格行形如 `| a | b |`）。"""
    return [text for _, text in extract_labeled(docx_path)]


# ------------------------------------------------------------------ 规范化与 diff
def normalize(line: str) -> str:
    """比较用规范化：去首尾空白、去 md 的 #/-/> 前缀、折叠行内空白。"""
    s = (line or "").strip()
    s = _HEADING_PREFIX_RE.sub("", s)
    s = _QUOTE_PREFIX_RE.sub("", s)
    s = _BULLET_PREFIX_RE.sub("", s)
    return _WS_RE.sub(" ", s).strip()


def _md_items(md_path) -> list[tuple[str, str]]:
    """md 侧渲染后应有的文本行 + 行号定位；与 render_docx 走同一条解析路径。"""
    text = _read_md_text(md_path)
    return [(f"md第{ln}行" if ln else "md行号未知", line)
            for line, ln in rd.block_items(rd.md_to_blocks(text))
            if line.strip()]


def _read_md_text(md_path) -> str:
    path = _open(md_path, "md")
    return path.read_text(encoding="utf-8", errors="replace")


def _doc_items(docx_path, md_path) -> list[tuple[str, str]]:
    """docx 侧行，去掉空段与渲染器注入的固定内容（兜底标注、落款）。

    豁免有原则：只有与 render_docx 注入串**逐字相等**的行才跳过。用户在 Word 里
    改了落款或标注，改后的串不再相等，照样会被 diff 报出来。
    """
    md_text = _read_md_text(md_path)
    chrome = rd.chrome_texts(rd.parse_meta(md_text), md_text)
    return [(label, text) for label, text in extract_labeled(docx_path)
            if text.strip() and text.strip() not in chrome]


def _diff_sequences(docs, mds) -> list[tuple[str, str, str]]:
    a = [normalize(t) for _, t in docs]
    b = [normalize(t) for _, t in mds]
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
    out: list[tuple[str, str, str]] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if tag == "delete":
            out.extend(("only_in_docx", docs[i][0], docs[i][1]) for i in range(i1, i2))
            continue
        if tag == "insert":
            out.extend(("only_in_md", mds[j][0], mds[j][1]) for j in range(j1, j2))
            continue
        paired = min(i2 - i1, j2 - j1)
        for k in range(paired):
            i, j = i1 + k, j1 + k
            out.append(("changed", f"{docs[i][0]} ↔ {mds[j][0]}", docs[i][1]))
        for i in range(i1 + paired, i2):
            out.append(("only_in_docx", docs[i][0], docs[i][1]))
        for j in range(j1 + paired, j2):
            out.append(("only_in_md", mds[j][0], mds[j][1]))
    return out


def diff_with_md(docx_path, md_path) -> list[tuple[str, str, str]]:
    """返回 (状态, 段落定位, 文本) 三态列表，状态 ∈ DIFF_STATUSES。

    语义以"docx 相对 md 多了什么/少了什么/改了什么"为准：
      only_in_docx —— docx 有、md 没有（Word 里新增，或改写后留下的新句）
      only_in_md   —— md 有、docx 没有（Word 里被删掉的那段）
      changed      —— 同位置两边文本不同（Word 里就地改了措辞）
    文本取 docx 侧的现文（要合回 md 的内容）；only_in_md 取 md 侧文本。
    """
    return _diff_sequences(_doc_items(docx_path, md_path), _md_items(md_path))


def diff_counts(diff) -> dict:
    counts = {s: 0 for s in DIFF_STATUSES}
    for status, _, _ in diff:
        if status in counts:
            counts[status] += 1
        else:  # 状态值域被改动也不静默吞掉
            counts.setdefault(status, 0)
            counts[status] += 1
    return counts


# ------------------------------------------------------------------ 报告落盘
def _log_dir(root: Path) -> Path:
    d = root / "_系统" / "日志"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _write_report(root: Path, kind: str, lines: list[str]) -> Path:
    d = _log_dir(root)
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    path = d / f"docx_{kind}_{stamp}.md"
    seq = 0
    while path.exists():          # 同一秒内跑两次不能互相覆盖
        seq += 1
        path = d / f"docx_{kind}_{stamp}-{seq}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _md_cell(text) -> str:
    """报告是 markdown 表格，正文里的 | （表格行本身就是 `| a | b |`）必须转义，
    否则一行的列数会被内容改动，明细读起来就是错的。"""
    return (text or "").replace("|", "\\|")


def _extract_report_lines(docx_path, items) -> list[str]:
    lines = [f"# docx 抽取 {Path(docx_path).name}", "",
             f"- 抽取时间：{datetime.now():%Y-%m-%d %H:%M:%S}",
             f"- 共 {len(items)} 行（按文档真实顺序，段落与表格穿插）", "",
             "| 定位 | 文本 |", "|---|---|"]
    for label, text in items:
        lines.append(f"| {label} | {_md_cell(text) or '（空行）'} |")
    lines.append("")
    lines.append("> 本文件由 read_docx.py 生成，仅供人工确认差异，不是事实源。")
    return lines


def _diff_report_lines(docx_path, md_path, diff, docs, mds) -> list[str]:
    c = diff_counts(diff)
    lines = [f"# docx 与 md 差异（{Path(docx_path).name} ↔ {Path(md_path).name}）", "",
             f"- 生成时间：{datetime.now():%Y-%m-%d %H:%M:%S}",
             f"- changed={c['changed']} only_in_docx={c['only_in_docx']} "
             f"only_in_md={c['only_in_md']}",
             "",
             "> docx 比 md 新时 render_docx.py 拒绝覆盖；下表逐条交使用者确认，"
             "确认合回的改 md，判定为 Word 误改的保持原样。",
             "",
             "| 状态 | 定位 | 文本 |", "|---|---|---|"]
    if not diff:
        lines.append("| — | — | 两侧内容一致 |")
    for status, loc, text in diff:
        lines.append(f"| {status} | {loc} | {_md_cell(text)} |")
    lines += ["", "## docx 现文（已去空段与兜底标注/落款）", ""]
    lines += [f"- {label}：{text}" for label, text in docs] or ["（无）"]
    lines += ["", "## md 渲染后应有文本", ""]
    lines += [f"- {label}：{text}" for label, text in mds] or ["（无）"]
    lines += ["", "> 涉密字段：本文件可能含问题事实全文，只留在 `_系统\\日志\\`，不外传。"]
    return lines


# ------------------------------------------------------------------ CLI
def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="read_docx.py", description="extract docx text and diff against markdown")
    parser.add_argument("--docx", dest="docx_opt", default=None, metavar="DOCX_PATH",
                        help="docx to read back")
    parser.add_argument("docx_pos", nargs="?", default=None,
                        help=argparse.SUPPRESS)
    parser.add_argument("--md", default=None, metavar="MD_PATH",
                        help="markdown source to diff against")
    parser.add_argument("--root", default=None, help="business root, default D:\\...")
    args = parser.parse_args(argv)

    root = None
    try:
        root = lib.resolve_root(args.root)
    except lib.RootMissing as exc:
        print("error root missing; mount the business drive first", file=sys.stderr)
        print(_ascii(exc), file=sys.stderr)
        return 3

    docx_arg = args.docx_opt or args.docx_pos
    if args.docx_opt and args.docx_pos and args.docx_opt != args.docx_pos:
        print("error input; --docx and the positional path disagree", file=sys.stderr)
        return 4
    if not docx_arg:
        print("error input; docx path required (use --docx PATH)", file=sys.stderr)
        return 4

    try:
        if args.md:
            docs = _doc_items(docx_arg, args.md)
            mds = _md_items(args.md)
            diff = _diff_sequences(docs, mds)
            report = _write_report(root, "diff",
                                   _diff_report_lines(docx_arg, args.md, diff, docs, mds))
            c = diff_counts(diff)
            print(f"diff changed={c['changed']} only_docx={c['only_in_docx']} "
                  f"only_md={c['only_in_md']}")
            print(f"report {report.name}")
            lib.log(root, f"read_docx diff {Path(docx_arg).name} vs {Path(args.md).name} "
                          f"changed={c['changed']} only_docx={c['only_in_docx']} "
                          f"only_md={c['only_in_md']}")
        else:
            items = extract_labeled(docx_arg)
            report = _write_report(root, "extract",
                                   _extract_report_lines(docx_arg, items))
            print(f"extracted {len(items)} lines")
            print(f"report {report.name}")
            lib.log(root, f"read_docx 抽取 {Path(docx_arg).name} 共 {len(items)} 行")
    except ReadInputError as exc:
        print("error input", file=sys.stderr)
        print(_ascii(exc), file=sys.stderr)
        lib.log(root, f"read_docx 输入有误：{exc}")
        return 4
    except (OSError, ValueError) as exc:
        print("error io", file=sys.stderr)
        print(_ascii(exc), file=sys.stderr)
        lib.log(root, f"read_docx 失败：{exc}")
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())
