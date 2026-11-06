# -*- coding: utf-8 -*-
"""审计事项数据字典：导入、扩展、查名、实施方案参照表、覆盖率。

约定同全包：
- 台账只经本脚本写入，禁止手改 CSV（`字典条目` 列的引用格式与存在性由门禁校验）；
- stdout 只打印 ASCII（本机控制台是 GBK，中文会成乱码），中文明细写文件；
- 退出码 0 无问题 / 1 仅 WARN / 2 有 ERROR / 3 业务根目录缺失 / 4 输入或值域错误。

用法示例见 references/audit-dictionary.md。
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from auditengine import lib as lib  # noqa: E402
# M5-②：写路径可切库，读路径不动（理由见 save_entries 与 KNOWN_GAPS N106）
from auditengine import store  # noqa: E402

STATUS_ENUM = "核验状态"
NAME_KEY = "审计事项"
MATCH_KEYS = ("专业审计", "专业审计细分", "业务分类", "审计事项")


class DictInputError(ValueError):
    """输入或值域错误：rc=4，不写文件。"""


def _ascii(text) -> str:
    return str(text).encode("ascii", "backslashreplace").decode("ascii")


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _clean(value) -> str:
    if value is None:
        return ""
    text = str(value)
    return re.sub(r"\s+", " ", text).strip()


def _paths(root: Path):
    d = root / lib.DICT_DIR
    return (d / "类别登记.csv", d / "辅助词表.csv")


# ---------------------------------------------------------------------- 载入与写回
def load_entries(root: Path) -> list[dict]:
    rows, problems = lib.load_item_dict(root)
    if problems:
        # 字典自身坏掉时先修字典：带坏号继续写会把错误扩散到新行
        raise DictInputError("；".join(problems))
    return rows


def save_entries(root: Path, rows: list[dict], target: str) -> None:
    """把一批条目落到某份版本文件上。

    M5-②：切库之后**写**走库（整批替换该 `src_file` 的行），落完由 `export` 把版本文件
    渲染回 CSV。读侧这趟**不动**，仍走 `lib.load_item_dict`：字典的读契约是
    "把坏号、跨文件重号收集成 problems 交给门禁"，而库那侧一旦撞上主键冲突是直接抛的
    —— 拿一条会抛的读法替掉一条会记账的读法，是把门禁的眼睛换掉。残差登记 N106。
    """
    root = Path(root)
    if store.is_switched("dict_item"):
        store.replace_rows(root, "dict_item", rows, src_file=target)
        return
    path = root / lib.DICT_DIR / target
    lib.write_csv(path, rows, lib.ITEM_DICT_HEADER)


def ensure_category(root: Path, name: str, level: str, parent: str,
                    source_file: str, digest: str, note: str,
                    status: str = "本局口径") -> bool:
    """类别登记表里声明一个层级名。已存在返回 False（不重复登记）。"""
    cat_path, _ = _paths(root)
    rows = lib.read_csv(cat_path, lib.CATEGORY_HEADER) if cat_path.is_file() else []
    if any((r.get("名称") or "").strip() == name for r in rows):
        return False
    nums = [int(m.group(1)) for m in
            (re.match(r"^CAT-(\d{3})$", r.get("类别号") or "") for r in rows) if m]
    rows.append({
        "类别号": f"CAT-{(max(nums) + 1) if nums else 1:03d}",
        "层级": level, "名称": name, "上级名称": parent,
        "核验状态": status, "来源文件": source_file,
        "源文件SHA256": digest, "说明": note,
    })
    if store.is_switched("dict_category"):
        store.replace_rows(root, "dict_category", rows)
    else:
        lib.write_csv(cat_path, rows, lib.CATEGORY_HEADER)
    return True


def _existing_categories(root: Path) -> set[str]:
    cat_path, _ = _paths(root)
    if not cat_path.is_file():
        return set()
    return {_clean(r.get("名称")) for r in lib.read_csv(cat_path, lib.CATEGORY_HEADER)}


def _match_existing(rows: list[dict], values: dict) -> dict | None:
    key = tuple(_clean(values.get(k)) for k in MATCH_KEYS)
    for row in rows:
        if tuple(_clean(row.get(k)) for k in MATCH_KEYS) == key:
            return row
    return None


def build_rows(existing: list[dict], records: list[dict], *, status: str,
               source_doc: str, source_file: str, digest: str) -> tuple[list[dict], int]:
    """把候选记录并进现有条目表。同四层路径视为同一条目：只补空字段，不新分配号。

    返回 (合并后的全部行, 新增行数)。幂等靠这里：重复导入同一个文本不会翻倍。
    """
    rows = [dict(r) for r in existing]
    added = 0
    for rec in records:
        name = _clean(rec.get(NAME_KEY))
        if not name:
            continue
        note = _clean(rec.get("说明"))
        hit = _match_existing(rows, rec)
        if hit is not None:
            for col, value in (("事项说明", note), ("来源文号", source_doc),
                               ("源文件SHA256", digest)):
                if value and not _clean(hit.get(col)):
                    hit[col] = value
            continue
        row = {k: "" for k in lib.ITEM_DICT_HEADER}
        row.update({
            "条目号": lib.next_dict_id([r.get("条目号", "") for r in rows]),
            "专业审计": _clean(rec.get("专业审计")),
            "专业审计细分": _clean(rec.get("专业审计细分")),
            "业务分类": _clean(rec.get("业务分类")),
            NAME_KEY: name,
            "事项说明": note,
            "核验状态": status,
            "来源文号": source_doc,
            "来源文件": source_file,
            "源文件SHA256": digest,
            "接收时间": _now(),
            "扩展说明": (_clean(rec.get("扩展说明") or note)
                         if status == "本局扩展" else ""),
        })
        rows.append(row)
        added += 1
    return rows, added


# ---------------------------------------------------------------------- 读取源表
def read_source(path: str, sheet: str | None, name_col: str, desc_col: str | None) -> list[dict]:
    """从 xlsx/csv 读出候选行，统一成 {审计事项:…, 说明:…}。

    只读，不改源文件；被审计单位数据不入库，这里只取词汇列。
    """
    src = Path(path)
    if not src.is_file():
        raise DictInputError(f"源文件不存在：{path}")
    wanted = {NAME_KEY: name_col, "说明": desc_col}
    if src.suffix.lower() in (".xlsx", ".xlsm"):
        try:
            from openpyxl import load_workbook
        except ImportError:
            raise DictInputError("openpyxl 未安装，无法读 xlsx 源表")
        wb = load_workbook(str(src), read_only=True, data_only=True)
        ws = wb[sheet] if sheet else wb.worksheets[0]
        if ws is None:
            names = [w.title for w in wb.worksheets]
            raise DictInputError(f"工作表 {sheet!r} 不存在，现有：{_ascii(names)}")
        it = ws.iter_rows(values_only=True)
        header = [_clean(h) for h in next(it, ())]
        idx = {}
        for key, col in wanted.items():
            if not col:
                continue
            if col not in header:
                wb.close()
                raise DictInputError(
                    f"源表没有列 {col!r}，现有列：{'、'.join(h for h in header if h)[:200]}")
            idx[key] = header.index(col)
        out = []
        for row in it:
            if row is None or not any(x is not None and _clean(x) for x in row):
                continue
            cells = {key: (_clean(row[i]) if i < len(row) else "")
                     for key, i in idx.items()}
            cells.setdefault(NAME_KEY, "")
            cells.setdefault("说明", "")
            out.append(cells)
        wb.close()
        return out
    if src.suffix.lower() == ".csv":
        raw = lib.read_csv(src)
        if raw and name_col not in raw[0]:
            raise DictInputError(
                f"源表没有列 {name_col!r}，现有列：{'、'.join(k for k in raw[0] if k)[:200]}")
        # 层级列必须带出来：只返回 {审计事项, 说明} 时，cmd_import 的
        # "空值兜底"会把 --专业审计 传的字面值（往往就是列名）灌进每一行，
        # 类别登记里就会长出名为"专业审计"的假类别。
        LEVEL_KEYS = ("专业审计", "专业审计细分", "业务分类")
        out = []
        for row in raw:
            rec = {NAME_KEY: _clean(row.get(name_col)),
                   "说明": _clean(row.get(desc_col)) if desc_col else ""}
            for k in LEVEL_KEYS:
                if k in row:
                    rec[k] = _clean(row.get(k))
            out.append(rec)
        return out
    raise DictInputError(f"只支持 .xlsx/.xlsm/.csv，收到 {src.suffix}")


def usable(records: list[dict]) -> list[dict]:
    """只留有事项名的行。整表都没名 = 列名选错，必须报错而不是"导入 0 条"。"""
    return [r for r in records if _clean(r.get(NAME_KEY))]


# ---------------------------------------------------------------------- 子命令
def cmd_import(root: Path, args) -> int:
    records = usable(read_source(args.xlsx or args.csv, args.sheet,
                                 args.name_col, args.desc_col))
    if not records:
        raise DictInputError("源表按给定列名读不出任何事项名（列名选错或整列为空）")
    status = args.status
    lib.validate_enum(STATUS_ENUM, status)
    if status == "本局扩展" and not args.扩展说明:
        raise DictInputError("本局扩展条目必须给 --扩展说明（审计署要求扩展事项加以说明）")
    src_path = args.xlsx or args.csv
    digest = lib.sha256_of(src_path)
    for rec in records:
        for key, value in (("专业审计", args.专业审计), ("专业审计细分", args.细分 or ""),
                           ("业务分类", args.业务分类)):
            # 兜底只用于"源表根本没有这一列"的情况。源表有这一列但单元格为空
            # （比如署字典的"专业审计细分"只对部分事项存在）时必须留空，
            # 否则会把传参的字面量当成类别名写进去。
            if key not in rec or not _clean(rec.get(key)):
                if key not in rec:
                    rec[key] = value
        if args.扩展说明:
            rec["扩展说明"] = args.扩展说明
    existing = load_entries(root)
    rows, added = build_rows(existing, records, status=status,
                            source_doc=args.source_doc,
                            source_file=Path(src_path).name, digest=digest)
    if args.dry_run:
        uniq = len({tuple(_clean(r.get(k)) for k in MATCH_KEYS) for r in records})
        print(f"import dry_run candidates={len(records)} new={uniq}")
        return 0
    # 另起一个 事项字典_*.csv 必然写坏字典：load_item_dict 会把 glob 命中的全部版本文件
    # 合并加载并按全局条目号判重，而本函数写的是"已有＋新增"的整表快照——第二个文件
    # 会原样复制一遍条目号，之后所有字典读取都抛"条目号重复"。dry_run 在写盘前就返回，
    # 抓不到这一点，所以拦截必须放在 save 之前。（读侧的 test_duplicate_id_across_version_files
    # 只证明坏了会被发现，不证明写入该被允许。）
    existing_files = lib.item_dict_files(root)
    if existing_files and not any(f.name == args.version_file for f in existing_files):
        raise DictInputError(
            f"不能新建第二个字典文件 {args.version_file!r}：`{lib.ITEM_DICT_GLOB}` 会被合并加载，"
            f"整表快照会复制条目号（现有 {len(existing_files)} 份："
            f"{'、'.join(f.name for f in existing_files)}）。"
            f"沿用现有文件名（来源与核验状态已在每行记录里），"
            f"或先把旧文件移出该 glob 再作为新版本导入。")
    save_entries(root, rows, args.version_file)
    declared = 0
    for rec in records:
        for level, name, parent in (("专业审计", rec.get("专业审计"), ""),
                                    ("业务分类", rec.get("业务分类"),
                                     _clean(rec.get("专业审计")))):
            if _clean(name):
                declared += 1 if ensure_category(
                    root, _clean(name), level, _clean(parent),
                    Path(src_path).name, digest, "随导入自动声明", status) else 0
    lib.append_dict_index(
        root, f"导入 `{args.version_file}`：源 `{Path(src_path).name}` 候选 "
              f"{len(records)} 条，新增 {added} 条，SHA256 `{digest[:12]}…`，状态 {status}")
    lib.log(root, f"dictionary.py import {Path(src_path).name} -> {args.version_file} "
                  f"候选={len(records)} 新增={added} 状态={status}")
    print(f"import ok rows_added={added} rows_total={len(rows)} categories_touched={declared}")
    return 0


def cmd_add(root: Path, args) -> int:
    status = args.状态 or ("本局扩展" if args.扩展说明 else "本局口径")
    lib.validate_enum(STATUS_ENUM, status)
    if status == "本局扩展" and not _clean(args.扩展说明):
        raise DictInputError("--状态 本局扩展 时 --扩展说明 必填")
    name = _clean(args.事项)
    if not name:
        raise DictInputError("--事项 不能为空")
    if not _clean(args.专业审计) or not _clean(args.业务分类):
        raise DictInputError("--专业审计 与 --业务分类 必填：三层路径缺任一层就成不了可引用的事项")
    new_cat = _clean(args.业务分类) not in _existing_categories(root)
    if new_cat and not (args.新增分类 and _clean(args.分类说明)):
        raise DictInputError(
            f"业务分类「{args.业务分类}」尚未声明；确认要新增请同时给 --新增分类 --分类说明")
    existing = load_entries(root)
    hit = _match_existing(existing, {"专业审计": args.专业审计,
                                     "专业审计细分": args.细分 or "",
                                     "业务分类": args.业务分类, "审计事项": name})
    if hit is not None:
        print(f"add noop existing={hit.get('条目号')}")
        return 0
    if new_cat:
        ensure_category(root, _clean(args.业务分类), "业务分类", _clean(args.专业审计),
                        "手工登记", "", _clean(args.分类说明))
        ensure_category(root, _clean(args.专业审计), "专业审计", "", "手工登记", "",
                        _clean(args.分类说明))
    row = {k: "" for k in lib.ITEM_DICT_HEADER}
    row.update({"条目号": lib.next_dict_id([r.get("条目号", "") for r in existing]),
                "专业审计": _clean(args.专业审计), "专业审计细分": _clean(args.细分 or ""),
                "业务分类": _clean(args.业务分类), "审计事项": name,
                "事项说明": _clean(args.说明), "核验状态": status,
                "来源文号": _clean(args.source_doc), "来源文件": "dictionary.py add",
                "接收时间": _now(), "扩展说明": _clean(args.扩展说明)})
    save_entries(root, existing + [row], args.version_file)
    lib.log(root, f"dictionary.py add {row['条目号']} {name} 状态={status}")
    print(f"add ok id={row['条目号']} new_category={int(bool(new_cat))}")
    return 0


def cmd_lookup(root: Path, args) -> int:
    rows = load_entries(root)
    kw = _clean(args.kw)
    hits = []
    for row in rows:
        hay = "／".join(_clean(row.get(k)) for k in
                        ("专业审计", "专业审计细分", "业务分类", "审计事项", "事项说明"))
        if kw and kw in hay:
            hits.append(row)
    hits = hits[:max(1, args.limit)]
    lines = [f"# 审计事项字典查询：{kw}　命中 {len(hits)} 条（共 {len(rows)} 条目）", ""]
    for row in hits:
        lines.append(
            f"- `{row.get('条目号')}` {row.get('审计事项')}"
            f"｜{row.get('专业审计')}／{row.get('专业审计细分') or '—'}／{row.get('业务分类')}"
            f"｜{row.get('核验状态')}"
            + (f"｜说明：{row.get('事项说明')}" if row.get("事项说明") else ""))
    if not hits:
        lines.append("（未命中。字典是开放扩充的：确属本局新事项时用 dictionary.py add "
                     "--状态 本局扩展 --扩展说明 …，不要自造名目后不写说明。）")
    out = Path(root) / lib.DICT_DIR / f"查询_{kw or 'all'}_{datetime.now():%Y%m%dT%H%M%S}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    lib.log(root, f"dictionary.py lookup {kw} 命中={len(hits)} -> {out.name}")
    print(f"lookup hits={len(hits)} total={len(rows)} report=1")
    return 0


def plan_rows(root: Path, code: str) -> tuple[list[dict], list[dict], list[dict]]:
    """返回 (有字典条目的事项行, 未挂接的事项行, 字典索引缺失的引用)。"""
    from auditengine import ledger as ld
    items = ld.query_item(root, code)
    index = lib.dict_index(root)
    cited, blank, missing = [], [], []
    for it in items:
        ref = _clean(it.get("字典条目"))
        if not ref:
            blank.append(it)
            continue
        entry = index.get(ref)
        if entry is None:
            missing.append(it)
        else:
            cited.append((it, entry))
    return [{"item": it, "entry": e} for it, e in cited], blank, missing


def _prev_reference_map(path: Path) -> dict:
    """读现存参照表，取 条目号 -> (审计事项, 核验状态)。列序按表头固定八列。"""
    if not path.is_file():
        return {}
    out: dict[str, tuple[str, str]] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) != 8 or not cells[7]:
            continue
        pid = cells[7].strip("`").strip()
        if not re.fullmatch(r"DS-\d{4}", pid):
            continue          # 表头行与分隔行
        out[pid] = (cells[4], cells[6])
    return out


def _drift_rows(out_path: Path, cited: list[dict]) -> list[tuple]:
    """同号换事项的漂移行：与上一版参照表逐条比事项名与核验状态。

    这一步只能放在重生成时做——门禁手上只有"现在的字典"和"清单里的号"，
    两边都自洽的错引（号还在、指向换了）它无从发现，只有留下上一版快照可比。
    """
    prev = _prev_reference_map(out_path)
    drift = []
    for row in cited:
        entry, item = row["entry"], row["item"]
        pid = _clean(entry.get("条目号"))
        before = prev.get(pid)
        if not before:
            continue
        now_name = _clean(entry.get("审计事项"))
        now_status = _clean(entry.get("核验状态"))
        if before[0] != now_name or before[1] != now_status:
            drift.append((_clean(item.get("事项编号")), pid, before[0], now_name,
                          before[1], now_status))
    return drift


def cmd_plan(root: Path, args) -> int:
    cited, blank, missing = plan_rows(root, args.project)
    proj = lib.project_dir(root, args.project)
    lines = ["# 审计事项参照表", "",
             "> 本表由 `dictionary.py plan` 按事项清单的 `字典条目` 列生成，请勿手改；",
             "> 要改归类请改事项清单的引用列，再重跑本命令。", "",
             "| 事项编号 | 事项名称 | 专业审计 | 业务分类 | 审计事项 | 事项说明摘要 | 状态 | 引用条目 |",
             "|---|---|---|---|---|---|---|---|"]
    for row in cited:
        entry, item = row["entry"], row["item"]
        note = _clean(entry.get("事项说明"))[:40]
        lines.append(f"| {item.get('事项编号')} | {item.get('事项名称')} | "
                     f"{entry.get('专业审计')} | {entry.get('业务分类')} | "
                     f"{entry.get('审计事项')} | {note} | {entry.get('核验状态')} | "
                     f"`{entry.get('条目号')}` |")
    if blank:
        lines += ["", f"## 未挂接字典条目的事项（{len(blank)} 条）", ""]
        lines += [f"- {it.get('事项编号')} {it.get('事项名称')}" for it in blank]
        lines += ["", "挂接动作：`dictionary.py lookup --kw 关键词` 找到条目号后，"
                      "`ledger.py update --kind item --id SX-### --set 字典条目=DS-####`"
                      "（占位号照抄不得：`DS-####` 换成 lookup 给出的真实条目号，"
                      "`SX-###` 换成上面点名的事项编号）"]
    if missing:
        lines += ["", f"## 引用了不存在条目的事项（{len(missing)} 条，门禁会报 "
                      f"DICT_ENTRY_UNKNOWN）", ""]
        lines += [f"- {it.get('事项编号')} 引用 `{it.get('字典条目')}`" for it in missing]
    out = proj / "02_准备" / "审计事项参照表.md"
    drift = _drift_rows(out, cited)
    if drift:
        lines += ["", f"## 引用漂移（{len(drift)} 条）：同号，指向变了", "",
                  "| 事项编号 | 引用条目 | 原事项 | 现事项 | 原状态 | 现状态 |",
                  "|---|---|---|---|---|---|"]
        lines += [f"| {d[0]} | `{d[1]}` | {d[2]} | {d[3]} | {d[4]} | {d[5]} |" for d in drift]
        lines += ["", "字典被重新导入或重排号时会出现这一节：事项清单只存 `DS-####`，"
                      "号还在、指向换了，门禁查不出来（`DICT_ENTRY_UNKNOWN` 只认号存不存在）。",
                      "逐条确认后二选一：引用列改回指向原事项的那个号，或者承认新指向并在"
                      "备注里写明为什么换。不要把这一节手删掉——删了下次重生成还会回来，"
                      "中间那段时间没人知道引用是错的。"]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    lib.log(root, f"dictionary.py plan {args.project} 已挂接={len(cited)} "
                  f"未挂接={len(blank)} 错引={len(missing)} 引用漂移={len(drift)} -> {out}")
    print(f"plan cited={len(cited)} uncited={len(blank)} missing_ref={len(missing)} "
          f"drift={len(drift)}")
    return 2 if missing else (1 if (blank or drift) else 0)


def cmd_coverage(root: Path, args) -> int:
    from auditengine import ledger as ld
    entries, problems = lib.load_item_dict(root)
    items = ld.query_item(root, args.project)
    issues = ld.query_issue(root, args.project)
    index = lib.dict_index(root)
    used = [c for c in (index or {}) if any(
        _clean(r.get("字典条目")) == c for r in items + issues)]
    item_hit = sum(1 for it in items if _clean(it.get("字典条目")) in index)
    issue_hit = sum(1 for r in issues if _clean(r.get("字典条目")) in index)
    by_status: dict[str, int] = {}
    for row in entries:
        by_status[_clean(row.get("核验状态")) or "(空)"] = \
            by_status.get(_clean(row.get("核验状态")) or "(空)", 0) + 1
    lines = [f"# 事项字典覆盖率 {args.project}", "",
             f"- 生成时间：{_now()}",
             f"- 字典条目：{len(entries)}；状态分布："
             + "、".join(f"{k}={v}" for k, v in sorted(by_status.items())),
             f"- 字典自身问题：{len(problems)} 项" + ("" if not problems else
                                                    "（" + "；".join(problems[:3]) + "）"),
             f"- 事项清单 {len(items)} 条，其中有效挂接 {item_hit} 条",
             f"- 问题台账 {len(issues)} 条，其中有效挂接 {issue_hit} 条",
             f"- 被引用的条目数：{len(set(used))}"]
    if not entries:
        lines += ["", "> 字典尚无条目：署字典正式文本未到手是**预期状态**，"
                      "此时所有 DICT_* 门禁不评（规格 2026-10-28 §6）。"]
    out = (Path(root) / "_系统" / "日志" /
           f"dict_coverage_{args.project}_{datetime.now():%Y%m%dT%H%M%S}.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"coverage entries={len(entries)} items={len(items)} items_cited={item_hit} "
          f"issues={len(issues)} issues_cited={issue_hit}")
    if problems:
        print("coverage dict_problems=%d" % len(problems), file=sys.stderr)
        return 2
    return 0


def _norm_item_name(name: str) -> str:
    """归一化事项名，用于同义聚类：去"◆7.2 "这类序号前缀、去所有空白。

    只去序号与空白，不做近义改写——"投资控制不到位"与"投资管控不到位"是两回事，
    机器判成同义就会把使用者的判断替掉；那种情况让人在清单上看见差异就够了。
    """
    s = _clean(name)
    s = re.sub(r"^[◆■●○\s]*(?:\d+(?:\.\d+)*)?\s*", "", s)
    return re.sub(r"\s+", "", s)


def _citation_counts(root: Path) -> dict:
    """各条目号被多少条事项／问题引用——留哪一条要先看它是不是正在用。"""
    from auditengine import ledger as ld
    counts: dict[str, int] = {}
    projects = lib.read_csv(Path(root) / "_系统" / "项目台账.csv")
    for prow in projects:
        code = _clean(prow.get("项目编号"))
        if not code:
            continue
        for rows in (ld.query_item(root, code), ld.query_issue(root, code)):
            for r in rows:
                ref = _clean(r.get("字典条目"))
                if ref:
                    counts[ref] = counts.get(ref, 0) + 1
    return counts


def cmd_synonyms(root: Path, args) -> int:
    """同义条目候选清单：只列候选与判断材料，不合并、不改号、不删条。"""
    entries = load_entries(root)
    groups: dict[str, list[dict]] = {}
    for e in entries:
        key = _norm_item_name(_clean(e.get("审计事项")))
        if key:
            groups.setdefault(key, []).append(e)
    clusters = {k: v for k, v in groups.items() if len(v) > 1}
    # 同名但挂在不同 专业审计／业务分类 下，是字典层级设计的正常并列；
    # 同一个分类里出现两个同名条目才是真重复。混在一张清单里会让人逐组白看。
    tagged = []
    for key, members in clusters.items():
        paths = {(_clean(m.get("专业审计")), _clean(m.get("业务分类"))) for m in members}
        tagged.append((len(paths) != len(members), key, members))
    tagged.sort(key=lambda t: (not t[0], -len(t[2]), t[1]))
    dup_groups = sum(1 for t in tagged if t[0])
    print(f"synonyms entries={len(entries)} names={len(groups)} clusters={len(clusters)} "
          f"same_path_dupes={dup_groups}")
    if not clusters:
        return 0
    counts = _citation_counts(root)
    lines = [f"# 事项字典同义候选（{len(clusters)} 组，其中同分类重复 {dup_groups} 组）", "",
             "> 由 `dictionary.py synonyms` 生成，只出候选与判断材料：**不自动合并、不改条目号、不删条目**——",
             "> 自动合并等于替使用者决定哪一条是依据。归一只去了『◆7.2』这类序号前缀与空白，",
             "> 近义不同名（如『投资控制不到位』与『投资管控不到位』）不会被判成同义，需要人来看。", "",
             "> 标了【同分类重复】的组才是问题：同一个专业审计＋业务分类下有两个同名条目，",
             "> 组内具体是哪几条撞在同一分类上，行尾标了『同分类重名』。",
             "> 没标的是同名但分属不同分类（字典按 专业审计／业务分类 分层，这是设计使然），",
             "> 列出来是为了让人确认层级归得对，不是要合并。", "",
             "> 每组该留哪一条，看三样：`核验状态`（署字典转录／本局口径 优先于 网络转录待核）、",
             "> 有没有事项说明、以及『被引用』次数（正在用的号换了会让引用漂移）。", ""]
    for dup, key, members in tagged:
        lines.append(f"## {'【同分类重复】' if dup else ''}{key}（{len(members)} 条）")
        lines.append("")
        # 组里并非人人重复：8 条同名可能只有 2 条挂在同一个分类下。
        # 标到人头上，使用者才不用自己把八行两两比对。
        path_count: dict[tuple, int] = {}
        for m in members:
            pkey = (_clean(m.get("专业审计")), _clean(m.get("业务分类")))
            path_count[pkey] = path_count.get(pkey, 0) + 1
        for e in sorted(members, key=lambda r: _clean(r.get("条目号"))):
            pid = _clean(e.get("条目号"))
            clash = path_count[(_clean(e.get("专业审计")), _clean(e.get("业务分类")))] > 1
            lines.append(
                f"- `{pid}` {e.get('审计事项')}"
                f"｜{e.get('专业审计')}／{e.get('业务分类') or '—'}"
                f"｜{e.get('核验状态') or '(空)'}"
                f"｜说明：{'有' if _clean(e.get('事项说明')) else '无'}"
                f"｜被引用：{counts.get(pid, 0)} 次"
                + ("｜**同分类重名**" if clash else ""))
        lines.append("")
    out = (Path(root) / lib.DICT_DIR /
           f"同义候选_{datetime.now():%Y%m%dT%H%M%S}.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    lib.log(root, f"dictionary.py synonyms 条目={len(entries)} 组={len(clusters)} -> {out}")
    print("synonyms report=1")
    return 0


def cmd_aux(root: Path, args) -> int:
    """辅助词表（阶段、维度、关联方分类等）登记：只登记不校验，防与事项层混装。"""
    records = usable(read_source(args.xlsx or args.csv, args.sheet,
                                 args.name_col, args.desc_col))
    if not records:
        raise DictInputError("辅助词表源表读不出任何取值（列名选错或整列为空）")
    path = _paths(root)[1]
    rows = lib.read_csv(path, lib.AUX_HEADER) if path.is_file() else []
    seen = {(_clean(r.get("词表")), _clean(r.get("取值"))) for r in rows}
    digest = lib.sha256_of(args.xlsx or args.csv)
    added = 0
    for rec in records:
        value = _clean(rec.get(NAME_KEY))
        if not value or (args.词表, value) in seen:
            continue
        rows.append({"词表": args.词表, "取值": value,
                     "层级说明": _clean(rec.get("说明")), "核验状态": "本局口径",
                     "来源文件": Path(args.xlsx or args.csv).name, "源文件SHA256": digest})
        seen.add((args.词表, value))
        added += 1
    if store.is_switched("dict_aux"):
        store.replace_rows(root, "dict_aux", rows)
    else:
        lib.write_csv(path, rows, lib.AUX_HEADER)
    lib.log(root, f"dictionary.py aux 词表={args.词表} 新增={added} 合计={len(rows)}")
    print(f"aux ok added={added} total={len(rows)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="dictionary.py", description="audit item data dictionary")
    p.add_argument("--root", default=None, help="business root, default D:\\审计业务")
    sub = p.add_subparsers(dest="cmd", required=True)

    imp = sub.add_parser("import", help="transcribe a source table into a version file")
    src = imp.add_mutually_exclusive_group(required=True)
    src.add_argument("--xlsx")
    src.add_argument("--csv")
    imp.add_argument("--sheet", default=None)
    imp.add_argument("--name-col", required=True)
    imp.add_argument("--desc-col", default=None)
    imp.add_argument("--专业审计", required=True)
    imp.add_argument("--业务分类", required=True)
    imp.add_argument("--细分", default=None)
    imp.add_argument("--status", default="本局口径")
    imp.add_argument("--扩展说明", default=None)
    imp.add_argument("--source-doc", default="", help="来源文号，如 审办计发〔2010〕131号")
    imp.add_argument("--version-file", default="事项字典_本局口径.csv")
    imp.add_argument("--dry-run", action="store_true")

    add = sub.add_parser("add", help="add one item (local extension needs a reason)")
    add.add_argument("--专业审计", required=True)
    add.add_argument("--业务分类", required=True)
    add.add_argument("--细分", default=None)
    add.add_argument("--事项", required=True)
    add.add_argument("--说明", default=None)
    add.add_argument("--状态", default=None)
    add.add_argument("--扩展说明", default=None)
    add.add_argument("--新增分类", action="store_true")
    add.add_argument("--分类说明", default=None)
    add.add_argument("--source-doc", default="")
    add.add_argument("--version-file", default="事项字典_本局口径.csv")

    lk = sub.add_parser("lookup", help="find item names while drafting a plan")
    lk.add_argument("--kw", required=True)
    lk.add_argument("--limit", type=int, default=20)

    pl = sub.add_parser("plan", help="render the plan reference table")
    pl.add_argument("--project", required=True)

    cv = sub.add_parser("coverage", help="how much of the project cites the dictionary")
    cv.add_argument("--project", required=True)

    syn = sub.add_parser("synonyms", help="list same-name dictionary entries as merge candidates")

    ax = sub.add_parser("aux", help="register a non-item vocabulary (stages, dimensions)")
    src2 = ax.add_mutually_exclusive_group(required=True)
    src2.add_argument("--xlsx")
    src2.add_argument("--csv")
    ax.add_argument("--sheet", default=None)
    ax.add_argument("--name-col", required=True)
    ax.add_argument("--desc-col", default=None)
    ax.add_argument("--词表", required=True)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        root = lib.resolve_root(args.root)
    except lib.RootMissing as exc:
        print("error root missing; mount the business drive first", file=sys.stderr)
        print(_ascii(exc), file=sys.stderr)
        return 3
    handler = {"import": cmd_import, "add": cmd_add, "lookup": cmd_lookup,
               "plan": cmd_plan, "coverage": cmd_coverage, "aux": cmd_aux,
               "synonyms": cmd_synonyms}[args.cmd]
    # M5-②：只有**写**子命令开切库上下文。`lookup/plan/coverage/synonyms` 是读，
    # 让它们顺手建库、装载、再渲染一遍，等于把一条读命令变成一次写 ——
    # 半径必须和 M5-① 一样是画出来的（理由见 store.enabled 的文档）。
    write_tables = (["dict_item", "dict_category"] if args.cmd in ("import", "add")
                    else ["dict_aux"] if args.cmd == "aux" else [])
    try:
        with store.enabled(write_tables):
            return handler(root, args)
    except DictInputError as exc:
        print("error input", file=sys.stderr)
        print(_ascii(exc), file=sys.stderr)
        lib.log(root, f"dictionary.py {args.cmd} 输入有误：{exc}")
        return 4
    except (ValueError, OSError, store.StoreError, sqlite3.Error) as exc:
        print("error dict", file=sys.stderr)
        print(_ascii(exc), file=sys.stderr)
        lib.log(root, f"dictionary.py {args.cmd} 失败：{exc}")
        return 4


if __name__ == "__main__":
    sys.exit(main())
