# -*- coding: utf-8 -*-
"""台账唯一写入口：强制枚举值域、编号格式、跨字段规则、utf-8-sig。"""
from __future__ import annotations
import argparse, re, sqlite3, sys
from pathlib import Path

from auditengine import lib as lib
from auditengine import store

_ID_FIELD_PREFIX = {"来源事项": "SX", "底稿编号": "DG", "证据编号": "ZJ",
                    "报告编号": "BG"}

# ---------------------------------------------------------------- M5 切库分派
# 这一段是本仓**有意的**与技能侧旧脚本不一致之处（逐字镜像在 M2 就停了，理由见
# tests/engine/test_dual_path_equivalence.py 与 KNOWN_GAPS N101）：同一个 CLI、同一套
# 校验与退出码，只有"落到哪里"这一层可以走库。走不走库由 `store.SWITCHED` 单点决定，
# 不在这里散判断。
TABLE_BY_KIND = {"问题": "issue", "事项": "item", "证据": "evidence"}


def _switched(kind: str):
    """这张能力表是否已切库；没切（或该 kind 不在能切之列，如 project）返回 None。

    `kind` 允许是中文标签（内部 `_add` 传的就是它）或英文表名（CLI 的 `--kind`）：
    两条入口迟早要说同一件事，这里一次对齐，不在调用方各写一份映射。
    """
    table = TABLE_BY_KIND.get(kind, kind)
    return table if table and store.is_switched(table) else None


def _rows(root: Path, code: str, kind: str, header, path_of) -> list[dict]:
    table = _switched(kind)
    if table:
        return store.load_rows(root, code, table)
    return lib.read_csv(path_of(root, code), header)


def _item_ids(root: Path, code: str) -> list[str]:
    # 跨字段规则读事项编号：切过库之后这里也必须问库。不改的话，"新写的那条事项"要先等
    # CSV 重渲染才看得见——虽然 upsert 之后紧跟着就渲染，但让门禁依赖渲染时机本身就是
    # 一个可以坏掉的耦合（M5-② 会把读侧统一收进来，这里先把 item 这一条接上）。
    if store.is_switched("item"):
        return [r["事项编号"] for r in store.load_rows(root, code, "item")]
    return [r["事项编号"] for r in lib.read_csv(_item_path(root, code), lib.ITEM_HEADER)]


def _issue_path(root: Path, code: str) -> Path:
    proj = lib.project_dir(root, code)
    if not proj.is_dir():
        raise ValueError(f"项目目录不存在：{code}；先跑 bootstrap.py --project")
    return proj / "问题台账.csv"


def _item_path(root: Path, code: str) -> Path:
    proj = lib.project_dir(root, code)
    if not proj.is_dir():
        raise ValueError(f"项目目录不存在：{code}；先跑 bootstrap.py --project")
    return proj / "事项清单.csv"


def _evidence_path(root: Path, code: str) -> Path:
    proj = lib.project_dir(root, code)
    if not proj.is_dir():
        raise ValueError(f"项目目录不存在：{code}；先跑 bootstrap.py --project")
    return proj / "证据台账.csv"


def _project_field(root: Path, code: str, field: str) -> str:
    rows = lib.read_csv(root / "_系统" / "项目台账.csv", lib.PROJECT_HEADER)
    for r in rows:
        if r.get("项目编号") == code:
            return r.get(field, "")
    raise ValueError(f"项目 {code} 未登记在 _系统/项目台账.csv")


def _item_ids(root: Path, code: str) -> list[str]:
    return [r["事项编号"] for r in lib.read_csv(_item_path(root, code), lib.ITEM_HEADER)]


def _validate_id_fields(row: dict) -> None:
    for field, prefix in _ID_FIELD_PREFIX.items():
        value = (row.get(field) or "").strip()
        if not value:
            continue
        if field == "来源事项" and value == "其他":
            continue
        if value != f"{prefix}-{value.split('-')[-1]}" or not re.match(
                rf"^{prefix}-\d{{3}}$", value):
            raise ValueError(f"{field} 编号格式非法：{value!r}；应为 {prefix}-三位数字")


def check_cross_rules(root, project_code: str, row: dict, is_update: bool = True) -> None:
    """跨字段规则。is_update=False 时豁免报告编号规则：
    问题登记于实施阶段，BG 编号要到报告阶段才存在，新增时留空是正常流程；
    但把已有的报告披露问题显式清空报告编号（is_update）是矛盾状态，拒绝。
    （计划 Task 3 Step 3 的片段对新增也会拦，与其自身 Task 3 测试矛盾，见交付报告。）"""
    root = Path(root)
    resp = row.get("责任类型", "不适用")
    if resp and resp != "不适用":
        atype = _project_field(root, project_code, "审计类型")
        if atype not in lib.RESPONSIBILITY_ALLOWED_TYPES:
            raise ValueError(
                f"责任类型仅在 {sorted(lib.RESPONSIBILITY_ALLOWED_TYPES)} 项目适用，当前：{atype}")
    if row.get("整改状态") == "已销号":
        path = row.get("佐证材料路径", "").strip()
        if not path:
            raise ValueError("整改状态=已销号 但 佐证材料路径 为空；"
                             "可写相对业务根目录（2026-001_某某局_预算执行/05_整改/佐证/x.pdf）"
                             "或相对项目目录（05_整改/佐证/x.pdf）")
        found, tried = lib.resolve_evidence(root, project_code, path)
        if found is None:
            raise ValueError("整改状态=已销号 但 佐证材料路径 指向的文件不存在："
                             + "；已尝试 ".join(str(p) for p in tried))
    if is_update and row.get("处理方式") == "报告披露" \
            and not row.get("报告编号", "").strip():
        raise ValueError("处理方式=报告披露 必须填写报告编号")
    src = row.get("来源事项")
    if src is not None and src not in ("其他", "") \
            and src not in _item_ids(root, project_code):
        raise ValueError(f"来源事项指向不存在的事项编号：{src}")


def _validate_fields(header: list[str], fields: dict, kind: str) -> None:
    unknown = [k for k in fields if k not in header]
    if unknown:
        raise ValueError(f"{kind} 台账没有字段：{unknown}；合法字段：{header}")
    for k, v in fields.items():
        if k in lib.ENUMS and (v or "") != "":
            lib.validate_enum(k, v)


def _add(root, code, fields, header, prefix, path_of, kind, extra_defaults=None):
    root = Path(root)
    table = _switched(kind)
    path = path_of(root, code)
    rows = _rows(root, code, kind, header, path_of)
    new_id = lib.next_id([r[header[0]] for r in rows], prefix)
    row = {k: "" for k in header}
    row[header[0]] = new_id
    for k, v in (extra_defaults or {}).items():
        row[k] = v
    _validate_fields(header, fields, kind)
    row.update(fields)
    _validate_id_fields(row)
    check_cross_rules(root, code, row, is_update=False)
    rows.append(row)
    if table:
        # 行号 = 写之前该案已有的行数：与"追加到 CSV 末尾"同一形状。
        store.upsert_row(root, code, table, row,
                         row_no=store.row_count(root, code, table))
    else:
        lib.write_csv(path, rows, header)
    lib.log(root, f"{kind}台账 {code} 新增 {new_id}")
    return new_id


def _update(root, code, target_id, fields, header, path_of, kind):
    root = Path(root)
    table = _switched(kind)
    path = path_of(root, code)
    rows = _rows(root, code, kind, header, path_of)
    idx = next((i for i, r in enumerate(rows) if r[header[0]] == target_id), None)
    if idx is None:
        existing = ", ".join(r[header[0]] for r in rows) or "（空）"
        raise ValueError(f"{kind}台账中不存在编号 {target_id}；现存编号：{existing}")
    _validate_fields(header, fields, kind)
    if header[0] in fields:
        raise ValueError(f"不允许修改主键 {header[0]}")
    merged = {**rows[idx], **fields}
    _validate_id_fields(merged)
    check_cross_rules(root, code, merged, is_update=True)
    rows[idx] = merged
    if table:
        row_no = store.current_row_no(root, code, table, target_id)
        if row_no is None:          # 库与 CSV 在这里对不上就停手，不猜哪边是对的
            raise ValueError(f"库里没有 {target_id}，但 CSV 里有——两处真相已经分家；"
                             "先跑 engine import-csv --replace 重装载")
        store.upsert_row(root, code, table, merged, row_no=row_no)
    else:
        lib.write_csv(path, rows, header)
    lib.log(root, f"{kind}台账 {code} 更新 {target_id}")


def _query(root, code, filters, header, path_of, kind=None):
    root = Path(root)
    table = _switched(kind) if kind else None
    if table:
        rows = store.load_rows(root, code, table)
        return [r for r in rows
                if all(r.get(k, "") == v for k, v in filters.items())]
    path = path_of(root, code)
    # 老项目读到就补列：列定义随实务口径增补，"一读就抛 HeaderError"会把门禁整个废掉
    # （真实盘 2026-101 加 字典条目 列后实测到）。迁移失败不静默：让调用方看见。
    if path.is_file():
        from auditengine import bootstrap
        bootstrap.migrate_ledger_headers(root, code)
    rows = lib.read_csv(path, header)
    return [r for r in rows
            if all(r.get(k, "") == v for k, v in filters.items())]


def add_issue(root, code, fields: dict) -> str:
    return _add(root, code, fields, lib.ISSUE_HEADER, "WT", _issue_path, "问题")


def update_issue(root, code, issue_id: str, fields: dict) -> None:
    _update(root, code, issue_id, fields, lib.ISSUE_HEADER, _issue_path, "问题")


def query_issue(root, code, **filters) -> list[dict]:
    return _query(root, code, filters, lib.ISSUE_HEADER, _issue_path, kind="问题")


def add_item(root, code, fields: dict) -> str:
    return _add(root, code, fields, lib.ITEM_HEADER, "SX", _item_path, "事项",
                extra_defaults={"完成状态": "未开展"})


def update_item(root, code, item_id: str, fields: dict) -> None:
    _update(root, code, item_id, fields, lib.ITEM_HEADER, _item_path, "事项")


def query_item(root, code, **filters) -> list[dict]:
    return _query(root, code, filters, lib.ITEM_HEADER, _item_path, kind="事项")


def add_evidence(root, code, fields: dict) -> str:
    return _add(root, code, fields, lib.EVIDENCE_HEADER, "ZJ", _evidence_path, "证据")


def update_evidence(root, code, evidence_id: str, fields: dict) -> None:
    _update(root, code, evidence_id, fields, lib.EVIDENCE_HEADER, _evidence_path, "证据")


def query_evidence(root, code, **filters) -> list[dict]:
    return _query(root, code, filters, lib.EVIDENCE_HEADER, _evidence_path, kind="证据")


def _project_csv(root):
    return Path(root) / "_系统" / "项目台账.csv"


def add_project(root, code, fields: dict) -> str:
    raise ValueError("项目行由 bootstrap.py 创建；要改字段请用 update --kind project")


def update_project(root, code, row_id, fields: dict) -> None:
    """项目台账字段的唯一写入口。

    存在理由：`阶段` 原先没有任何写入口，bootstrap 固定写"准备"，于是全量校验
    永远只跑准备分支——报告、整改、归档那几节门禁不手工改卡就永不触发。
    台账是机器真相，卡片是人工文书；两份不一致由 `PROJECT_CARD_STAGE_STALE`
    报 WARN，引擎永远不代写。
    """
    root = Path(root)
    rows = lib.read_csv(_project_csv(root), lib.PROJECT_HEADER)
    hit = [r for r in rows if r.get("项目编号") == code]
    if not hit:
        raise ValueError(
            f"项目台账中没有编号 {code}；现有编号：{[r.get('项目编号') for r in rows] or '（空）'}")
    row = hit[0]
    for key, value in fields.items():
        if key not in lib.PROJECT_HEADER:
            raise ValueError(f"项目台账没有字段：{key!r}；合法字段：{lib.PROJECT_HEADER}")
        if key in lib.ENUMS:
            lib.validate_enum(key, value)
        row[key] = value
    if row.get("状态") == "结项" and row.get("阶段") not in ("归档", "结项"):
        raise ValueError(f"状态=结项 时 阶段必须是 归档 或 结项，当前：{row.get('阶段')}")
    table = _switched("project")
    if table:
        row_no = store.current_row_no(root, code, table, code)
        if row_no is None:
            raise ValueError(f"库里没有 {code}，但 CSV 里有——两处真相已经分家；"
                             "先跑 engine import-csv --replace 重装载")
        store.upsert_row(root, code, table, row, row_no=row_no)
    else:
        lib.write_csv(_project_csv(root), rows, lib.PROJECT_HEADER)
    # 卡片是人工文书（2026-11-06 用户裁定）：引擎只写台账；两份不一致由门禁的
    # `PROJECT_CARD_STAGE_STALE` 报 WARN，永远不代写。


def query_project(root, code, **filters) -> list[dict]:
    rows = lib.read_csv(_project_csv(root), lib.PROJECT_HEADER)
    return [r for r in rows if r.get("项目编号") == code
            and all(r.get(k, "") == v for k, v in filters.items())]


def _parse_pairs(pairs):
    out = {}
    for p in pairs or []:
        if "=" not in p:
            raise ValueError(f"参数格式应为 键=值：{p!r}")
        k, v = p.split("=", 1)
        out[k] = v
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="audit ledger writer")
    parser.add_argument("cmd", choices=["add", "update", "query"])
    parser.add_argument("--root", default=None)
    parser.add_argument("--project", required=True)
    parser.add_argument("--kind", required=True, choices=["issue", "item", "evidence", "project"])
    parser.add_argument("--id", default=None)
    parser.add_argument("--set", dest="sets", action="append", metavar="K=V")
    args = parser.parse_args(argv)
    fns = {"issue": (add_issue, update_issue, query_issue),
           "item": (add_item, update_item, query_item),
           "evidence": (add_evidence, update_evidence, query_evidence),
           "project": (add_project, update_project, query_project)}[args.kind]
    # M5-①：CLI 是日常写路径，所以**只有从这里进去**的读写才切库。做成上下文而不是
    # 模块常量，是为了不让几百条直接调 add_item() 的用例被一起拖进"建库+装载+重渲染"
    # —— 切库要有爆炸半径，但那圈必须是画出来的（见 store.enabled 的说明）。
    tables = [args.kind] if args.kind in store.SWITCHED else []
    try:
        root = lib.resolve_root(args.root)
        with store.enabled(tables):
            if args.cmd == "add":
                new_id = fns[0](root, args.project, _parse_pairs(args.sets))
                print(f"add ok {new_id}")
            elif args.cmd == "update":
                if args.kind == "project" and not args.id:
                    args.id = args.project  # 项目台账以项目编号为主键，不必重复写 --id
                if not args.id:
                    print("error: update needs --id", file=sys.stderr)
                    return 1
                fns[1](root, args.project, args.id, _parse_pairs(args.sets))
                print(f"update ok {args.id}")
            else:
                rows = fns[2](root, args.project, **_parse_pairs(args.sets))
                print(f"query ok rows={len(rows)}")
        return 0
    except lib.RootMissing as exc:
        p = lib.report_error(exc, args.root)
        print(f"error: business root missing; detail={p.name}", file=sys.stderr)
        return 3
    except (ValueError, lib.HeaderError, store.StoreError, sqlite3.Error) as exc:
        p = lib.report_error(exc, args.root)
        print(f"error: rejected; detail={p.name}", file=sys.stderr)
        # 退出码表里 4＝输入或值域错误、1＝有 WARN。以前拒绝写入回 1，
        # 脚本外壳会把它当成"跑通了，只是提示"，自动化就看不出台账没写进去。
        # M5-① 起把库侧的拒绝（FK 约束、NOT NULL）并进同一个 4：切库不该新增退出码，
        # 否则同一件"这条写不进去"在两路上给出两个数字，自动化就得改两处。
        return 4


if __name__ == "__main__":
    sys.exit(main())
