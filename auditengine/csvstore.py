# -*- coding: utf-8 -*-
"""整库导入 / 导出：CSV 是来源，SQLite 是它的投影（重构 M4-②）。

定位（spec §5 / 计划 M4）：M4~M5 期间**旧 CSV 路仍是唯一写路径**。本模块只做两件事——
`import-csv` 只读 CSV、只写库；`export` 只读库、只写 CSV。export 存在的唯一理由是把
"逐字节相等"从一句承诺变成一条能跑的判据：M3 的双跑装置拿 `export` 的产物当"新路"，
M5 每切一个能力都要它导回来的字节与切之前一致。

为什么不顺手支持"库 → 库"的增量同步：那会让 CSV 与库两边都能写，正是本次重构要消灭的
"两个真相"。导入因此是**整体重载**语义，且库里已有别的写者留下的痕迹时直接拒绝。

三处口径是从旧路借的，不是新发明的：
  * 路径解析全部走 `ledger._item_path/_issue_path/_evidence_path`。import/export 若各写
    一份"这个项目目录在哪"，两边就会分家——有用例专门见证这一点（paths_come_from_ledger）。
  * 发号种子用 `lib.next_id` / `lib.next_project_code` 本身算出来再存数字，不另写一份
    取最大值的正则。两处各数一遍迟早会漂，而漂的后果是"新库发号与旧路撞号"。
  * 空串的语义：CSV 层没有 NULL/空串之分（见 test_csv_layer_fidelity），所以除两类
    "链接列"外一律存空串。链接列（`issue.来源事项`、`evidence.问题编号`）把空串存成
    NULL —— 这不是美化：SQLite 的复合外键只要有一列是 NULL 就不检查，于是"还没挂上"
    与"挂到一个不存在的编号上"才分得开。前者是实务常态（实测 `2026-100` 就有先挂
    DG-001 后成文的情形），后者必须被外键拒掉。导出时 NULL 由 csv 模块写成空串
    （实测 `csv.writer` 对 None 写空字段），往返因此是逐字节的。

退出码沿用引擎实测集 {0,3,4}，不新增：0 成功；3 业务根不存在；4 被拒绝（缺源文件、
库里已有别的写者、键冲突、表头不符）。成功路径的 stdout 只打 ASCII —— 本机控制台是
GBK 代码页，`tests/engine/test_ascii_streams.py` 会因一句中文 print 而红。
"""
from __future__ import annotations

import argparse
import hashlib
import sqlite3
import sys
from pathlib import Path

from auditengine import db, lib, ledger

PROJECT_FILE = Path("_系统") / "项目台账.csv"
ID_COLUMN = {"item": "事项编号", "issue": "问题编号", "evidence": "证据编号"}
PREFIX_BY_TABLE = {"item": "SX", "issue": "WT", "evidence": "ZJ"}
# 表头里哪几列是"链接列"：空串存 NULL，见模块文档
LINK_COLS = {"issue": ("来源事项",), "evidence": ("问题编号",)}

PER_PROJECT = (
    ("item", lib.ITEM_HEADER, "_item_path"),
    ("issue", lib.ISSUE_HEADER, "_issue_path"),
    ("evidence", lib.EVIDENCE_HEADER, "_evidence_path"),
)


def _ledger_path(which, root, code):
    """路径解析的**唯一入口**：按名字取 ledger 现在挂着的函数。

    为什么不把函数对象直接抄进上面的常量表：
      1. 旧路改了项目目录的定位规则，本模块要立刻跟着变，不能留一份编译期的副本；
      2. 用例可以把 `ledger.__dict__` 里那个名字换掉来见证"真的走了它"（对象抄进常量表
         之后换不动，那条判据就成了恒假断言 —— 我第一版就是这么写的）。
    """
    return getattr(ledger, which)(root, code)

DICT_SINGLE = (
    ("dict_category", lib.CATEGORY_HEADER, ("_系统", "数据字典", "类别登记.csv")),
    ("dict_aux", lib.AUX_HEADER, ("_系统", "数据字典", "辅助词表.csv")),
    ("dict_data_category", lib.DATA_CATEGORY_HEADER, ("_系统", "资料类别编码.csv")),
)
# 删除顺序：子表先、母表后，否则 ON DELETE RESTRICT 会把清理本身挡下来
DELETE_ORDER = ("evidence", "issue", "item", "project",
                "dict_item", "dict_category", "dict_aux", "dict_data_category",
                "id_seq", "project_seq")
# 这三张不是导入目标（底稿/报告/复核来自盘上扫描与事后追记），但它们引用 project，
# 所以整体重载前必须确认它们是空的 —— 否则删项目行会留下指向空号的索引，而 RESTRICT
# 只报一句 "FOREIGN KEY constraint failed"，看不出是谁在挡。
GUARD_TABLES = ("workpaper", "report_doc", "issue_review")


class StoreError(Exception):
    """可预期的拒绝：缺源文件、库里已有别的写者留下的数据、非法文件名。"""


# ------------------------------------------------------------------ 行 <-> 列 拼装

def _quote(cols):
    return ", ".join('"%s"' % c for c in cols)


def _cols_for(header, *, project_code=False, src_file=False):
    """表的插入列顺序，必须与 0001_ledger.sql 的列顺序一致（漂移闸按顺序比）。"""
    cols = ["project_code"] if project_code else []
    cols += list(header)
    if src_file:
        cols.append("src_file")
    cols.append("row_no")
    return cols


def _row(header, rec, *, project_code=None, src_file=None, row_no=0, table=None):
    vals = []
    if project_code is not None:
        vals.append(project_code)
    links = LINK_COLS.get(table, ())
    for col in header:
        v = rec.get(col, "")
        if v == "" and col in links:
            v = None            # 链接列：空 = 还没挂上，不是挂到空字符串上
        vals.append(v)
    if src_file is not None:
        vals.append(src_file)
    vals.append(row_no)
    return tuple(vals)


def _insert(conn, table, cols, rows):
    conn.executemany(
        f"INSERT INTO {table} ({_quote(cols)}) "
        f"VALUES ({', '.join('?' for _ in cols)})", rows)


def _read(path: Path, header, *, required=True):
    if not path.is_file():
        if required:
            raise StoreError(
                f"缺少来源文件：{path}；导入不把『文件不存在』当成『零行数据』，"
                "否则台账被误删也会被读成『这个案子没有问题』")
        return []
    return lib.read_csv(path, header)


def _safe_src_name(name, where):
    """src_file 会被拼成导出路径，必须是裸文件名。

    不校验的后果不是难看而是越界写文件：一条被手工改过的库行就能把 CSV 写到业务根之外。
    """
    raw = (name or "").strip()
    if not raw or Path(raw).name != raw or raw in (".", ".."):
        raise StoreError(f"{where} 的来源文件名不是裸文件名：{name!r}")
    return raw


# ------------------------------------------------------------------ 同步状态（M5-③）
#
# 这一节存在的唯一理由：**export 是整批渲染**。它写到的每一份文件，只要库里的内容比盘上旧，
# 就会被写回旧内容 —— 2026-11-06 实测到两种，都不是设想：
#   同表：新路写一行 → 旧路原地改另一行的值（行数没变）→ 新路再写一行时把那次的改动抹掉。
#   跨表：改的是 事项清单.csv，动手的却是一次 `dict add`。
# 所以"库现在代表盘吗"必须是**查得出来**的事实，而不是"最近一次是我写的"这种推测。
# 推测挡不住原地改值（行数比对挡不住，内容指纹才挡得住），这正是 N105 收不了口的原因。

def _fingerprint(path: Path) -> str:
    """盘上现状的摘要；文件不在就是空串 —— "不在"也是一种要参与比对的状态。"""
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""


def sync_scopes(root, codes=None) -> dict:
    """`{逻辑键: 路径}` —— import 会读、export 会写的那批 CSV，**两边共用这一份枚举**。

    为什么必须共用：漂移检查的强度等于"两边口径重合的那部分"。若 export 认为自己还写了
    某份文件而记账侧不知道它，那份文件就永远查不出漂移 —— 覆盖恰恰就发生在这种缝隙里。
    所以新增一类文件时只准改这里一次。

    案号那三个文件**不管盘上有没有都占一个键**：required 文件被删是漂移（下一次写先重载，
    重载当场被导入侧拒掉），不能因为"算不出来"就从比对里消失。字典版本文件按通配合并，
    它的键只能来自盘上现有的文件名 —— 这与 `lib.load_item_dict` / export 的并集口径一致。

    `codes` 只收窄"哪几个案号"，`project` 与字典那些永远在里面：`import_csv` / `export_csv`
    带 `--project` 时动的正是这一组，`record_sync` 用同一个参数记账 —— 一个记窄一个记宽
    的话，窄的那侧会把没写过的文件说成已同步，下一次整批渲染就成了覆盖。
    """
    root = Path(root)
    out = {}
    pfile = root / PROJECT_FILE
    out["project"] = pfile
    if pfile.is_file():
        try:
            rows = lib.read_csv(pfile, lib.PROJECT_HEADER)
        except lib.HeaderError:
            rows = []          # 表头还没迁：让重载那侧去报，不在这里替它猜案号
    else:
        rows = []
    roster = [r["项目编号"] for r in rows]
    if codes is not None:
        roster = [c for c in roster if c in set(codes)]
    for code in roster:
        for table, _header, which in PER_PROJECT:
            try:
                path = _ledger_path(which, root, code)
            except ValueError:
                continue                      # 案目录都不在：重载那侧会报"缺骨架"
            out[f"{table}:{code}"] = path
    for path in lib.item_dict_files(root):
        out[f"dict_item:{path.name}"] = path
    for table, _header, rel in DICT_SINGLE:
        out[table] = root.joinpath(*rel)
    return out


def recorded_state(conn) -> dict:
    return {r[0]: r[1] for r in conn.execute(
        "SELECT scope, fingerprint FROM load_state")}


def _rel_to(path: Path, root: Path) -> str:
    """记账用的相对路径（正斜杠）。用例会把 `_ledger_path` 换成别的实现，
    拿回来的路径未必在 root 底下 —— 那种情况下记绝对路径，不假装它不在。
    """
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def drift_scopes(conn, root, codes=None) -> list:
    """盘上现状与库里记账不一致的键，排序返回；空 = 库确实代表盘。

    两个方向都算：键在枚举里而账上没有（新增案卷、新增字典版本文件、或账被人为删过）、
    账上有而摘要对不上（原地改值、整行被改、被删）。只判"账上有的"会漏掉前者。
    """
    want = sync_scopes(root, codes)
    have = recorded_state(conn)
    return sorted(k for k, path in want.items()
                  if have.get(k, _ABSENT) != _fingerprint(path))


_ABSENT = object()     # "账上根本没这个键"必须与"记了但盘上文件不存在"（摘要空串）区分开


def record_sync(conn, root, codes=None) -> None:
    """把盘上现状写成"库与盘一致"的那份账；与调用方的数据写在**同一个事务**里。

    同事务不是讲究：写库失败回滚而账却记成了"已同步"，下一次写就会跳过重载 ——
    那等于用一个假账本把覆盖的门重新打开。
    """
    from auditengine import chain          # 延迟 import：时间戳形状只准有一份实现

    root = Path(root)
    want = sync_scopes(root, codes)
    stamp = chain._stamp()
    if codes is None:
        conn.execute("DELETE FROM load_state")      # 整本重写：连消失的案号那几行也不留
    elif want:
        conn.execute("DELETE FROM load_state WHERE scope IN (%s)"
                     % ",".join("?" * len(want)), tuple(want))
    for scope, path in sorted(want.items()):
        conn.execute("INSERT INTO load_state (scope, file, fingerprint, synced_at) "
                     "VALUES (?,?,?,?)",
                     (scope, _rel_to(path, root), _fingerprint(path), stamp))


# --------------------------------------------------------------------------- 导入

def import_csv(root, *, replace=False, only_project=None):
    """把业务根下的台账 CSV 整体灌进 `_系统/台账.db`；返回 {名字: 计数} 报告。"""
    root = Path(root)
    conn = db.connect(root)
    try:
        db.migrate(conn)
        _check_reusable(conn, replace=replace)
        if replace:
            _wipe(conn)
        codes = _import_projects(conn, root)
        if only_project:
            if only_project not in codes:
                raise StoreError(
                    f"--project {only_project} 不在 _系统/项目台账.csv 里；"
                    f"已有：{', '.join(sorted(codes)) or '（空）'}")
            codes = [only_project]
        report = {"project": len(codes)}
        report.update(_import_ledgers(conn, root, codes))
        report.update(_import_dict(conn, root))
        seed_sequences(conn, codes if only_project else None)
        record_sync(conn, root, codes=(codes if only_project else None))
        conn.commit()
        lib.log(root, f"import-csv 表数={len(report)} 项目数={report['project']} "
                      f"replace={int(replace)}")
        return report
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _check_reusable(conn, *, replace):
    if not replace:
        if conn.execute("SELECT COUNT(*) FROM project").fetchone()[0]:
            raise StoreError("台账库已有数据（project 非空）；确认要整体重载请加 --replace")
        return
    busy = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in GUARD_TABLES}
    busy = {t: n for t, n in busy.items() if n}
    if busy:
        raise StoreError(
            "库里已有非导入来源的行 "
            + "、".join(f"{t}={n}" for t, n in sorted(busy.items()))
            + "；整体重载会删掉 project/item/issue，留下指向空号的底稿/报告索引。"
              "这三张表不由导入维护，所以这里拒绝，不替你猜。")


def _wipe(conn):
    for table in DELETE_ORDER:
        conn.execute(f"DELETE FROM {table}")


def _import_projects(conn, root):
    rows = _read(root / PROJECT_FILE, lib.PROJECT_HEADER)
    _insert(conn, "project", _cols_for(lib.PROJECT_HEADER),
            [_row(lib.PROJECT_HEADER, r, row_no=i) for i, r in enumerate(rows)])
    return [r["项目编号"] for r in rows]


def _import_ledgers(conn, root, codes):
    out = {}
    for table, header, which in PER_PROJECT:
        cols = _cols_for(header, project_code=True)
        n = 0
        for code in codes:
            path = _ledger_path(which, root, code)
            if not path.is_file():
                raise StoreError(
                    f"项目 {code} 缺 {path.name}（{path}）；"
                    "先跑 engine project 补骨架 —— 导入不在这里替它造目录")
            rows = lib.read_csv(path, header)
            _insert(conn, table, cols,
                    [_row(header, r, project_code=code, row_no=i, table=table)
                     for i, r in enumerate(rows)])
            n += len(rows)
        out[table] = n
    return out


def _import_dict(conn, root):
    out = {}
    total = 0
    files = lib.item_dict_files(root)
    cols = _cols_for(lib.ITEM_DICT_HEADER, src_file=True)
    for path in files:
        rows = lib.read_csv(path, lib.ITEM_DICT_HEADER)
        name = _safe_src_name(path.name, str(path))
        _insert(conn, "dict_item", cols,
                [_row(lib.ITEM_DICT_HEADER, r, src_file=name, row_no=i)
                 for i, r in enumerate(rows)])
        total += len(rows)
    out["dict_item"] = total
    out["dict_item_files"] = len(files)
    for table, header, rel in DICT_SINGLE:
        rows = _read(root.joinpath(*rel), header)
        _insert(conn, table, _cols_for(header),
                [_row(header, r, row_no=i) for i, r in enumerate(rows)])
        out[table] = len(rows)
    return out


def seed_sequences(conn, limit_codes=None):
    """把发号器推到"旧路下一步会发的号"上，两边不会撞。

    数法不自己写：调 `lib.next_id` / `lib.next_project_code` 拿到旧路将要发出的**字符串**，
    再取其中的数字。这样"取最大值 +1"只有一份实现，改规则时新库跟着变。

    只播 SX/WT/ZJ 三类：DG/BG 由底稿、报告文件的扫描结果决定（workpaper/report_doc 表），
    那不是 import-csv 的职责，留到 M5 与扫描一起做，宁可少播也不要播错。
    """
    where = ""
    args = ()
    if limit_codes is not None:
        where = " WHERE project_code IN (%s)" % ", ".join("?" for _ in limit_codes)
        args = tuple(limit_codes)
    for table, prefix in PREFIX_BY_TABLE.items():
        col = ID_COLUMN[table]
        for (code,) in conn.execute(
                f'SELECT DISTINCT project_code FROM {table}{where}', args).fetchall():
            have = [r[0] for r in conn.execute(
                f'SELECT "{col}" FROM {table} WHERE project_code=?', (code,))]
            conn.execute(
                "INSERT INTO id_seq (project_code, kind, next) VALUES (?,?,?)",
                (code, prefix, int(lib.next_id(have, prefix).split("-")[1])))
    for (year,) in conn.execute(
            'SELECT DISTINCT "年度" FROM project WHERE "年度" <> ""').fetchall():
        have = [r[0] for r in conn.execute(
            'SELECT "项目编号" FROM project WHERE "项目编号" LIKE ?', (f"{year}-%",))]
        conn.execute("INSERT INTO project_seq (year, next) VALUES (?,?)",
                     (year, int(lib.next_project_code(have, year).split("-")[1])))


# --------------------------------------------------------------------------- 导出

def export_csv(root, *, only_project=None):
    """库 → CSV：按 row_no 复现原始行序，按 src_file 复现字典版本文件。

    返回报告的键**全是 ASCII 逻辑名**：stdout 是成功路径，本机控制台只吃得下 ASCII
    （模块文档与 test_ascii_streams.py 同一口径），而真实文件名十有八九是中文。
    明细放在 `details` 里给调用方，不进打印。
    """
    root = Path(root)
    if not db.db_path(root).is_file():
        raise StoreError(f"台账库不存在：{db.db_path(root)}；先跑 engine import-csv")
    conn = db.connect(root)
    files = []
    try:
        out = {}
        rows = _fetch(conn, "project", lib.PROJECT_HEADER)
        lib.write_csv(root / PROJECT_FILE, rows, lib.PROJECT_HEADER)
        files.append(str(PROJECT_FILE))
        out["project"] = len(rows)
        codes = [r["项目编号"] for r in rows]
        if only_project:
            codes = [c for c in codes if c == only_project]
        counts = {table: 0 for table, _h, _p in PER_PROJECT}
        for code in codes:
            for table, header, which in PER_PROJECT:
                sub = _fetch(conn, table, header, where="project_code", value=code)
                path = _ledger_path(which, root, code)   # 目录不在就拒绝，不替它造
                lib.write_csv(path, sub, header)
                files.append(str(path.relative_to(root)))
                counts[table] += len(sub)
        out.update(counts)
        for table, header, rel in DICT_SINGLE:
            sub = _fetch(conn, table, header)
            lib.write_csv(root.joinpath(*rel), sub, header)
            files.append("/".join(rel))
            out[table] = len(sub)
        out["dict_item"] = 0
        # 要写的版本文件 = 库里的 src_file ∪ 盘上现有文件。
        # 只按库里那份名单写，会出现"库里字典清空了、盘上还留着 1270 行的旧字典"——
        # 那是新路默默留下盘上旧数据，正是双跑最不能让这种事发生的一类。并上盘上那份，
        # 库里没行的文件被写成**只剩表头**（旧路 save_entries 对空列表就是这个形状，
        # lib.write_csv(path, [], header)），而不是被删掉：删用户的文件不是导出的职权。
        names = {r[0] for r in conn.execute(
            "SELECT DISTINCT src_file FROM dict_item").fetchall()}
        names |= {p.name for p in lib.item_dict_files(root)}
        for name in sorted(names):
            safe = _safe_src_name(name, "dict_item")
            sub = _fetch(conn, "dict_item", lib.ITEM_DICT_HEADER,
                         where="src_file", value=name)
            lib.write_csv(root / lib.DICT_DIR / safe, sub, lib.ITEM_DICT_HEADER)
            files.append("%s/%s" % (lib.DICT_DIR, safe))
            out["dict_item"] += len(sub)
        # 渲染完 == 盘上就是库里这份，所以账要在这里记（`conn.commit()` 之前，与数据同事务）。
        # 少记这一步，"库代表盘"就退回到只能靠推测；多记到 commit 之后，一次失败的回滚
        # 会把回滚掉的状态说成已同步 —— 那条正是覆盖的门重新打开的方式。
        record_sync(conn, root, codes=([only_project] if only_project else None))
        conn.commit()
        lib.log(root, f"export 文件数={len(files)} 字典条目={out['dict_item']}")
        out["files"] = len(files)
        out["details"] = files
        return out
    finally:
        conn.close()


def _fetch(conn, table, header, *, where=None, value=None):
    """按 row_no 取回表头那几列。NULL 在这里就换成空串：`csv.writer` 对 None 也写空串，
    但把决定做在这里，导出侧的读者不必再去查标准库的脾气。"""
    sql = f"SELECT {_quote(header)} FROM {table}"
    args = ()
    if where:
        sql += f' WHERE "{where}"=?'
        args = (value,)
    sql += " ORDER BY row_no"
    return [{c: ("" if v is None else v) for c, v in zip(header, row, strict=True)}
            for row in conn.execute(sql, args)]


# ---------------------------------------------------------------------------- CLI

def _run(argv, label, call):
    parser = argparse.ArgumentParser(description=f"audit engine {label}")
    parser.add_argument("--root", default=None, help="business root (default: AUDIT_ROOT)")
    parser.add_argument("--project", default=None, help="limit to one project code")
    if label == "import-csv":
        parser.add_argument("--replace", action="store_true",
                            help="reload everything (refused without it if the db has rows)")
    args = parser.parse_args(argv)
    try:
        root = lib.resolve_root(args.root)
        report = call(root, args)
    except lib.RootMissing as exc:
        p = lib.report_error(exc, args.root)
        print(f"error: business root missing; detail={p.name}", file=sys.stderr)
        return 3
    except (StoreError, ValueError, lib.HeaderError, sqlite3.Error) as exc:
        p = lib.report_error(exc, args.root)
        print(f"error: {label} rejected; detail={p.name}", file=sys.stderr)
        return 4
    for key in sorted(report):
        if key == "details":      # 明细里是真实文件名（中文），不进 stdout
            continue
        print(f"{label} ok {key}={report[key]}")
    return 0


def main_import(argv=None) -> int:
    return _run(argv, "import-csv",
                lambda root, a: import_csv(root, replace=a.replace,
                                           only_project=a.project))


def main_export(argv=None) -> int:
    return _run(argv, "export", lambda root, a: export_csv(root, only_project=a.project))


def main_migrate(argv=None) -> int:
    """`engine migrate --root R`：把库升到包里的最新脚本，报告这一步应用了哪些版本。

    放在这里是因为它和导入导出是同一件事的三个动作：先有库，才灌得进 CSV。
    注意 `import-csv` / `export` 自己也会先跑一次 `db.migrate`（幂等），所以日常不必
    单独调本命令 —— 它存在是为了"只升结构、不动数据"这个动作可被单独执行与观察。
    """
    parser = argparse.ArgumentParser(description="audit engine migrate")
    parser.add_argument("--root", default=None, help="business root (default: AUDIT_ROOT)")
    args = parser.parse_args(argv)
    try:
        root = lib.resolve_root(args.root)
    except lib.RootMissing as exc:
        p = lib.report_error(exc, args.root)
        print(f"error: business root missing; detail={p.name}", file=sys.stderr)
        return 3
    conn = db.connect(root)
    try:
        applied = db.migrate(conn)
        conn.commit()
        print("migrate ok applied=%s head=%s" % (
            ",".join(str(v) for v in applied) or "-", db.current_version(conn)))
        return 0
    except db.MigrationError as exc:
        p = lib.report_error(exc, args.root)
        print(f"error: migrate rejected; detail={p.name}", file=sys.stderr)
        return 4
    finally:
        conn.close()
