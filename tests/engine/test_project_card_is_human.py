# -*- coding: utf-8 -*-
"""M6-D1：卡片是人工文书，引擎不再代写；阶段取值以台账为准。

2026-11-06 用户裁定：`00_项目信息.md` 是人工文书，引擎写台账，但**不许**替人改卡片。
两份不一致不是"自动对齐"，而是门禁的一条 WARN。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditengine import bootstrap as bs, gates, ledger, lib  # noqa: E402

CODE = "2026-001"
UNIT = "某某局"
ATYPE = "预算执行审计"


def _fresh_root(tmp_path):
    """每判一条自己造一棵根：`ensure_project` 会写 00_项目信息.md，复用目录会串味。"""
    root = Path(tmp_path)
    (root / "_系统").mkdir(parents=True, exist_ok=True)
    bs.bootstrap_root(root)
    bs.ensure_project(root, CODE, UNIT, ATYPE)
    return root


def _card(root):
    return lib.project_dir(root, CODE) / "00_项目信息.md"


def _set_card_stage(root, stage):
    card = _card(root)
    text = card.read_text(encoding="utf-8")
    card.write_text(text.replace("- 当前阶段：准备", f"- 当前阶段：{stage}"), encoding="utf-8")


def test_update_project_never_touches_the_card(tmp_path):
    """卡片 = 人工文书。引擎写台账，但旧形状会顺手把卡片里的阶段替换掉。"""
    root = _fresh_root(tmp_path)
    card = _card(root)
    mine = card.read_text(encoding="utf-8") + "- 备注：这是我手工写的一句\n"
    card.write_text(mine, encoding="utf-8")
    ledger.update_project(root, CODE, CODE, {"阶段": "实施"})
    assert card.read_text(encoding="utf-8") == mine, "引擎改写了人工文书"
    assert ledger.query_project(root, CODE)[0]["阶段"] == "实施"


def test_gate_reports_the_stage_mismatch_as_warn(tmp_path):
    root = _fresh_root(tmp_path)
    ledger.update_project(root, CODE, CODE, {"阶段": "实施"})
    card = _card(root)
    card.write_text(card.read_text(encoding="utf-8").replace(
        "- 当前阶段：准备", "- 当前阶段：归档"), encoding="utf-8")
    codes = {f.code: f.level for f in gates.run_all(root, CODE)}
    assert "PROJECT_CARD_STAGE_STALE" in codes, codes
    assert codes["PROJECT_CARD_STAGE_STALE"] == "WARN", codes


def test_gate_stage_resolution_follows_the_ledger_not_the_card(tmp_path):
    """台账=实施、卡片=归档 时必须仍按实施跑；用一个只在某阶段响的码做探针。"""
    root = _fresh_root(tmp_path)
    ledger.update_project(root, CODE, CODE, {"阶段": "实施"})
    _set_card_stage(root, "归档")
    with_card = {f.code for f in gates.run_all(root, CODE)}
    ledger.update_project(root, CODE, CODE, {"阶段": "报告"})
    other = {f.code for f in gates.run_all(root, CODE)}
    assert with_card != other, (
        "两种阶段结论相同 ⇒ 这条判据测不到 stage 取值来源，"
        "先确认有一个码只在某一个阶段响，再回来改判据")


def test_missing_card_does_not_fire_the_new_warn(tmp_path):
    """卡片不存在是"还没写"，不是"写歪了"；误阻断是门禁最坏的一类红。"""
    root = _fresh_root(tmp_path)
    _card(root).unlink()
    codes = {f.code for f in gates.run_all(root, CODE)}
    assert "PROJECT_CARD_STAGE_STALE" not in codes, codes
