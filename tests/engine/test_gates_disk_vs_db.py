# -*- coding: utf-8 -*-
"""M7 的等价证明：同一份数据，门禁读盘与读库必须给出同一组结论。

为什么这条比"新功能跑通"更重要：M7 改的是门禁的**取数来源**，这类改动最容易出现
"看起来更对了、其实少报了一条"。所以这里不比实现，比结论：

* 两臂的 `Finding(code, level)` 多重集必须相等（不是集合：同一码报两次与报一次不同）；
* `gates.exit_code` 必须相等（0/1/2 的档位是命令行契约的一部分）；
* **两臂都必须非空** —— 否则"相等"是空相等，本仓已吃过这个亏（`assertTrue` 的下限）。

`AUDIT_GATES_SOURCE=disk` 只在这类判据里用；生产口径默认 `db`。
"""
from __future__ import annotations

import os
import shutil
import sys
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditengine import bootstrap as bs, gates, ledger, lib, store  # noqa: E402

CODE = "2026-001"
UNIT = "某某局"
ATYPE = "预算执行审计"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "case_desensitized"


@contextmanager
def _source(value: str):
    prev = os.environ.get("AUDIT_GATES_SOURCE")
    os.environ["AUDIT_GATES_SOURCE"] = value
    try:
        yield
    finally:
        if prev is None:
            os.environ.pop("AUDIT_GATES_SOURCE", None)
        else:
            os.environ["AUDIT_GATES_SOURCE"] = prev


def _fingerprint(root: Path, code: str) -> tuple[list[tuple[str, str]], int]:
    return (sorted((f.code, f.level) for f in gates.run_all(root, code)), gates.exit_code(
        gates.run_all(root, code)))


def _prepared_root(tmp_path: Path) -> Path:
    """造一棵"库与盘已被同一笔写对齐"的根，再补一条结论让门禁非空。"""
    root = tmp_path / "root"
    (root / "_系统").mkdir(parents=True, exist_ok=True)
    bs.bootstrap_root(root)
    bs.ensure_project(root, CODE, UNIT, ATYPE)
    with store.enabled({"project"}):
        ledger.update_project(root, CODE, CODE, {"阶段": "实施"})
    return root


def test_disk_and_db_agree_on_a_synthetic_root(tmp_path):
    root = _prepared_root(tmp_path)
    with _source("disk"):
        disk = _fingerprint(root, CODE)
    with _source("db"):
        db = _fingerprint(root, CODE)

    assert disk[0], "两臂都空 ⇒ 这条相等没有内容，先让根上真的能有结论"
    assert disk[0] == db[0], (
        f"读盘与读库的结论不一致：只盘有 {sorted(set(disk[0]) - set(db[0]))}，"
        f"只库有 {sorted(set(db[0]) - set(disk[0]))}"
    )
    assert disk[1] == db[1], f"退出码不一致：盘 {disk[1]} vs 库 {db[1]}"


def test_disk_and_db_agree_on_the_desensitized_case(tmp_path):
    """真案形状（19 文件 / 3 案 / 34 行）：合成本里没有的跨项目重号、空链接、金额文本都在。"""
    assert FIXTURE.is_dir(), f"夹具缺失，这条判据没有输入：{FIXTURE}"
    root = tmp_path / "fixture"
    shutil.copytree(FIXTURE, root)

    # 先让库存在（open_conn 会建库并从 CSV 整体装载），否则两臂都回落 CSV，相等是平凡的。
    conn = store.open_conn(root)
    conn.close()

    codes = [r["项目编号"] for r in lib.read_csv(
        root / "_系统" / "项目台账.csv", lib.PROJECT_HEADER)]
    assert codes, "夹具里没有项目行，判据无输入"
    for code in codes:
        with _source("disk"):
            disk = _fingerprint(root, code)
        with _source("db"):
            db = _fingerprint(root, code)
        assert disk[0] == db[0], (
            f"{code}: 两路结论不一致；只盘有 {sorted(set(disk[0]) - set(db[0]))}，"
            f"只库有 {sorted(set(db[0]) - set(disk[0]))}"
        )
        assert disk[1] == db[1], f"{code}: 退出码不一致 盘 {disk[1]} vs 库 {db[1]}"
