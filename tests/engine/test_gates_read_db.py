# -*- coding: utf-8 -*-
"""M7（N107②）：门禁读库 —— `project` 行不再只看盘上那一刻的 CSV。

为什么这一刀值得单独一个文件：M5 之后 `issue`/`evidence`/`item` 的读已经跟着
`store.is_switched()` 走库，唯独 `gates._ledger_row` 还在直读 `项目台账.csv`。
后果不是"慢一点"，而是**门禁按旧阶段判**：库里已经是 `实施`、渲染还没跑完时，
盘上仍是 `准备`，于是该阶段的检查一条都不跑，报告却是"通过"。

`AUDIT_GATES_SOURCE=disk` 是给判据用的对照臂（等价证明见 `test_gates_disk_vs_db.py`），
生产口径不看它。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditengine import bootstrap as bs, db, gates, ledger, lib, store  # noqa: E402

CODE = "2026-001"
UNIT = "某某局"
ATYPE = "预算执行审计"


def _fresh_root(tmp_path):
    root = Path(tmp_path)
    (root / "_系统").mkdir(parents=True, exist_ok=True)
    bs.bootstrap_root(root)
    bs.ensure_project(root, CODE, UNIT, ATYPE)
    return root


def _rewrite_csv_stage(root, stage):
    """把盘上那一行改回旧值，制造"库已提交、渲染未完成"的窗口（M5-③b 的那个窗口）。"""
    path = root / "_系统" / "项目台账.csv"
    rows = lib.read_csv(path, lib.PROJECT_HEADER)
    for row in rows:
        if row["项目编号"] == CODE:
            row["阶段"] = stage
    lib.write_csv(path, rows, lib.PROJECT_HEADER)


def test_ledger_row_reads_the_database_when_the_csv_is_stale(tmp_path):
    """库 = 实施、盘 = 准备 ⇒ 门禁必须按库里那一行判（M7 的核心承诺）。"""
    root = _fresh_root(tmp_path)
    with store.enabled({"project"}):
        ledger.update_project(root, CODE, CODE, {"阶段": "实施"})
    _rewrite_csv_stage(root, "准备")

    assert gates._ledger_row(root, CODE).get("阶段") == "实施", (
        "门禁读到的还是盘上那一刻的旧值 —— 渲染窗口又一次让门禁按旧阶段判"
    )


def test_read_only_rows_never_creates_a_database(tmp_path):
    """`check` 不许因为读库而把库建出来：纯 CSV 的根跑完仍然是纯 CSV。"""
    root = _fresh_root(tmp_path)
    assert not db.db_path(root).is_file(), "前置：这棵根上还没有库"

    assert store.read_only_rows(root, CODE, "project") is None
    assert not db.db_path(root).is_file(), "读库把它建出来了（check 的副作用）"
