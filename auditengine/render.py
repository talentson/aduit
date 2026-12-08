# -*- coding: utf-8 -*-
"""md -> docx 渲染：机关模板优先，缺模板用内置兜底版式并显式标注。

三层链路里 docx 是产出物、md 是编辑面（规格 §4）。因此本脚本：
- 只从 md 取内容，样式基准取 `_系统\\模板\\<文书类型>.docx`（精确同名，不做前缀/模糊匹配）；
- 模板缺失时用 `_系统\\内置兜底版式.md` 的参数排版，并在正文首部插入"版式：内置兜底"标注；
- 目标 docx 比 md 新时拒绝执行（StaleTarget），因为那通常意味着用户在 Word 里手改过。

CLI（计划"脚本 CLI 契约（权威）"）：
    python scripts/render_docx.py MD_PATH [--root R] [--template DOCX_PATH]
退出码：0 成功 / 3 业务根目录缺失 / 4 输入有误 / 5 目标 docx 比 md 新（先跑 read_docx.py）。
stdout 只打印 ASCII（本机控制台代码页 GBK），含中文的说明写入 `_系统\\日志\\`。
渲染不联网、不调用 Word。
"""
from __future__ import annotations

import argparse
import copy
import os
import re
import sys
from pathlib import Path

from auditengine import lib as lib
from auditengine import bootstrap as bs

try:
    import docx as dd
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    from docx.shared import Cm, Inches, Mm, Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH
except ImportError:  # pragma: no cover - 本机已装 python-docx 1.2.0
    dd = None

TEMPLATE_DIR = "_系统/模板"
ORG_TEMPLATE = "机关模板"
BUILTIN_FALLBACK = "内置兜底"
FALLBACK_BANNER = "版式：内置兜底，待替换为机关模板"
DOC_TYPE_KEY = "文书类型"
SIGN_UNIT_KEY = "落款单位"
SIGN_DATE_KEY = "成文日期"

# 公文版头与版记要素（审计署附件2 实测顺序：红头 → 发文字号 → 标题 → 主送 → 正文 →
# 署名成文日期 → 抄送 → 印发）。模板只给样式与页面设置，这几行由字段生成：
# 缺字段就不印行，绝不代填机关名与日期。
ISSUER_KEY = "发文机关"
DOC_NO_KEY = "发文字号"
RECIPIENT_KEY = "主送单位"
CC_KEY = "抄送"
PRINT_DATE_KEY = "印发日期"
CHROME_KEYS = (ISSUER_KEY, DOC_NO_KEY, RECIPIENT_KEY, CC_KEY, PRINT_DATE_KEY)

# 汉字字号 -> 磅值。这是单位换算表，不是版式参数：用哪个字号一律由
# _系统\内置兜底版式.md 写什么决定，本文件不含默认字体/字号/页边距。
_SIZE_MAP = {"初号": 42.0, "小初": 36.0, "一号": 26.0, "小一": 24.0, "二号": 22.0,
             "小二": 18.0, "三号": 16.0, "小三": 15.0, "四号": 14.0, "小四": 12.0,
             "五号": 10.5, "小五": 9.0, "六号": 7.5, "小六": 6.5, "七号": 5.5, "八号": 5.0}

_ALIGN_WORDS = [("居中", WD_ALIGN_PARAGRAPH.CENTER if dd else None),
                ("居右", WD_ALIGN_PARAGRAPH.RIGHT if dd else None),
                ("右对齐", WD_ALIGN_PARAGRAPH.RIGHT if dd else None),
                ("居左", WD_ALIGN_PARAGRAPH.LEFT if dd else None),
                ("左对齐", WD_ALIGN_PARAGRAPH.LEFT if dd else None)]

_HEADING_RE = re.compile(r"^(#{1,6})\s*(.*)$")
_BULLET_RE = re.compile(r"^[-*+]\s+(.*)$")
_QUOTE_RE = re.compile(r"^>\s?(.*)$")
_TABLE_SEP_RE = re.compile(r"^\|?[\s:|-]*-{2,}[\s:|-]*\|?$")
_HR_RE = re.compile(r"^(-{3,}|\*{3,}|_{3,})$")
_FONT_SEG_RE = re.compile(r"[，,、;；/]")
_SIZE_TOKEN_RE = re.compile(r"^([0-9]+(?:\.[0-9]+)?)\s*(pt|磅)$", re.IGNORECASE)
_MARGIN_RE = re.compile(r"([上下左右])\s*([0-9]+(?:\.[0-9]+)?)\s*(cm|mm|in|inch|厘米|毫米|英寸|pt|磅)?")
_LB_SPACE_PT_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*(?:磅|pt)", re.IGNORECASE)
_LB_SPACE_MULT_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*倍")
_DATE_RE = re.compile(r"^(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})日?$")


class StaleTarget(Exception):
    """目标 docx 比 md 新：可能是用户在 Word 里手改过，拒绝覆盖。"""


class RenderInputError(Exception):
    """输入文件缺失、产物落在业务根目录之外等用户侧错误（退出码 4）。"""


class Block:
    """md 解析出的一个内容块。kind ∈ {heading, para, bullet, quote, table}。

    line / row_lines 记录块在 md 里的 1 基行号，供 read_docx.diff_with_md 给出
    "改哪一段就去 md 第几行"的定位——没有行号，diff 结果只能靠人肉数段落。
    """

    __slots__ = ("kind", "text", "level", "rows", "line", "row_lines")

    def __init__(self, kind: str, text: str = "", level: int = 1, rows=None,
                 line: int = 0, row_lines=None):
        self.kind = kind
        self.text = text
        self.level = level
        self.rows = rows if rows is not None else []
        self.line = line
        self.row_lines = row_lines if row_lines is not None else []

    @property
    def lines(self) -> list[str]:
        """该块渲染成 docx 后的文本行（表格按 extract 的 | a | b | 形式）。"""
        if self.kind == "table":
            return [format_row(r) for r in self.rows]
        return [self.text] if self.text.strip() else []

    def line_items(self) -> list[tuple[str, int]]:
        """(文本, md 行号) 对，行号缺失时为 0 表示"未知"而不是假装是第 1 行。"""
        if self.kind == "table":
            out = []
            for i, r in enumerate(self.rows):
                ln = self.row_lines[i] if i < len(self.row_lines) else 0
                out.append((format_row(r), ln))
            return out
        return [(self.text, self.line)] if self.text.strip() else []

    def __repr__(self):
        return f"Block({self.kind}, level={self.level}, line={self.line}, " \
               f"{self.text or self.rows!r})"


def format_row(cells) -> str:
    return "| " + " | ".join((c or "").strip() for c in cells) + " |"


def _ascii(text) -> str:
    return str(text).encode("ascii", "backslashreplace").decode("ascii")


def _say(line: str) -> None:
    """stdout 只允许 ASCII：非 ASCII 字符转义后输出，避免 GBK 代码页乱码。"""
    print(_ascii(line))


def _log(root: Path, line: str) -> None:
    try:
        lib.log(root, line)
    except OSError:
        pass


# ------------------------------------------------------------------ md 解析
def parse_meta(text: str) -> dict:
    """md 顶部两行 --- 之间的 `键: 值`；与 check_project._read_md 同一口径。"""
    lines = text.splitlines()
    meta: dict[str, str] = {}
    if lines and lines[0].strip() == "---":
        for i, ln in enumerate(lines[1:], start=1):
            if ln.strip() == "---":
                for m in lines[1:i]:
                    for sep in (":", "："):
                        if sep in m:
                            k, v = m.split(sep, 1)
                            meta[k.strip()] = v.strip()
                            break
                break
    return meta


def _meta_span(lines: list[str]) -> int:
    """元数据块占用的行数（渲染时整块跳过，不落到正文）。

    没找到闭合的 `---` 时返回 0：按"这份 md 没有元数据"处理。
    另一种写法（把找不到闭合当成"整份都是元数据"）会让使用者漏写一行 `---`
    就得到一份空白文书——静默丢内容比多渲染几行危险得多，也和
    check_project._read_md 的口径不一致（那两个解析器读的是同一份元数据契约）。
    """
    if not lines or lines[0].strip() != "---":
        return 0
    for i, ln in enumerate(lines[1:], start=1):
        if ln.strip() == "---":
            return i + 1
    return 0


def _split_table_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def _is_table_line(line: str) -> bool:
    return line.strip().startswith("|")


def md_to_blocks(text: str) -> list[Block]:
    """支持 #/##/### 标题、- 列表、| 表格、> 引用、普通段落；跳过元数据块。

    一段一行，不做 Markdown 的续行合并：docx 侧一段就是一段，保持 1:1 映射，
    read_docx.diff_with_md 才能把改动精确定位到某一段（规格 §8 第 3 项）。
    """
    lines = text.splitlines()
    blocks: list[Block] = []
    i = _meta_span(lines)
    n = len(lines)
    while i < n:
        stripped = lines[i].strip()
        if not stripped:
            i += 1
            continue
        if _HR_RE.match(stripped):
            i += 1
            continue
        m = _HEADING_RE.match(stripped)
        if m:
            blocks.append(Block("heading", text=m.group(2).strip(),
                                 level=len(m.group(1)), line=i + 1))
            i += 1
            continue
        if _is_table_line(stripped):
            rows: list[list[str]] = []
            row_lines: list[int] = []
            while i < n and _is_table_line(lines[i]):
                cells = _split_table_row(lines[i])
                if not _TABLE_SEP_RE.match(lines[i].strip()) and not all(
                        re.fullmatch(r":?-{2,}:?", c or "") for c in cells):
                    rows.append(cells)
                    row_lines.append(i + 1)
                i += 1
            if rows:
                blocks.append(Block("table", rows=rows, line=row_lines[0],
                                    row_lines=row_lines))
            continue
        m = _BULLET_RE.match(stripped)
        if m:
            blocks.append(Block("bullet", text=m.group(1).strip(), line=i + 1))
            i += 1
            continue
        m = _QUOTE_RE.match(stripped)
        if m:
            blocks.append(Block("quote", text=m.group(1).strip(), line=i + 1))
            i += 1
            continue
        blocks.append(Block("para", text=stripped, line=i + 1))
        i += 1
    return blocks


def block_items(blocks) -> list[tuple[str, int]]:
    """块序列 -> (文本, md 行号)；行号让 diff 能说"改 md 第几行"。"""
    out: list[tuple[str, int]] = []
    for b in blocks:
        out.extend(b.line_items())
    return out


# ------------------------------------------------------------------ 模板选择
def pick_template(root, doc_type: str):
    """精确匹配 `_系统\\模板\\<文书类型>.docx`，返回 (路径|None, 来源标注)。

    只做整名相等，不做前缀/模糊匹配：否则 `审计报告.docx` 会被套到
    "审计报告征求意见稿" 上——用错模板比没有模板更难发现（计划"模板文件名匹配规则"）。
    """
    root = lib.resolve_root(str(root) if root else None)
    key = (doc_type or "").strip()
    if not key or Path(key).name != key or "/" in key or "\\" in key:
        # 空值或带路径分隔的文书类型不可能是模板整名，直接兜底（不越出模板目录）
        return None, BUILTIN_FALLBACK
    cand = root / TEMPLATE_DIR / f"{key}.docx"
    if cand.is_file():
        return cand, ORG_TEMPLATE
    return None, BUILTIN_FALLBACK


# ------------------------------------------------------------------ 版式参数
def _size_pt(token: str):
    token = token.strip()
    if token in _SIZE_MAP:
        return _SIZE_MAP[token]
    m = _SIZE_TOKEN_RE.match(token)
    return float(m.group(1)) if m else None


def _split_font_spec(value: str):
    """'仿宋_GB2312，三号' -> ('仿宋_GB2312', 16.0)。字号词表外的段一律当字体名。"""
    family = size = None
    for seg in _FONT_SEG_RE.split(value or ""):
        seg = seg.strip().strip("*").strip()
        if not seg:
            continue
        pt = _size_pt(seg)
        if pt is not None:
            size = pt
        elif family is None:
            family = seg
    return family, size


def _length(num: float, unit):
    unit = (unit or "cm").lower()
    if unit in ("cm", "厘米"):
        return Cm(num)
    if unit in ("mm", "毫米"):
        return Mm(num)
    if unit in ("in", "inch", "英寸"):
        return Inches(num)
    if unit in ("pt", "磅"):
        return Pt(num)
    return Cm(num)


def _parse_margins(value: str) -> dict:
    out = {}
    for m in _MARGIN_RE.finditer(value or ""):
        out[m.group(1)] = _length(float(m.group(2)), m.group(3))
    return out


def _parse_line_spacing(value: str):
    m = _LB_SPACE_PT_RE.search(value or "")
    if m:
        return Pt(float(m.group(1)))
    m = _LB_SPACE_MULT_RE.search(value or "")
    if m:
        return float(m.group(1))
    return None


def _parse_alignment(value: str):
    for word, enum in _ALIGN_WORDS:
        if enum is not None and word in (value or ""):
            return enum
    return None


def load_format_params(root) -> dict:
    """版式参数唯一来源是 _系统\\内置兜底版式.md；本函数不补任何默认值。

    文件缺失或标签对不上时返回空参数集，渲染照旧进行（内容优先），
    并由调用方打印 fallback format missing 提示用户补文件。
    """
    root = Path(root)
    path = root / "_系统" / bs.FALLBACK_FORMAT_NAME
    params = {"source": path, "raw": {}, "body_font": None, "body_size": None,
              "heading_font": None, "heading_size": None, "margins": {},
              "line_spacing": None, "page_number": "", "signature": "",
              "signature_align": None}
    if not path.is_file():
        return params
    kv: dict[str, str] = {}
    for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = ln.strip().lstrip("-*●○ ").strip()
        for sep in ("：", ":"):
            if sep in s:
                k, v = s.split(sep, 1)
                kv[k.strip().strip("*").strip()] = v.strip()
                break
    params["raw"] = kv
    family, size = _split_font_spec(kv.get("正文", ""))
    params["body_font"], params["body_size"] = family, size
    h_family, h_size = _split_font_spec(kv.get("标题", ""))
    params["heading_font"] = h_family
    params["heading_size"] = h_size
    params["margins"] = _parse_margins(kv.get("页边距", ""))
    params["line_spacing"] = _parse_line_spacing(kv.get("行距", ""))
    params["page_number"] = kv.get("页码", "")
    params["signature"] = kv.get("落款", "")
    params["signature_align"] = _parse_alignment(kv.get("落款", ""))
    # 局标准里还有四项是本地规范特有，此前不解析即等于"假导入"：
    # 段落标题（黑体三号）区别于文书标题（小标宋二号）；说明文字四号灰；
    # 保密标识红字小四页脚；正文首行缩进 2 字符。
    p_family, p_size = _split_font_spec(kv.get("段落标题", ""))
    params["para_heading_font"], params["para_heading_size"] = p_family, p_size
    n_family, n_size = _split_font_spec(kv.get("说明文字", ""))
    params["note_font"], params["note_size"] = n_family, n_size
    params["note_color"] = _parse_color(kv.get("说明文字", ""))
    s_family, s_size = _split_font_spec(kv.get("保密标识", ""))
    params["secret_font"], params["secret_size"] = s_family, s_size
    params["secret_color"] = _parse_color(kv.get("保密标识", ""))
    params["secret_text"] = _parse_quoted(kv.get("保密标识", ""))
    params["secret_align"] = _parse_alignment(kv.get("保密标识", ""))
    params["first_indent"] = _parse_indent(kv.get("首行缩进", ""))
    return params


_HEX_RE = re.compile(r"#([0-9A-Fa-f]{6})")
_QUOTED_CN_RE = re.compile(r"[【“\"]([^】”\"]+)[】”\"]")
_INDENT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*字符")


def _parse_color(value: str):
    m = _HEX_RE.search(value or "")
    return m.group(1).upper() if m else None


def _parse_quoted(value: str) -> str:
    m = _QUOTED_CN_RE.search(value or "")
    return m.group(1).strip() if m else ""


def _parse_indent(value: str):
    m = _INDENT_RE.search(value or "")
    return float(m.group(1)) if m else None


def format_params_present(params: dict) -> bool:
    return bool(params.get("raw"))


# ------------------------------------------------------------------ docx 构造
def _style_names(doc) -> set:
    try:
        return {s.name for s in doc.styles}
    except Exception:  # 模板样式表读取失败时按"无样式"处理，一律退回 Normal
        return set()


def _pick_style(doc, wanted: str, available: set) -> str:
    """样式名不存在时退回 Normal（计划 Task 6 Step 3）。"""
    return wanted if wanted in available else "Normal"


def _set_run_font(run, family, size=None):
    if family:
        run.font.name = family
        rpr = run._element.get_or_add_rPr()
        rfonts = rpr.get_or_add_rFonts()
        for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            rfonts.set(qn(attr), family)
        if size is not None:
            run.font.size = Pt(size)
    elif size is not None:
        run.font.size = Pt(size)


def _set_style_font(doc, style_name: str, family, size=None):
    try:
        style = doc.styles[style_name]
    except KeyError:
        return
    if family:
        style.font.name = family
        rpr = style.element.get_or_add_rPr()
        rfonts = rpr.get_or_add_rFonts()
        for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            rfonts.set(qn(attr), family)
    if size is not None:
        style.font.size = Pt(size)


def _apply_page_setup(doc, params: dict):
    margins = params.get("margins") or {}
    if not margins:
        return
    for section in doc.sections:
        if "上" in margins:
            section.top_margin = margins["上"]
        if "下" in margins:
            section.bottom_margin = margins["下"]
        if "左" in margins:
            section.left_margin = margins["左"]
        if "右" in margins:
            section.right_margin = margins["右"]


def _footer_page_para(para, params: dict) -> None:
    """把页码域写进指定段落。官方格式是"— n —"（单个 PAGE 域居中）；
    版式文件写"第X页/共X页"时才补 NUMPAGES 组成成对页码。"""
    spec = (params.get("page_number") or "").strip()
    if not spec or spec.startswith("无"):
        return
    para.alignment = _parse_alignment(spec) or WD_ALIGN_PARAGRAPH.CENTER
    wants_pair = ("共" in spec) or ("第" in spec)
    run = para.add_run("第" if wants_pair else "")
    _set_run_font(run, params.get("body_font"), params.get("body_size"))
    _add_field(para, "PAGE", params)
    mid = para.add_run("页/共" if wants_pair else "")
    _set_run_font(mid, params.get("body_font"), params.get("body_size"))
    if wants_pair:
        _add_field(para, "NUMPAGES", params)
        tail = para.add_run("页")
        _set_run_font(tail, params.get("body_font"), params.get("body_size"))


def _secret_token(params: dict) -> str:
    secret = (params.get("secret_text") or "").strip()
    return f"【{secret}】" if secret else ""


def _insert_secret_para(footer, params: dict, before=None) -> bool:
    """插入密级标识行；已有同串时不重复插。返回是否新插了行。"""
    token = _secret_token(params)
    if not token:
        return False
    if any(token in p.text for p in footer.paragraphs):
        return False
    para = footer.add_paragraph()
    if before is not None:
        before._p.addprevious(para._p)
    para.alignment = params.get("secret_align") or WD_ALIGN_PARAGRAPH.CENTER
    run = para.add_run(token)
    _set_run_font(run, params.get("secret_font") or params.get("body_font"),
                  params.get("secret_size") or 12.0)
    if params.get("secret_color"):
        _set_run_color(run, params["secret_color"])
    return True


def _footer_has_marks(footer) -> bool:
    """页脚已有文字或页码域就算"有内容"——官方模板的— n —正在这里。"""
    return any(p.text.strip() or p._p.findall(qn("w:fldSimple"))
               for p in footer.paragraphs)


def _blank_footer_para(footer):
    for para in footer.paragraphs:
        if not para.text.strip() and not para._p.findall(qn("w:fldSimple")):
            return para
    return footer.add_paragraph()


def _add_footer_lines(footer, params: dict) -> bool:
    """一页脚两件事：密级标识在上、页码在下；模板页脚已有内容时只补密级一行。"""
    spec = (params.get("page_number") or "").strip()
    if not _secret_token(params) and (not spec or spec.startswith("无")):
        return False
    token = _secret_token(params)
    if token and any(token in p.text for p in footer.paragraphs):
        return False
    if _footer_has_marks(footer):
        return _insert_secret_para(footer, params,
                                   before=footer.paragraphs[0])
    page_para = _blank_footer_para(footer)
    _footer_page_para(page_para, params)
    _insert_secret_para(footer, params, before=page_para)
    return True


def _apply_page_number(doc, params: dict) -> None:
    """无机关模板时页脚从零建：密级标识一行 + 页码一行。"""
    for section in doc.sections:
        try:
            footer = section.footer
        except (AttributeError, IndexError):
            continue
        _add_footer_lines(footer, params)


def ensure_footer_marks(doc, params: dict) -> bool:
    """机关模板页脚只补所缺的那件事，不抹模板已有的页码样式。

    官方模板自带— n —页码域：整段重写会把官方页码换成别的写法，出文与规范不一致
    且从纸面上查不出来；所以页脚有内容时只在其上补一行密级，
    页脚空着（既无文字也无页码域）才按版式文件建密级行与页码行。"""
    changed = False
    if not _secret_token(params):
        return changed
    for section in doc.sections:
        try:
            footer = section.footer
        except (AttributeError, IndexError):
            continue
        changed = _add_footer_lines(footer, params) or changed
    return changed

def _add_field(para, instr: str, params: dict) -> None:
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), instr)
    r = OxmlElement("w:r")
    t = OxmlElement("w:t")
    t.text = "1"
    r.append(t)
    fld.append(r)
    para._p.append(fld)




def _clear_body(doc):
    """样式基准只取模板的样式表与页面设置，模板正文占位段一律丢弃。

    表单类文书不走这里：官方表格骨架就是文书本身，丢骨架等于把格式抹成自由文本，
    填法见 fill_form()。"""
    body = doc.element.body
    for el in list(body.iterchildren()):
        if el.tag in (qn("w:p"), qn("w:tbl")):
            body.remove(el)


def _new_document(base: Path | None, keep_body: bool = False):
    if dd is None:  # pragma: no cover
        raise RenderInputError("python-docx 未安装，无法渲染 docx")
    doc = dd.Document(str(base)) if base else dd.Document()
    if not keep_body:
        _clear_body(doc)
    return doc

# 官方表格式文书：骨架来自 `_系统\模板\<文书类型>.docx`（拆分自审计署/省厅参考格式附件）。


FORM_DOCS = ("审计取证单", "审计工作底稿", "审计任务清单", "外部调查台账",
             "未在审计报告中反映的问题清单")

# 第二族：骨架里没有 w:tbl，但同样是"逐行印好的栏目"。它们必须走填充路径——
# 走普通正文路径会把官方骨架整段清掉（实测听证笔录 30 段→0 段），
# 且没有兜底标注、没有报错，使用者以为套了官式而其实是一张白纸。
PARAGRAPH_FORM_DOCS = ("审计听证笔录", "调查谈话笔录", "审计文书送达回证",
                       "被审计单位承诺书")


def all_form_docs():
    return tuple(FORM_DOCS) + tuple(PARAGRAPH_FORM_DOCS)


BODY_MARK = "@正文"


def is_form_doc(doc_type: str) -> bool:
    return (doc_type or "") in FORM_DOCS or (doc_type or "") in PARAGRAPH_FORM_DOCS


def _norm_label(text) -> str:
    """表内标签比对口径：官方标签竖排换行（"证据\n提供\n单位"），一律去空白与冒号。"""
    s = re.sub(r"\s+", "", text or "")
    return s.strip("：:")


def _unique_cells(row):
    """按表格列序去重后的单元格；合并区（横纵）在 python-docx 里映射为同一 w:tc。"""
    out = []
    for cell in row.cells:
        if not out or cell._tc is not out[-1]._tc:
            out.append(cell)
    return out


def _split_lines(value: str) -> list[str]:
    return [ln.strip() for ln in (value or "").split("\n")] or [""]


def _capture_rpr(cell, exclude_label=None):
    """取骨架单元格里"内容占位说明"的字符属性，填进去的字沿用它，不另设字号。

    同格填充时第一段是栏目名（要跳过），占位说明才是正文字体；邻格填充时
    第一段本身就是占位说明。两处都取不到时才返回 None，交回样式默认。
    """
    fallback = None
    for para in cell.paragraphs:
        if exclude_label is not None and _norm_label(para.text).startswith(
                _norm_label(exclude_label)):
            continue
        for run in para.runs:
            rpr = run._element.find(qn("w:rPr"))
            if rpr is not None:
                return copy.deepcopy(rpr)
    for para in cell.paragraphs:
        for run in para.runs:
            rpr = run._element.find(qn("w:rPr"))
            if rpr is not None:
                fallback = copy.deepcopy(rpr)
                break
        if fallback is not None:
            break
    return fallback


def _write_cell(cell, lines, keep_label=None, rpr=None, params=None):
    """写值进单元格：keep_label 时保留第一段的栏目名，其余占位说明一律丢弃。"""
    paras = cell.paragraphs
    anchor = paras[0]
    keep_head = keep_label is not None and _norm_label(anchor.text).startswith(
        _norm_label(keep_label))
    for p in paras[1:]:
        p._element.getparent().remove(p._element)
    texts = [t for t in lines if t != ""] or [""]
    if not keep_head:
        for run in list(anchor.runs):
            run._element.getparent().remove(run._element)

    def _emit(target_para, text):
        run = target_para.add_run(text)
        if rpr is not None:
            run._element.insert(0, copy.deepcopy(rpr))
        elif params and params.get("body_font"):
            _set_run_font(run, params.get("body_font"), params.get("body_size"))

    start = 0 if keep_head else 1
    if not keep_head:
        _emit(anchor, texts[0])
    for text in texts[start:]:
        _emit(cell.add_paragraph(), text)


def fill_form(doc, fields: dict, body_lines=None, params=None):
    """按"标签→同行下一格"填官方表单；返回 (已填标签列表, 未匹配标签列表)。

    匹配不到的字段一律回吐，不做静默丢弃——表单填漏项对外是要出问题的。
    官方底稿把"栏目名＋占位说明"写在同一格（如"审计过程：（说明……）"），
    这种单格行按冒号前的栏目名识别，填值时保留第一段的栏目名。
    """
    pending = {}
    for key, value in fields.items():
        if key in (DOC_TYPE_KEY, SIGN_UNIT_KEY, SIGN_DATE_KEY):
            continue
        norm = _norm_label(key)
        if norm:
            pending[norm] = (key, value)
    filled: list[str] = []
    for table in doc.tables:
        if is_grid_table(table):
            continue  # 网格表由 append_grid_rows 按行填，不走"标签找邻格"
        for row in table.rows:
            cells = _unique_cells(row)
            for i, cell in enumerate(cells):
                norm = _norm_label(cell.text)
                hit = pending.get(norm)
                if not hit and len(cells) == 1:
                    head = _norm_label(re.split(r"[：:]", cell.text, maxsplit=1)[0])
                    hit = pending.get(head)
                    if hit:
                        norm = head
                if not hit:
                    continue
                key, value = hit
                if i + 1 < len(cells):
                    target, keep = cells[i + 1], None
                    rpr = _capture_rpr(target)
                elif len(cells) == 1:
                    target, keep = cell, key
                    rpr = _capture_rpr(cell, exclude_label=key)
                else:
                    continue  # 标签已是本行最后一格，右侧没有值区
                lines = ([ln for ln in (body_lines or []) if ln.strip()]
                         if value.strip() == BODY_MARK else _split_lines(value))
                _write_cell(target, lines, keep_label=keep, rpr=rpr, params=params)
                pending.pop(norm)
                filled.append(key)
    return filled, [key for key, _ in pending.values()]


def is_grid_table(table) -> bool:
    """表头一行就有三个以上栏目 → 网格台账类（任务清单、外部调查台账、问题清单）。"""
    try:
        return len(_unique_cells(table.rows[0])) >= 3
    except (IndexError, AttributeError):
        return False


def append_grid_rows(table, rows: list[list[str]], params=None) -> int:
    """把 md 表格的数据行逐格写进官方骨架；骨架空白行不够时克隆最后一行。

    表头必须与骨架栏目逐一对齐才动手——对不上就写会把"执行情况"填进"调整情况"，
    这种错位事后从纸面上看不出来。
    """
    tmpl_head = [_norm_label(c.text) for c in _unique_cells(table.rows[0])]
    md_head = [_norm_label(c) for c in rows[0]]
    if md_head != tmpl_head:
        raise RenderInputError(
            "表头与官方骨架栏目不一致：骨架是 " + "、".join(tmpl_head) +
            "，md 写的是 " + "、".join(md_head))
    data = rows[1:]
    while len(table.rows) - 1 < len(data):
        last = table.rows[-1]
        clone = copy.deepcopy(last._tr)
        last._tr.addnext(clone)
        for cell in _unique_cells(table.rows[-1]):  # 克隆出来的行只留空格
            _write_cell(cell, [""], rpr=_capture_rpr(cell), params=params)
    for offset, values in enumerate(data):
        cells = _unique_cells(table.rows[offset + 1])
        for col, cell in enumerate(cells):
            text = (values[col] if col < len(values) else "").strip()
            rpr = _capture_rpr(cell)
            _write_cell(cell, [text] if text else [""], rpr=rpr, params=params)
    return len(data)


# 官方栏目标签是竖排加空格的（"谈 话 人（签名）："、"记 录 人（签名）："），
# 老写法 `[^\s：:，。；]{1,12}` 遇空格就断，会把标签截成"人（签名）："，
# 结果使用者照骨架抄的栏目名一律"找不到对应栏目"。改成：起始不得是空白，
# 标签内允许空格与括号，但字符类仍排除冒号——一个标签永远不跨冒号，
# 所以"被谈话人（签名）：     身份证号："这类一行多栏仍会被切成两段。
_LABEL_SEG_RE = re.compile(r"([^\s：:，。；][^：:，。；\n]{0,16}[：:])")


def _filler_is_blank_zone(filler: str) -> bool:
    """标签后面只有空白（或"第 页（共 页）"这种留装订时手填的空档）才当值区。

    官方表外的"说明：1．请你单位……"整段是给审计人员的固定条款，值区判定不成立
    就不会被字段覆盖掉。
    """
    stripped = re.sub(r"[\s\t\u3000]+", "", filler or "")
    return stripped in ("", "第页（共页）")


def fill_paragraph_fields(doc, fields: dict, body_lines=None) -> list[str]:
    """填表格外的栏目行（"编号：""索引号："、"项目名称：… 审计组：…"）。

    一行里可以有多个栏目：按"标签＋冒号"切段，认识的标签换成值，不认识的一律
    原样留着——"第 页（共 页）"是装订时手填的空档，覆盖掉就没了。
    整段用首个 run 的字符属性重建，混合字体（斜体说明字）在此行不保留。

    栏位值写成 `@正文` 时不往值区印标记，而是把正文逐行插在**这一段之后**：
    笔录类骨架（调查谈话笔录的"问："/"答："）是官方印好的对话框架，
    正文要落在框架里，不能顶掉后面的栏目。
    """
    from docx.text.paragraph import Paragraph
    # 骨架里的栏目名带竖排空格（"谈 话 人（签名）"），手抄一遍就多点几个空格，
    # 逐字相等会让填好的值被当成"找不到栏目"而拒绝出文。比对口径与网格表头一致：
    # 去空白与冒号后再比，命中的仍按 md 里写的原键名报出。
    by_norm = {}
    for k, v in fields.items():
        norm = _norm_label(k)
        if norm:
            by_norm.setdefault(norm, k)
    done: list[str] = []
    anchor = None
    for para in doc.paragraphs:
        text = para.text or ""
        segs = _LABEL_SEG_RE.split(text)
        matched = []
        for i in range(1, len(segs), 2):
            label = segs[i].rstrip("：:")
            key = by_norm.get(_norm_label(label))
            if key is None or not str(fields[key] or "").strip():
                continue
            if not _filler_is_blank_zone(segs[i + 1] if i + 1 < len(segs) else ""):
                continue
            if str(fields[key]).strip() == BODY_MARK:
                if anchor is None:
                    anchor = para
                    done.append(key)
                continue
            segs[i] = label + "："          # 重建时按骨架的写法出标签
            matched.append(i)
            done.append(key)
        if not matched:
            continue
        rpr = None
        for run in para.runs:
            found = run._element.find(qn("w:rPr"))
            if found is not None:
                rpr = copy.deepcopy(found)
                break
        rebuilt = ""
        for i, seg in enumerate(segs):
            if i % 2 == 1:
                label = seg.rstrip("：:")
                if i in matched:
                    key = by_norm.get(_norm_label(label), label)
                    rebuilt += f"{label}：{str(fields[key]).strip()}"
                else:
                    rebuilt += seg
                continue
            prev = segs[i - 1].rstrip("：:") if i >= 1 else ""
            if i and (i - 1) in matched and not seg.strip():
                rebuilt += "　　" if i + 1 < len(segs) else ""
                continue
            rebuilt += seg
        for run in list(para.runs):
            run._element.getparent().remove(run._element)
        run = para.add_run(rebuilt)
        if rpr is not None:
            run._element.insert(0, rpr)

    if anchor is not None and body_lines:
        # 沿用锚段的段落属性（缩进与样式），只换文字：笔录的问答行要贴着官方框架排。
        base_rpr = None
        for run in anchor.runs:
            found = run._element.find(qn("w:rPr"))
            if found is not None:
                base_rpr = copy.deepcopy(found)
                break
        prev_el = anchor._p
        for line in body_lines:
            if not line.strip():
                continue
            new_p = copy.deepcopy(anchor._p)
            for r in new_p.findall(qn("w:r")):
                new_p.remove(r)
            prev_el.addnext(new_p)
            prev_el = new_p
            run = Paragraph(new_p, anchor._parent).add_run(line.strip())
            if base_rpr is not None:
                run._element.insert(0, copy.deepcopy(base_rpr))
    return done


def _apply_format_to_paragraph(para, params: dict, style_family: str = None,
                               style_size=None):
    pf = para.paragraph_format
    if params.get("line_spacing") is not None:
        pf.line_spacing = params["line_spacing"]
    family = style_family or params.get("body_font")
    size = style_size if style_size is not None else params.get("body_size")
    for run in para.runs:
        _set_run_font(run, family, size)


def _add_text_block(doc, block: Block, params: dict, styles: set, styled: bool):
    if block.kind == "heading":
        wanted = f"Heading {block.level}" if block.level <= 9 else "Normal"
        style = _pick_style(doc, wanted, styles)
        para = doc.add_paragraph(style=style)
        # 文书标题（一级）与段落标题（"一、""（一）"）在局标准里是两种字体：
        # 前者方正小标宋简体二号，后者黑体三号。用同一字体出文会被退回。
        if block.level == 1:
            family = params.get("heading_font") if styled else None
            size = params.get("heading_size") if styled else None
        else:
            family = (params.get("para_heading_font") or params.get("heading_font")) if styled else None
            size = (params.get("para_heading_size") or params.get("heading_size")) if styled else None
    elif block.kind == "bullet":
        style = _pick_style(doc, "List Bullet", styles)
        para = doc.add_paragraph(style=style)
        family = params.get("body_font") if styled else None
        size = params.get("body_size") if styled else None
    elif block.kind == "quote":
        style = _pick_style(doc, "Quote", styles)
        para = doc.add_paragraph(style=style)
        family = (params.get("note_font") or params.get("body_font")) if styled else None
        size = (params.get("note_size") or params.get("body_size")) if styled else None
    else:
        style = _pick_style(doc, "Normal", styles)
        para = doc.add_paragraph(style=style)
        family = params.get("body_font") if styled else None
        size = params.get("body_size") if styled else None
    run = para.add_run(block.text)
    if styled:
        _set_run_font(run, family, size)
        if block.kind == "quote" and params.get("note_color"):
            _set_run_color(run, params["note_color"])
        pf = para.paragraph_format
        if params.get("line_spacing") is not None:
            pf.line_spacing = params["line_spacing"]
        # 公文正文首行缩进 2 字符；标题与列表不缩进
        chars = params.get("first_indent")
        if chars and block.kind == "para":
            base = size or params.get("body_size") or 16.0
            try:
                from docx.shared import Pt
                pf.first_line_indent = Pt(float(base) * float(chars))
            except Exception:
                pass
    return para


def _set_run_color(run, hex_value: str) -> None:
    try:
        from docx.shared import RGBColor
        run.font.color.rgb = RGBColor.from_string(hex_value)
    except Exception:
        pass


WIDE_TABLE_COLS = 6


def _usable_width_cm(doc):
    """可用版心宽度（cm）。取不到返回 None，交给 Word 自动布局。"""
    try:
        sec = doc.sections[0]
        return round(sec.page_width.cm - sec.left_margin.cm - sec.right_margin.cm, 2)
    except (AttributeError, IndexError, TypeError):
        return None


def render_table(doc, rows, params: dict):
    """把 md 表格渲成真正的 docx 表格。

    旧写法是一格一段：8 列 13 行的参照表出来是 104 行的竖列，使用者拿到手还得重做。
    列宽按可用版心均分；列数达到 WIDE_TABLE_COLS 时用版式文件的说明文字字号，
    不新设字号常量。
    """
    rows = rows or [[""]]
    cols = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=cols)
    if "Table Grid" in _style_names(doc):
        try:
            table.style = "Table Grid"
        except (KeyError, ValueError):
            pass
    usable = _usable_width_cm(doc)
    width = None if usable is None else _length(usable / cols, "cm")
    size = params.get("body_size")
    if cols >= WIDE_TABLE_COLS and params.get("note_size"):
        size = params["note_size"]
    for r, cells in enumerate(rows):
        for c in range(cols):
            if width is not None:
                try:
                    table.cell(r, c).width = width
                except (AttributeError, ValueError):
                    pass
            text = cells[c] if c < len(cells) else ""
            para = table.cell(r, c).paragraphs[0]
            run = para.add_run(text)
            if params.get("body_font"):
                _set_run_font(run, params["body_font"], size)
            if r == 0:
                run.bold = True
                para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    return table

def _insert_banner(doc, text: str):
    """把兜底标注放在文书标题之后（正文首部），而不是第 0 段。

    标题永远是第 0 段，`read_docx.extract()[0]` 才能等于文书标题；
    标注仍在正文头部可见，作用（提示补模板）不打折。
    """
    para = doc.add_paragraph(text)
    body = doc.element.body
    others = [el for el in body.iterchildren()
              if el.tag in (qn("w:p"), qn("w:tbl")) and el is not para._p]
    if not others:
        return para
    first_para = next((el for el in others if el.tag == qn("w:p")), None)
    if first_para is not None:
        first_para.addnext(para._p)
    else:
        others[0].addprevious(para._p)
    return para


def signature_lines(meta: dict) -> list[str]:
    """落款行文本：机关署名 + 成文日期。read_docx 用它识别渲染器注入的固定内容。"""
    out = []
    unit = (meta.get(SIGN_UNIT_KEY) or "").strip()
    if unit:
        out.append(unit)
    raw_date = (meta.get(SIGN_DATE_KEY) or "").strip()
    if raw_date:
        out.append(format_date_cn(raw_date))
    return out


def format_date_cn(value: str) -> str:
    m = _DATE_RE.match(value.strip())
    if not m:
        return value.strip()
    y, mo, d = m.group(1), int(m.group(2)), int(m.group(3))
    return f"{y}年{mo}月{d}日"


def _chrome_para(doc, text, params, *, center=False, bold=False):
    para = doc.add_paragraph()
    run = para.add_run(text)
    if bold:
        run.bold = True
    if center:
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if params:
        _set_run_font(run, params.get("body_font"), params.get("body_size"))
        if params.get("line_spacing") is not None:
            para.paragraph_format.line_spacing = params["line_spacing"]
    return para


def head_chrome(doc, meta: dict, params: dict) -> int:
    """版头：红头行与发文字号行，排在标题之前（官方顺序）。"""
    n = 0
    if (meta.get(ISSUER_KEY) or "").strip():
        _chrome_para(doc, meta[ISSUER_KEY].strip(), params, center=True, bold=True)
        n += 1
    if (meta.get(DOC_NO_KEY) or "").strip():
        _chrome_para(doc, meta[DOC_NO_KEY].strip(), params, center=True)
        n += 1
    return n


def tail_chrome(doc, meta: dict, params: dict) -> int:
    """版记：抄送行与印发行，排在署名成文日期之后；缺字段即不印行。"""
    n = 0
    cc = (meta.get(CC_KEY) or "").strip()
    if cc:
        _chrome_para(doc, f"抄送：{cc}", params)
        n += 1
    printed = (meta.get(PRINT_DATE_KEY) or "").strip()
    if printed:
        issuer = (meta.get(ISSUER_KEY) or "").strip()
        date = format_date_cn(printed) + "印发"
        _chrome_para(doc, f"{issuer}　{date}" if issuer else date, params)
        n += 1
    return n


def chrome_texts(meta: dict, md_text: str = "") -> set:
    """渲染器注入、md 里没有的固定文本（兜底标注 + 落款 + 公文版头版记行）。

    diff 时不计为差异，但豁免是**按字段开关**的：md 没写 抄送 时，产物里出现
    "抄送：…"仍会被 diff 报出来——不能把没生成的行也一并豁免掉。
    只精确相等才豁免：使用者在 Word 里改了落款，改后的串不等于这里任何一项，
    仍然会被 diff 报出来。

    主送行额外一条：md 正文里本来就写了 `某某单位：` 时，渲染器不再注入（见
    `recipient_injected`），那行是正文内容而不是注入物，使用者删掉必须被报出来，
    所以这种情形下不进取白名单。
    """
    out = {FALLBACK_BANNER}
    out.update(signature_lines(meta))
    if (meta.get(ISSUER_KEY) or "").strip():
        out.add(meta[ISSUER_KEY].strip())
    if (meta.get(DOC_NO_KEY) or "").strip():
        out.add(meta[DOC_NO_KEY].strip())
    recipient = (meta.get(RECIPIENT_KEY) or "").strip()
    md_lines = {ln.strip() for ln in (md_text or "").splitlines()}
    if recipient and (recipient + "：") not in md_lines:
        out.add(recipient + "：")
    if (meta.get(CC_KEY) or "").strip():
        out.add("抄送：" + meta[CC_KEY].strip())
    if (meta.get(PRINT_DATE_KEY) or "").strip():
        date = format_date_cn(meta[PRINT_DATE_KEY]) + "印发"
        issuer = (meta.get(ISSUER_KEY) or "").strip()
        out.add(f"{issuer}　{date}" if issuer else date)
    return {t.strip() for t in out if t and t.strip()}


def recipient_injected(meta: dict, blocks) -> bool:
    """主送行该不该由渲染器补：字段为空不补；正文里已经写了同样一行也不补。

    判定用逐字相等（`某某单位：`），不做"以冒号结尾就算"这类猜测——正文里
    以冒号结尾的行多得是（"审计范围："），猜错就是把使用者写的主送行当没有。
    """
    recipient = (meta.get(RECIPIENT_KEY) or "").strip()
    if not recipient:
        return False
    line = recipient + "："
    return not any(b.kind != "table" and b.text.strip() == line for b in blocks)


FEEDBACK_DUE_KEY = "反馈期限"
_DEADLINE_SLOT_RE = re.compile(r"[ \t\u3000]*年[ \t\u3000]*月[ \t\u3000]*日(?=前反馈意见)")


def _rewrite_para_text(para, new_text: str) -> None:
    """整段重写但保留首个 run 的字符属性（与 fill_paragraph_fields 同一手法）。"""
    rpr = None
    for run in para.runs:
        found = run._element.find(qn("w:rPr"))
        if found is not None:
            rpr = copy.deepcopy(found)
            break
    for run in list(para.runs):
        run._element.getparent().remove(run._element)
    run = para.add_run(new_text)
    if rpr is not None:
        run._element.insert(0, rpr)


def fill_feedback_deadline(doc, meta: dict) -> list[str]:
    """把 `反馈期限` 填进官方取证单"请你单位在 年 月 日前反馈意见"的日期空档。

    这一句是署格式自带的，过去只能打印后手写；而 `check_project.py` 的
    FEEDBACK_OVERDUE 已按 md 的 `反馈期限` 判期满。两处用同一个日期，才不会出现
    "文书上写一个、门禁算另一个"。没声明就不动空档——脚本不推算也不代填日期。
    """
    raw = str(meta.get(FEEDBACK_DUE_KEY) or "").strip()
    if not raw:
        return []
    text_date = format_date_cn(raw)
    hit = False
    for para in doc.paragraphs:
        old = para.text or ""
        if "前反馈意见" not in old:
            continue
        new = _DEADLINE_SLOT_RE.sub(text_date, old, count=1)
        if new != old:
            _rewrite_para_text(para, new)
            hit = True
    if not hit:
        raise RenderInputError(
            f"声明了 {FEEDBACK_DUE_KEY}: {raw}，但这份文书的骨架里没有"
            f"「在 年 月 日前反馈意见」这一句；要么删掉该字段，"
            f"要么换成带反馈条款的骨架（官方审计取证单有这一句）")
    return [FEEDBACK_DUE_KEY]


def _render_form(md_path, meta, blocks, base, target, root):
    """表单类文书：官方骨架原样保留，md 的元数据逐栏填进格子，正文灌进标了 @正文 的栏目。"""
    doc_type = meta.get(DOC_TYPE_KEY, "")
    if base is None:
        raise RenderInputError(
            f"表单类文书 {doc_type} 缺机关模板：表格式样只存在于模板骨架里，没有模板时"
            f"按普通正文渲染会把骨架丢掉。请把 {doc_type}.docx 放进 {TEMPLATE_DIR} 后重试")
    params = load_format_params(root)
    if not format_params_present(params):
        params = {}
    tables = [b for b in blocks if b.kind == "table"]
    if len(tables) > 1:
        raise RenderInputError(
            f"{doc_type} 的官方骨架只有一张表，md 里给了 {len(tables)} 个表格，"
            f"多余表格无处安放")
    body_lines = [b.text.strip() for b in blocks
                  if b.kind != "table" and b.text.strip()]
    if body_lines and not any(
            (v or "").strip() == BODY_MARK for k, v in meta.items()
            if k not in (DOC_TYPE_KEY, SIGN_UNIT_KEY, SIGN_DATE_KEY)):
        raise RenderInputError(
            f"{doc_type} 正文有 {len(body_lines)} 行，但没有一个栏目声明 {BODY_MARK}，"
            f"正文会无处安放；请在承载正文的栏目（如审计（调查）事项摘要）写 "
            f"`{BODY_MARK}`")
    doc = _new_document(base, keep_body=True)
    grid_rows = 0
    if tables:
        if not doc.tables or not is_grid_table(doc.tables[0]):
            raise RenderInputError(
                f"{doc_type} 的骨架不是网格台账，表格内容没有对应区；"
                f"请改用栏目字段写法")
        grid_rows = append_grid_rows(doc.tables[0], tables[0].rows, params=params)
    para_done = fill_paragraph_fields(doc, meta, body_lines)
    para_done += fill_feedback_deadline(doc, meta)
    rest = {k: v for k, v in meta.items() if k not in para_done}
    filled, unmatched = fill_form(doc, rest, body_lines, params=params)
    if unmatched:
        raise RenderInputError(
            f"{doc_type} 有 {len(unmatched)} 个字段在官方骨架里找不到对应栏目："
            f"{'、'.join(unmatched)}。宁可不出文，也不能静默丢掉这些内容——"
            f"要么删掉该字段，要么把栏目名改成骨架里的写法")
    _log(root, f"render_docx 表单填充 {md_path.name} -> {target.name} 模板={base.name} "
               f"表格栏目={len(filled)} 行内栏目={len(para_done)} 网格行={grid_rows} "
               f"正文行数={len(body_lines)}")
    target.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(target))
    return target

def render(md_path, out=None, template=None, root=None, ignored_meta=()) -> Path:
    """md -> docx，返回产物路径。目标 docx 比 md 新时抛 StaleTarget。

    ``ignored_meta`` 只供受控上层忽略明确不属于文书栏目的运行时元数据；
    默认不忽略任何键，避免 CLI 静默漏填。
    """
    root = lib.resolve_root(str(root) if root else None)
    md_path = Path(md_path)
    if not md_path.is_file():
        raise RenderInputError(f"md 文件不存在：{md_path}")
    target = Path(out) if out else md_path.with_suffix(".docx")
    _require_inside(root, target)
    if template:
        base = Path(template)
        if not base.is_file():
            raise RenderInputError(f"--template 指定的模板不存在：{base}")
        source = ORG_TEMPLATE
    else:
        meta_probe = parse_meta(md_path.read_text(encoding="utf-8", errors="replace"))
        base, source = pick_template(root, meta_probe.get(DOC_TYPE_KEY, ""))

    if target.exists() and _mtime(target) > _mtime(md_path):
        raise StaleTarget(
            f"目标 docx 比 md 新（{target.name} mtime={_mtime(target):.0f} > "
            f"{md_path.name} mtime={_mtime(md_path):.0f}）。docx 是产出物，"
            f"新于 md 通常说明有人在 Word 里手改过：先跑 "
            f"python scripts/read_docx.py --docx <该 docx> --md <该 md> 抽取并 diff，"
            f"逐条确认后把改动合回 md，再重新渲染。确认可丢弃手改时删除该 docx 再渲染。")

    text = md_path.read_text(encoding="utf-8", errors="replace")
    meta = parse_meta(text)
    for key in ignored_meta:
        meta.pop(key, None)
    doc_type = meta.get(DOC_TYPE_KEY, "") or md_path.stem
    blocks = md_to_blocks(text)
    fallback = source == BUILTIN_FALLBACK

    if is_form_doc(doc_type):
        return _render_form(md_path, meta, blocks, base, target, root)

    doc = _new_document(base)
    styles = _style_names(doc)
    params = {}
    rendered_tables = 0
    if fallback:
        params = load_format_params(root)
        if not format_params_present(params):
            _say("fallback format missing")
            _log(root, f"内置兜底版式参数文件缺失或标签无法解析：{root / '_系统' / bs.FALLBACK_FORMAT_NAME}；"
                       f"本次按 python-docx 默认样式渲染，请补齐该文件")
        else:
            _apply_page_setup(doc, params)
            _apply_page_number(doc, params)
            _set_style_font(doc, "Normal", params.get("body_font"), params.get("body_size"))
            for hs in ("Heading 1", "Heading 2", "Heading 3"):
                if hs in styles:
                    _set_style_font(doc, hs, params.get("heading_font"),
                                    params.get("heading_size") or params.get("body_size"))

    if not fallback:
        # 机关模板下不套兜底字体与页边距（模板永远优先），但密级页脚属本局强制标注：
        # 页脚缺密级就补标识行，缺页码才补页码，模板自带的官方页码一律保留。
        foot_params = load_format_params(root)
        if format_params_present(foot_params):
            ensure_footer_marks(doc, foot_params)

    table_params = params
    if not fallback and any(b.kind == "table" for b in blocks):
        # 模板在场时正文样式一律归模板，但表格里的字号没人管：直接沿用版式文件的
        # 说明文字字号，否则八列参照表用三号字会挤成一团。
        loaded = load_format_params(root)
        table_params = loaded if format_params_present(loaded) else {}

    chrome_fonts = params if fallback else dict(
        [(k, params.get(k)) for k in ("body_font", "body_size", "line_spacing")
         if params.get(k) is not None]) if params else table_params
    chrome_lines = head_chrome(doc, meta, chrome_fonts)
    inject_recipient = recipient_injected(meta, blocks)
    title_done = False
    for b in blocks:
        if b.kind == "table":
            render_table(doc, b.rows, table_params)
            rendered_tables += 1
        else:
            _add_text_block(doc, b, params, styles, fallback)
            # 主送行必须紧跟标题之后、正文之前（官方顺序）；标题就是第一个一级标题。
            # 正文里已经自己写了这一行的不再补，否则出文出现两个主送单位。
            if not title_done and inject_recipient and b.kind == "heading" and b.level == 1:
                _chrome_para(doc, f"{(meta.get(RECIPIENT_KEY) or '').strip()}：", chrome_fonts)
                chrome_lines += 1
                title_done = True

    if fallback:
        banner = _insert_banner(doc, FALLBACK_BANNER)
        if format_params_present(params):
            _apply_format_to_paragraph(banner, params)
        _say("template fallback")

    for line in signature_lines(meta):
        para = doc.add_paragraph()
        run = para.add_run(line)
        if fallback:
            _set_run_font(run, params.get("body_font"), params.get("body_size"))
            if params.get("line_spacing") is not None:
                para.paragraph_format.line_spacing = params["line_spacing"]
        align = params.get("signature_align") if fallback else None
        if align is not None:
            para.alignment = align

    chrome_lines += tail_chrome(doc, meta, chrome_fonts)

    if fallback:
        _log(root, f"render_docx 模板缺失，用内置兜底版式渲染 文书类型={doc_type}；"
                   f"如需机关版式请放置 {root / TEMPLATE_DIR / (doc_type + '.docx')}")
    _log(root, f"render_docx 渲染 {md_path.name} -> {target.name} "
               f"template={source} blocks={len(blocks)} tables={rendered_tables}")
    target.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(target))
    return target


def _mtime(p: Path) -> float:
    return p.stat().st_mtime


def _require_inside(root: Path, target: Path) -> None:
    """产物必须落在业务根目录内（全局约束 10：产物只落在 D:\\审计业务）。

    只约束写出，不约束读取：--template 可以指向根目录外的样式基准文件，
    读它不产生任何产物；把读也禁掉只会造成误阻断。
    """
    rp = os.path.normcase(os.path.normpath(os.path.abspath(str(root))))
    tp = os.path.normcase(os.path.normpath(os.path.abspath(str(target))))
    if tp != rp and not tp.startswith(rp + os.sep):
        raise RenderInputError(
            f"产物路径不在业务根目录内，拒绝写出：{target}（根目录：{root}）")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="render_docx.py", description="render audit markdown to docx")
    parser.add_argument("md", help="markdown source path")
    parser.add_argument("--root", default=None, help="business root, default D:\\...")
    parser.add_argument("--template", default=None, help="explicit style-base docx")
    args = parser.parse_args(argv)

    try:
        root = lib.resolve_root(args.root)
    except lib.RootMissing as exc:
        print("error root missing; mount the business drive first", file=sys.stderr)
        print(_ascii(exc), file=sys.stderr)
        return 3

    try:
        render(args.md, template=args.template, root=root)
    except StaleTarget as exc:
        print("stale target")
        print("run read_docx.py --docx <docx> --md <md> first; merge confirmed edits "
              "back to md, then re-render", file=sys.stderr)
        print(_ascii(exc), file=sys.stderr)
        _log(root, f"render_docx 拒绝覆盖手改产物：{exc}")
        return 5
    except RenderInputError as exc:
        print("error input", file=sys.stderr)
        print(_ascii(exc), file=sys.stderr)
        _log(root, f"render_docx 输入有误：{exc}")
        return 4
    except (ValueError, OSError) as exc:
        print("error render", file=sys.stderr)
        print(_ascii(exc), file=sys.stderr)
        _log(root, f"render_docx 失败：{exc}")
        return 4
    print("render ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
