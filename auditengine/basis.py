# -*- coding: utf-8 -*-
"""find_basis.py — 从审技知识库（外部参考）查"这类问题通常挂什么依据"的线索。

定位与边界（与 audit-standards 的两条既有纪律一致）：

* **只给定位，不给原文。** 输出限于：法规名、文号、条号、问题/表现形式表述、出处文件相对路径。
  知识库里的条文是 2021 年版转载摘录，回传原文等于让技能内置法条，且会把转载错误固化成"标准答案"。
* **它是线索源，不是依据权威。** 报告头强制写明须与 `_系统\\法规库\\` 现行文本核对后才能进取证单／报告；
  `find_regulation` 判"本地有没有全文"的逻辑不变，本脚本不参与该判定。
* 查询不是门禁：退出码只区分根目录缺失(3)与正常完成(0)，命中 0 条也返回 0，
  但 `hits=0` 一定写在 stdout 状态行里，不靠返回码表达"通过"。

用法：
    python -B find_basis.py --kw 融资性贸易
    python -B find_basis.py --kw 担保 --scope wizard --limit 10
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from datetime import datetime
from pathlib import Path

from auditengine import lib as lib

SEC_MAP = {"定性依据": "定性", "处理处罚依据": "处理处罚"}
HEAD_RE = re.compile(r"^\*\*(.+?)\*\*\s*$")
FORM_RE = re.compile(r"^-\s+\*\*(\d+(?:\.\d+){1,2})\*\*\s*(.*)$")
LAW_IN_HEAD = re.compile(r"《([^》]{2,80})》")
# 〔〕 是全角六角括号（U+3014/U+3015），不是方括号——写成 ] 会让文号永远匹配不上。
DOCNO_IN_HEAD = re.compile(r"[（(]([^（）()\n]{2,40}?〔\d{4}〕[^（）()\n]{0,10}?号)[）)]")
DOCNO_ALT = re.compile(r"([一-鿿]{0,8}令第\d{1,4}号)")
CLAUSE_IN_HEAD = re.compile(r"(第[零一二三四五六七八九十百千万\d]+[条款项])")


def docno_of(head: str) -> str:
    m = DOCNO_IN_HEAD.search(head) or DOCNO_ALT.search(head)
    return _clean(m.group(1)) if m else ""


class KbNotFound(Exception):
    """业务根目录或知识库不存在。CLI 翻译为退出码 3。"""


def _clean(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


def kb_root_for(root, kb_root=None) -> Path:
    root = Path(root)
    if not root.exists():
        # 业务根没挂载是一类故障（rc=3，提示插盘）；知识库路径写错是另一类
        # （输入错，rc=4）。以前都抛 KbNotFound 一律回 3，读的人会以为盘没插，
        # 其实是自己 --kb 打错了。
        raise lib.RootMissing(f"业务根目录不存在：{root}，请先挂载业务盘")
    kb = Path(kb_root) if kb_root else root / lib.KB_DIR
    if not kb.exists():
        raise KbNotFound(f"审技知识库不存在：{kb}（未抓取或 --kb 路径写错）")
    return kb


def scan_wizard(kb: Path, kw: str, limit: int) -> list[dict]:
    base = kb / lib.KB_WIZARD_SUBDIR
    out = []
    if not base.is_dir():
        return out
    for md in sorted(base.glob("**/*.md")):
        text = md.read_text(encoding="utf-8", errors="replace")
        body = text.split("---", 2)[2] if text.startswith("---") else text
        topic = _clean(re.search(r"^#\s*◆?\s*(.+)$", body, re.M).group(1)) if \
            re.search(r"^#\s*◆?\s*(.+)$", body, re.M) else md.stem[:-3]
        sec = ""
        forms, heads = [], []
        for ln in body.splitlines():
            s = ln.strip()
            m = re.match(r"^##\s*(常见表现形式|定性依据|处理处罚依据)", s)
            if m:
                sec = SEC_MAP.get(m.group(1), "表现")
                continue
            fm = FORM_RE.match(s)
            if fm:
                forms.append((fm.group(1), _clean(fm.group(2))))
                continue
            hm = HEAD_RE.match(s)
            if hm and sec:
                head = _clean(hm.group(1))
                laws = LAW_IN_HEAD.findall(head) or ["（引注行未含书名号，回原文核对）"]
                heads.append({"sec": sec, "law": laws[0],
                              "docno": docno_of(head),
                              "clause": " ".join(CLAUSE_IN_HEAD.findall(head)),
                              "head": head})
        hit_forms = [f for f in forms if kw in f[1]]
        hit_heads = [h for h in heads if kw in h["law"] or kw in h["head"] or kw in topic]
        if not (kw in topic or hit_forms or hit_heads):
            continue
        out.append({
            "topic": topic, "file": str(md.relative_to(kb)).replace("\\", "/"),
            "forms": hit_forms or forms[:3],
            "heads": hit_heads or heads,
        })
        if len(out) >= limit:
            break
    return out


def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def scan_basis(kb: Path, kw: str, limit: int) -> list[dict]:
    rows = _read_csv(kb / lib.KB_BASIS_CSV)
    out = []
    for r in rows:
        if kw in _clean(r.get("法规/制度")) or kw in _clean(r.get("问题/案例")) or \
           kw in _clean(r.get("出处文章")):
            # 认定摘录列可能整段引用条文，一律不输出
            out.append({"law": _clean(r.get("法规/制度")), "clause": _clean(r.get("条款")),
                        "issue": _clean(r.get("问题/案例")), "post": _clean(r.get("出处文章")),
                        "file": _clean(r.get("相对文件"))})
        if len(out) >= limit:
            break
    return out


def scan_cases(kb: Path, kw: str, limit: int) -> list[dict]:
    rows = _read_csv(kb / lib.KB_CASE_CSV)
    out = []
    for r in rows:
        if kw in _clean(r.get("案例")) or kw in _clean(r.get("引用法规条款")) or \
           kw in _clean(r.get("出处文章")):
            # 案情简介／问题认定／处理意见三列含转载叙述与条文引用，不输出
            out.append({"case": _clean(r.get("案例")), "post": _clean(r.get("出处文章")),
                        "cited": _clean(r.get("引用法规条款")), "file": _clean(r.get("相对文件"))})
        if len(out) >= limit:
            break
    return out


def status_line(hits: int, scope: str, reports: int) -> str:
    line = f"find_basis hits={hits} scope={scope} report={reports}"
    return line if line.isascii() else line.encode("ascii", "ignore").decode()


def build_report(kw: str, scope: str, wiz: list[dict], basis: list[dict],
                 cases: list[dict], kb: Path) -> tuple[str, int]:
    hits = 0
    L = [f"# 依据线索查询：{kw}", "",
         f"- 查询范围：{scope} ｜ 知识库：`{kb}` ｜ 时间：{datetime.now():%Y-%m-%d %H:%M}",
         "- **这些只是线索，不是可引用的依据文本。** 知识库里的法规名与条号来自 2021 年版转载摘录，"
         "进取证单／报告前必须与 `_系统\\法规库\\` 的现行文本逐条核对（用 `audit_lib.find_regulation` 判本地有无全文）。",
         "- 本脚本有意**不输出条文原文**：技能层不内置法条是既定纪律，转载错误也不该被当成标准答案。", ""]
    if wiz:
        L += [f"## 一、署《向导—企业审计（2021年修订）》分主题命中 {len(wiz)} 个主题", ""]
        for t in wiz:
            L.append(f"- 主题 `{t['topic']}`")
            hits += 1
            for f in t["forms"][:6]:
                L.append(f"  - 表现形式 {f[0]} {f[1]}")
            for h in t["heads"][:8]:
                L.append(f"  - {h['sec']}依据：《{h['law']}》"
                         + (f"（{h['docno']}）" if h["docno"] else "")
                         + (f" {h['clause']}" if h["clause"] else ""))
                hits += 1
            L.append(f"  - 出处 {t['file']}")
        L.append("")
    if basis:
        L += [f"## 二、问题—依据对应（转载笔记归纳）命中 {len(basis)} 条", ""]
        for b in basis[:40]:
            L.append(f"- 《{b['law']}》{b['clause']} ｜ 问题：{b['issue'][:60]} ｜ 见 {b['post'][:40]} ｜ {b['file']}")
            hits += 1
        L.append("")
    if cases:
        L += [f"## 三、结构化案例命中 {len(cases)} 条（案例库只给编号与挂接的法规条款）", ""]
        for c in cases[:40]:
            L.append(f"- `{c['case'][:50]}` ｜ 引用：{c['cited'][:80]} ｜ 见 {c['post'][:40]} ｜ {c['file']}")
            hits += 1
        L.append("")
    if not hits:
        L += [f"（未命中。三处来源：`{lib.KB_WIZARD_SUBDIR}`、`{lib.KB_BASIS_CSV}`、`{lib.KB_CASE_CSV}`；"
              "换个说法再查，或先确认知识库已抓取。）"]
    return "\n".join(L) + "\n", hits


def query(root, kw: str, scope: str = "all", limit: int = 20, kb_root=None) -> tuple[int, int]:
    """返回 (退出码, 命中数)。root/知识库不存在时抛 KbNotFound。"""
    kb = kb_root_for(root, kb_root)
    kw = _clean(kw)
    wiz = scan_wizard(kb, kw, limit) if scope in ("all", "wizard") else []
    basis = scan_basis(kb, kw, limit) if scope in ("all", "basis") else []
    cases = scan_cases(kb, kw, limit) if scope in ("all", "case") else []
    text, hits = build_report(kw, scope, wiz, basis, cases, kb)
    root = Path(root)
    outdir = root / "_系统" / "日志"
    outdir.mkdir(parents=True, exist_ok=True)
    out = outdir / f"查询_依据_{kw or 'all'}_{datetime.now():%Y%m%dT%H%M%S}.md"
    out.write_text(text, encoding="utf-8")
    lib.log(root, f"find_basis.py --kw {kw} --scope {scope} 命中={hits} -> {out.name}")
    print(status_line(hits, scope, 1))
    return 0, hits


def cmd_query(root: Path, args) -> int:
    _rc, _hits = query(root, args.kw, scope=args.scope, limit=args.limit, kb_root=args.kb)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="从审技知识库查依据线索（只给定位，不给条文原文）")
    ap.add_argument("--root", default=None, help="业务根目录，默认 D:\\审计业务")
    ap.add_argument("--kw", required=True, help="关键词：问题说法、法规名或主题号")
    ap.add_argument("--scope", default="all", choices=["all", "wizard", "basis", "case"])
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--kb", default=None, help="覆盖知识库路径（测试或换机用）")
    args = ap.parse_args(argv)
    root = Path(args.root or lib.DEFAULT_ROOT)
    try:
        return cmd_query(root, args)
    except lib.RootMissing as e:
        # 控制台是 GBK 代码页：直接 print 中文会抛 UnicodeEncodeError，
        # 把"盘没插"这个本来一句话说清的状况变成一堆 traceback。
        p = lib.report_error(e, args.root)
        print("error: business root missing; mount the drive first; detail=%s" % p.name,
              file=sys.stderr)
        print(str(e).encode("ascii", "backslashreplace").decode("ascii"), file=sys.stderr)
        return 3
    except KbNotFound as e:
        p = lib.report_error(e, args.root)
        print("error: knowledge base not found (input error, not a missing drive); "
              "detail=%s" % p.name, file=sys.stderr)
        print(str(e).encode("ascii", "backslashreplace").decode("ascii"), file=sys.stderr)
        return 4


if __name__ == "__main__":
    sys.exit(main())
