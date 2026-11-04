# -*- coding: utf-8 -*-
"""双跑对齐装置（重构 M3）：同一份业务根，旧路（CSV 直接读）与新路（CSV→库→CSV）逐层比。

为什么删技能目录的唯一前置是它：M6 之后旧脚本副本没了，"行为没变"这件事再没有第二个
证人。所以本装置要比的不是"结果差不多"，而是四层各自独立 + 门禁结论等价：

  ① 表头逐字同序        —— 缺一列、多一列、换了顺序，各报各的
  ② 行集与编号          —— 缺行 / 多行 / **集合相同但顺序不同**（"顺延错位"就是这一类）
  ③ 逐字段字符串相等    —— 只做 None→"" 与日期归一，**金额不做数值归一**
  ④ 枚举值域            —— 旧路能写的值，新路不许"顺手改好"；两边违规集合必须相同
  ⑤ 门禁等价（最强一条）—— 同一个案子两臂各跑一次 gates，(code, level) 多重集相等且 rc 相等

字段对而门禁结论变，一样红；门禁没变但某列被"归一"过，也一样红。

输入两臂都是**副本**：源根只读，装置一律不往源根写任何东西（跑完还会复核源根没被动过）。
业务根实测 1.86 GB（`_分析工作` 就占 1.6 GB），所以只拷 `_系统/` 与被点名的项目目录，
其余部分不属于台账契约 —— 这不是省磁盘，是把"比什么"说清楚。

报告细节写文件（列名是中文，控制台是 GBK 代码页），stdout 只打 ASCII 摘要行：
`dual-run ok layer3=0 ...`。canary 的"点名到列"看的是报告文件，不是 stdout。

不恒绿的证明：环境变量 `AUDIT_DUAL_CANARY` 三取值
  `field:<列名>` —— 新路库里改一个值 ⇒ 第③层必须红且报告点名该列
  `seq`         —— 新路库里改一个业务编号 ⇒ 第②层必须红且点名该编号
  `gate:<码>`   —— 只从**新臂**的门禁结论里删掉该码那条 ⇒ 第⑤层必须红且点名该码
  三种都会把注入条数写进报告；注入数为 0 时装置判红（canary 没生效就是仪器坏了）。
"""
from __future__ import annotations

import argparse
import collections
import datetime as _dt
import os
import shutil
import sys
import tempfile
from pathlib import Path

from auditengine import csvstore, gates, lib

CANARY_ENV = "AUDIT_DUAL_CANARY"
# 每张表的业务编号列（②层的行键）。名字全部取自 lib 的表头常量，不在这里另起。
ID_COL = {"project": "项目编号", "item": "事项编号", "issue": "问题编号",
          "evidence": "证据编号", "dict_item": "条目号", "dict_category": "类别号",
          "dict_data_category": "编码"}
# dict_aux 没有单一业务编号：它的主键是 (词表, 取值) 二元组，行键另算（见 _row_key）
# 表 → (文件名, 表头)
PER_CASE = (("item", "事项清单.csv", lib.ITEM_HEADER),
            ("issue", "问题台账.csv", lib.ISSUE_HEADER),
            ("evidence", "证据台账.csv", lib.EVIDENCE_HEADER))
DICT_CASE = (("dict_category", f"{lib.DICT_DIR}/类别登记.csv", lib.CATEGORY_HEADER),
             ("dict_aux", f"{lib.DICT_DIR}/辅助词表.csv", lib.AUX_HEADER),
             ("dict_data_category", "_系统/资料类别编码.csv", lib.DATA_CATEGORY_HEADER))
# 三份的落点不一样：类别登记/辅助词表在 `_系统/数据字典/`（`lib.ensure_dict_skeleton`），
# 资料类别编码在 `_系统/`（`bootstrap` 播种）。第一版我用"文件名开头是不是事项字典"来猜目录，
# 结果两份字典被判成"文件缺席"——路径要写死在这张表里，由 smoke 跑出来说话，不许猜。
# dict_item 不在上面：它按 `事项字典_*.csv` 通配加载，版本文件可能有多份，
# 由 _compare_csv_arms 里的 glob 并集单独配对（只比默认那份会漏掉"新路把第二份压没了"）。
REPORT_NAME = "双跑报告.md"
LAYER_KEYS = ("layer1", "layer2", "layer3", "layer4", "layer5", "bom")


class DualRunError(Exception):
    """装置自身用不起来（源根缺文件、拷贝不出来、案子不存在）。退出码 2。"""


def _ascii(text) -> str:
    return str(text).encode("ascii", "backslashreplace").decode("ascii")


# ------------------------------------------------------------------------ 副本两臂

def case_dirs(src_root):
    """源根里的项目目录，按 `_系统/项目台账.csv` 的项目编号认。"""
    src_root = Path(src_root)
    roster = lib.read_csv(src_root / csvstore.PROJECT_FILE, lib.PROJECT_HEADER)
    out = {}
    for row in roster:
        code = row["项目编号"]
        found = [p for p in sorted(src_root.glob(f"{code}_*")) if p.is_dir()]
        if not found:
            raise DualRunError(
                f"源根里项目编号 {code} 没有对应目录（`{code}_*` glob 为空）；"
                "双跑要求案子和台账一致，不去猜哪个目录算它")
        out[code] = found[0]
    return out


def prepare(src_root, work, *, only_case=None):
    """把契约范围内的东西拷进 work/{old,new}，返回 ({臂名: 根}, {项目编号: 目录名})。

    拷的范围只有 `_系统/` 与台账登记的项目目录 —— 其余（`_分析工作` 1.6 GB 等）不在
    台账契约里，拷它们只会让装置慢且看不出更多东西。

    `only_case` **不缩小拷贝**，只缩小比较与门禁的范围。这不是省时间：`_系统/项目台账.csv`
    里有三个项目，只拷一个案子的话，新臂 import 时会在"台账有这个号、盘上没这个目录"上炸
    （真案 smoke 实测到 ValueError: 项目目录不存在：2026-101），而那既不是新路的缺陷也不是
    源根被改动，是装置自己造了一个源根里不存在的状态。两臂必须都是源根的完整副本。
    """
    src_root = Path(src_root)
    work = Path(work)
    cases = case_dirs(src_root)
    src_sys = src_root / "_系统"
    if not src_sys.is_dir():
        raise DualRunError(f"源根缺 `_系统/`：{src_sys}")
    if only_case and only_case not in cases:
        raise DualRunError(f"--case {only_case} 不在源根台账登记的项目里；"
                           f"已有：{', '.join(sorted(cases)) or '（空）'}")
    arms = {}
    for name in ("old", "new"):
        dst = work / name
        if dst.exists():
            shutil.rmtree(dst)
        (dst / "_系统").parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(src_sys, dst / "_系统")
        for code, cdir in cases.items():
            shutil.copytree(cdir, dst / cdir.name)
        arms[name] = dst
    return arms, cases


def snapshot_tree(root):
    """树指纹：相对路径 → (字节数, mtime_ns)。

    用 size+mtime 而不是内容哈希：这条判据要抓的是"装置往源根写了东西"，那个动作必然
    留下新的 mtime 或新的长度；哈希整棵树在 7 MB 的子树上也要 1 秒以上，而源根可能上 GB。
    上限说清楚：一个人工改写内容、又把 mtime 与长度都复原的动作，本判据看不见 ——
    那种事该由文件审计而不是双跑装置来抓。
    """
    root = Path(root)
    out = {}
    if not root.is_dir():
        return out
    for p in sorted(root.rglob("*")):
        if p.is_file():
            try:
                st = p.stat()
            except OSError as exc:                 # 并发别的进程正在写：报出来而不是忽略
                raise DualRunError(f"读 {p} 失败：{exc}")
            out[str(p.relative_to(root))] = (st.st_size, st.st_mtime_ns)
    return out


# ---------------------------------------------------------------------- 逐层比对

def _row_key(table, row):
    """行键：多数表是单个业务编号，`dict_aux` 的主键是 (词表, 取值) 二元组。"""
    if table == "dict_aux":
        return f"{row.get('词表', '')}+{row.get('取值', '')}"
    return row.get(ID_COL[table], "")


def compare_rowsets(old, new, table, rel, problems):
    """②：缺行 / 多行 / 集合相同但顺序不同，分别报。"""
    oids = [_row_key(table, r) for r in old]
    nids = [_row_key(table, r) for r in new]
    missing = [i for i in oids if i not in set(nids)]
    extra = [i for i in nids if i not in set(oids)]
    if missing:
        problems["layer2"].append(f"{rel}: 新路缺行 {missing[:8]}（共 {len(missing)}）")
    if extra:
        problems["layer2"].append(f"{rel}: 新路多行 {extra[:8]}（共 {len(extra)}）")
    if not missing and not extra and oids != nids:
        problems["layer2"].append(
            f"{rel}: 行集相同但**顺序不同**（顺延错位）；旧序前 8={oids[:8]} "
            f"新序前 8={nids[:8]}")
    return set(oids) & set(nids)


def _norm(value):
    if value is None:
        return ""
    text = str(value)
    return text


def compare_fields(old, new, table, common, header, rel, problems):
    """③：逐字段字符串相等。金额一律不归一 —— `"2.3万"` 与 `"23000"` 必须报差。"""
    by_o = {_row_key(table, r): r for r in old}
    by_n = {_row_key(table, r): r for r in new}
    bad = 0
    for ident in sorted(common):
        for col in header:
            a, b = _norm(by_o[ident].get(col, "")), _norm(by_n[ident].get(col, ""))
            if a == b:
                continue
            if _both_dates(a, b):        # 只在这一处放宽：同一个日期的两种写法
                continue
            problems["layer3"].append(
                f"{rel}: {table} {ident} 列「{col}」旧={a!r} 新={b!r}")
            bad += 1
    return bad


def _both_dates(a, b):
    """唯一的归一：ISO 与带分隔符的同一天视为相等。金额、编号、文本一律不归一。"""
    for text in (a, b):
        if not isinstance(text, str) or not text.strip():
            return False
    try:
        return _as_date(a) is not None and _as_date(a) == _as_date(b)
    except Exception:
        return False


def _as_date(value):
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y年%m月%d日"):
        try:
            return _dt.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def enum_violations(rows, header, table):
    """④用的违规集合：哪些 (行键, 列, 值) 落在 ENUMS 值域外。

    ENUMS 的 17 个键里有 16 个直接就是列名，第 17 个 `类别层级` 不是 —— 它管的是
    `dict_category.层级` 那一列（实测：把 ENUMS 键与八张表头求差，只剩它一个）。
    这里显式接上，否则"新路把越界的层级悄悄改好"就落在判据外面。
    """
    alias = {"类别层级": "层级"} if table == "dict_category" else {}
    out = []
    for r in rows:
        for col in header:
            key = alias.get(col, col)
            if key not in lib.ENUMS:
                continue
            val = _norm(r.get(col, ""))
            if val and val not in lib.ENUMS[key]:
                out.append((_row_key(table, r), col, val))
    return out


def compare_enums(old, new, table, header, rel, problems):
    a = collections.Counter(enum_violations(old, header, table))
    b = collections.Counter(enum_violations(new, header, table))
    if a != b:
        only_old = sorted((a - b).elements())
        only_new = sorted((b - a).elements())
        problems["layer4"].append(
            f"{rel}: 枚举违规集合不等 只旧={only_old} 只新={only_new}"
            "（新路把越界值『顺手改好』也算不等）")


def findings_multiset(root, code):
    fs = gates.run_all(root, code)
    return collections.Counter((f.code, f.level) for f in fs), gates.exit_code(fs), fs


def compare_gates(cases, arms, problems, *, drop_from_new=None):
    """⑤：同一个案子，旧臂 CSV 与新臂导出 CSV 各跑一次门禁，(code, level) 多重集必须相等。"""
    injected = 0
    for code in sorted(cases):
        old_ms, old_rc, _old_fs = findings_multiset(arms["old"], code)
        new_ms, new_rc, new_fs = findings_multiset(arms["new"], code)
        if drop_from_new:
            victim = (drop_from_new, None)
            hits = [k for k in new_ms if k[0] == drop_from_new]
            if hits:
                lvl = hits[0][1]
                injected += new_ms[(drop_from_new, lvl)]
                del new_ms[(drop_from_new, lvl)]
            else:
                problems["layer5"].append(
                    f"{code}: canary gate:{drop_from_new} 在新臂结论里找不到该码"
                    " ⇒ 注入没生效，仪器坏了")
                injected += 0
        if old_ms != new_ms:
            only_old = sorted((old_ms - new_ms).elements())
            only_new = sorted((new_ms - old_ms).elements())
            problems["layer5"].append(
                f"{code}: 门禁结论不等 只旧={only_old} 只新={only_new}")
        if old_rc != new_rc:
            problems["layer5"].append(f"{code}: 退出码不等 旧={old_rc} 新={new_rc}")
    return injected


# -------------------------------------------------------------------------- 总入口

def run(src_root, *, work=None, only_case=None, canary=None):
    """跑一次双跑；返回 `(rc, payload)`。rc=0 对齐 / 1 有差 / 2 装置用不起来。

    payload 里给的是**结构化读数**（每层几条、报告落在哪、注入了几条），不是让调用方
    去解析报告文本 —— 让 CLI 从 markdown 里数标题就是我上一版写的错东西。
    """
    src_root = Path(src_root)
    work = Path(work) if work else Path(tempfile.mkdtemp(prefix="audit_dualrun_"))
    work.mkdir(parents=True, exist_ok=True)
    canary = canary if canary is not None else os.environ.get(CANARY_ENV, "")
    problems = {k: [] for k in LAYER_KEYS}
    arms, cases, before, compared = {}, {}, {}, []
    injected = 0
    try:
        arms, cases = prepare(src_root, work, only_case=only_case)
        # 源根只读的证明范围 = 被拷的那棵子树（`_系统/` + 各案目录，实测约 7 MB）。
        # 不整根扫：真实业务根 1.86 GB，其中 `_分析工作` 就占 1.6 GB，扫两遍的代价买不到
        # 新东西 —— 装置唯一会写进去的路径只有它自己拷过的那些。
        before = _snapshot_src_subset(src_root, cases)
        # 新臂：CSV → 库 → CSV（旧臂一个字都不动）
        csvstore.import_csv(arms["new"], replace=True)
        injected += _apply_canary(arms["new"], canary)
        csvstore.export_csv(arms["new"])
        scope = {only_case: cases[only_case]} if only_case else cases
        compared = _compare_csv_arms(arms, scope, problems)
        drop_gate = canary[5:] if canary.startswith("gate:") else None
        injected += compare_gates(scope, arms, problems, drop_from_new=drop_gate)
        _compare_bom(arms, problems)
        if canary and injected == 0 and not canary.startswith("gate:"):
            problems["layer5"].append(
                f"canary {canary!r} 注入数=0 ⇒ 装置没真的改变任何东西，本轮的绿不可信")
    except (DualRunError, csvstore.StoreError):
        raise
    finally:
        report = _render(work, problems, cases, canary, injected, arms, compared)
    counts = {k: len(problems[k]) for k in LAYER_KEYS}
    after = _snapshot_src_subset(src_root, cases)
    if not before:
        # 空指纹不是一次"没发现改动"的检查，是一次什么都没看的检查
        raise DualRunError("源根子树指纹为空 —— 装置没能建立'跑之前是什么状态'的基线")
    source_write = after != before
    if source_write:
        changed = sorted({k for k in set(before) | set(after)
                          if before.get(k) != after.get(k)})
        counts["source_write"] = len(changed)
        (work / REPORT_NAME).write_text(
            report + "\n\n## 源根被装置改动过（硬约束破坏）\n"
            + "\n".join(f"- {c}" for c in changed[:40]) + "\n", encoding="utf-8")
    bad = any(counts[k] for k in LAYER_KEYS) or source_write
    scope_cases = sorted([only_case] if only_case else cases)
    return (1 if bad else 0), {"report": report, "counts": counts, "work": str(work),
                               "canary": canary, "injected": injected,
                               "cases": scope_cases, "compared": sorted(compared),
                               "source_write": source_write}


def _snapshot_src_subset(src_root, cases):
    """源根里"被装置拷过的那部分"的指纹：`_系统/` + 每个案目录。"""
    out = {}
    roots = [Path(src_root) / "_系统"] + [p for p in cases.values()]
    for base in roots:
        for key, size in snapshot_tree(base).items():
            out[str(base.name) + "/" + key if base.name != "_系统" else key] = size
    return out


def _apply_canary(new_root, canary):
    """注入点：只改**新臂的库**（field/seq），或只改新臂的门禁结论（gate，在比较处注入）。

    返回注入条数；调用方要求它非零，否则"红过一次"这件事是假的。
    """
    if not canary or canary.startswith("gate:"):
        return 0
    conn = csvstore.db.connect(new_root)
    try:
        if canary.startswith("field:"):
            col = canary.split(":", 1)[1]
            table = _table_of_column(col)
            cur = conn.execute(
                'UPDATE %s SET "%s"=? WHERE row_no = (SELECT MIN(row_no) FROM %s)'
                % (table, col, table), (f"{col}·canary",))
            conn.commit()
            return cur.rowcount
        if canary == "seq":
            # 改 **evidence.证据编号**，不改 item.事项编号：后者是 issue.来源事项 的
            # 外键目标，改名会先撞 FOREIGN KEY（smoke 实测到），那条红判的就不是编号
            # 顺延而是引用完整性了。evidence 是链条末端，没有别的表引用它的编号。
            row = conn.execute(
                'SELECT project_code, "证据编号" FROM evidence ORDER BY row_no LIMIT 1'
            ).fetchone()
            if row is None:
                return 0
            cur = conn.execute('UPDATE evidence SET "证据编号"=? WHERE project_code=? '
                               'AND "证据编号"=?', ("ZJ-900", row[0], row[1]))
            conn.commit()
            return cur.rowcount
        raise DualRunError(f"不认识的 canary：{canary!r}；可用 field:<列> / seq / gate:<码>")
    finally:
        conn.close()


def _table_of_column(col):
    for table, header in (("project", lib.PROJECT_HEADER), ("item", lib.ITEM_HEADER),
                          ("issue", lib.ISSUE_HEADER), ("evidence", lib.EVIDENCE_HEADER),
                          ("dict_item", lib.ITEM_DICT_HEADER)):
        if col in header:
            return table
    raise DualRunError(f"canary 指的列 {col!r} 不在任何表头里")


def _compare_csv_arms(arms, cases, problems):
    """①②③④：旧臂的 CSV 与新臂导出的 CSV 对比（路径按同一套定位算，不各写一份）。"""
    pairs = [(lib.PROJECT_HEADER, "project",
              arms["old"] / csvstore.PROJECT_FILE, arms["new"] / csvstore.PROJECT_FILE,
              str(csvstore.PROJECT_FILE))]
    for code in sorted(cases):
        cdir = cases[code].name
        for table, filename, header in PER_CASE:
            pairs.append((header, table, arms["old"] / cdir / filename,
                          arms["new"] / cdir / filename, f"{cdir}/{filename}"))
    for table, rel, header in DICT_CASE:
        pairs.append((header, table, arms["old"] / rel, arms["new"] / rel, rel))
    # 事项字典是**通配**加载的（lib.ITEM_DICT_GLOB），版本文件可以有 N 份；
    # 只比默认那一份会漏掉"新路把第二份版本文件压没了"这类事故。取两臂文件名的并集。
    names = {p.name for p in lib.item_dict_files(arms["old"])}
    names |= {p.name for p in lib.item_dict_files(arms["new"])}
    for name in sorted(names):
        pairs.append((lib.ITEM_DICT_HEADER, "dict_item",
                      arms["old"] / lib.DICT_DIR / name,
                      arms["new"] / lib.DICT_DIR / name,
                      f"{lib.DICT_DIR}/{name}"))
    for header, table, old_p, new_p, rel in pairs:
        _compare_file(table, header, old_p, new_p, rel.replace("\\", "/"), problems)
    # 把"到底比了哪些文件"交出去：一条什么都不比的判据，和一条全对的判据，
    # 在 counts 全 0 的时候长得一模一样。调用方要能看见前者不存在。
    return [p[4].replace("\\", "/") for p in pairs]


def _first_line(path):
    """表头**按原始行**比，不比解析结果。

    两版都不是 lib 表头但彼此相等 —— 那也是要对齐的状态（旧路怎么读，新路就得怎么读）；
    而解析后再比会把"BOM 差异""引号差异"抹平，那正是逐字节判据要看的东西。
    """
    if not path.is_file():
        return None
    with path.open(encoding="utf-8-sig", newline="") as fh:
        for line in fh:
            return line.rstrip("\r\n")
    return ""          # 连表头都没有的空文件


def _compare_file(table, header, old_p, new_p, rel, problems):
    if not old_p.is_file() or not new_p.is_file():
        problems["layer2"].append(
            f"{rel}: 文件缺席 旧臂={old_p.is_file()} 新臂={new_p.is_file()}")
        return
    oh, nh = _first_line(old_p), _first_line(new_p)
    if oh != nh:
        problems["layer1"].append(f"{rel}: 表头逐字不等\n  旧: {oh}\n  新: {nh}")
        return
    old = lib.read_csv(old_p, header)
    new = lib.read_csv(new_p, header)
    common = compare_rowsets(old, new, table, rel, problems)
    compare_fields(old, new, table, common, header, rel, problems)
    compare_enums(old, new, table, header, rel, problems)


def _compare_bom(arms, problems):
    """字节层单独断言：导出的每张 CSV 仍以 utf-8-sig 起头（不参与文本 diff）。"""
    for root, tag in ((arms["old"], "old"), (arms["new"], "new")):
        for p in sorted(root.rglob("*.csv")):
            head = p.read_bytes()[:3]
            if head != b"\xef\xbb\xbf":
                problems["bom"].append(
                    f"{tag}: {p.name} 前 3 字节不是 ef bb bf，而是 {ascii(head)}")


def _render(work, problems, cases, canary, injected, arms, compared=()):
    """报告落盘。两臂还没建起来时（prepare 就拒了）也要能出报告，不能 KeyError 盖住真错。"""
    lines = ["# 双跑报告", "",
             f"案件：{', '.join(sorted(cases)) or '（无）'}",
             f"canary：{canary or '（无）'}  注入数：{injected}",
             "两臂根目录：" + (f"{arms['old']} / {arms['new']}" if arms else "（未建立）"),
             f"比对文件数：{len(compared)}", ""]
    if compared:
        lines.append("## 比对了哪些文件")
        lines.extend(f"- {c}" for c in sorted(compared))
        lines.append("")
    for key in LAYER_KEYS:
        head = f"## {key}（{len(problems[key])} 项）"
        lines.append(head)
        lines.extend(problems[key][:40] or ["干净"])
        if len(problems[key]) > 40:
            lines.append(f"…另有 {len(problems[key]) - 40} 项")
        lines.append("")
    text = "\n".join(lines)
    (Path(work) / REPORT_NAME).write_text(text + "\n", encoding="utf-8")
    return text


# ---------------------------------------------------------------------------- CLI

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="audit engine dual-run")
    parser.add_argument("--root", default=None, help="source business root (read only)")
    parser.add_argument("--work", default="", help="where to put the two copies")
    parser.add_argument("--case", default=None, help="one project code only")
    parser.add_argument("--canary", default=None,
                        help=f"override {CANARY_ENV}: field:COL / seq / gate:CODE")
    args = parser.parse_args(argv)
    try:
        src = lib.resolve_root(args.root)
        rc, payload = run(src, work=args.work or None, only_case=args.case,
                          canary=args.canary)
    except lib.RootMissing as exc:
        p = lib.report_error(exc, args.root)
        print(f"error: business root missing; detail={p.name}", file=sys.stderr)
        return 3
    except (DualRunError, csvstore.StoreError, ValueError, lib.HeaderError) as exc:
        print(f"error: dual-run unusable; detail={_ascii(exc)}", file=sys.stderr)
        return 2
    counts = payload["counts"]
    for key in LAYER_KEYS:
        print("dual-run %s %s=%d" % ("ok" if not counts[key] else "DIFF", key,
                                     counts[key]))
    print("dual-run %s source_write=%d" % ("ok" if not payload["source_write"] else "DIFF",
                                           int(payload["source_write"])))
    print("dual-run cases=%d injected=%d report=%s" % (
        len(payload["cases"]), payload["injected"],
        _ascii(Path(payload["work"]) / REPORT_NAME)))
    return rc
