"""跨年科目余额穿透分析引擎 · 单元测试。

运行:
    pytest tests/test_ledger_penetration.py
    # 或无需 pytest:
    python tests/test_ledger_penetration.py
"""
from __future__ import annotations

import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

try:  # 优先走标准包导入（完整 app / pytest 环境）
    from app.services.ledger_penetration import (  # noqa: E402
        PenetrationConfig,
        SubjectBalance,
        run_penetration,
    )
except ModuleNotFoundError:  # 无第三方依赖的独立运行
    import importlib.util  # noqa: E402

    _eng_path = os.path.join(
        PROJECT_ROOT, "app", "services", "ledger_penetration.py"
    )
    _spec = importlib.util.spec_from_file_location(
        "ledger_penetration", _eng_path
    )
    _mod = importlib.util.module_from_spec(_spec)
    sys.modules["ledger_penetration"] = _mod
    _spec.loader.exec_module(_mod)
    PenetrationConfig = _mod.PenetrationConfig
    SubjectBalance = _mod.SubjectBalance
    run_penetration = _mod.run_penetration


def _recs() -> list[SubjectBalance]:
    recs: list[SubjectBalance] = []
    recs.append(SubjectBalance(2021, "1002", "银行存款", "借", 5_000_000.0))
    recs.append(SubjectBalance(2022, "1002", "银行存款", "借", 5_100_000.0))
    # R1: 应收账款 +50%
    recs.append(SubjectBalance(2021, "1122", "应收账款", "借", 1_000_000.0))
    recs.append(SubjectBalance(2022, "1122", "应收账款", "借", 1_500_000.0))
    # R2: 固定资产由 0 骤增
    recs.append(SubjectBalance(2021, "1601", "固定资产", "借", 0.0))
    recs.append(SubjectBalance(2022, "1601", "固定资产", "借", 2_000_000.0))
    # R3: 应付账款(+80万) 与其他应付款(-80万) 同额反向
    recs.append(SubjectBalance(2021, "2202", "应付账款", "贷", 0.0))
    recs.append(SubjectBalance(2022, "2202", "应付账款", "贷", 800_000.0))
    recs.append(SubjectBalance(2021, "2241", "其他应付款", "贷", 0.0))
    # 2241 2022 转为借方 80万（net +80万），与 2202 的 -80万 反向同额
    recs.append(SubjectBalance(2022, "2241", "其他应付款", "借", 800_000.0))
    return recs


def test_three_rules_fire():
    res = run_penetration(_recs())
    rules = {f["rule"] for f in res.findings}
    assert "R1_YOY_SPIKE" in rules
    assert "R2_ZERO_JUMP" in rules
    assert "R3_REVERSE_PAIR" in rules
    assert res.summary["finding_count"] >= 3


def test_r1_severity_and_pct():
    res = run_penetration(_recs())
    r1 = next(f for f in res.findings if f["rule"] == "R1_YOY_SPIKE")
    assert r1["pct"] == 0.5
    assert r1["severity"] in ("HIGH", "MEDIUM")
    # 100万变动低于 major 阈值(100万)边界，应为 MEDIUM
    assert r1["severity"] == "MEDIUM"


def test_clean_data_no_false_positive():
    recs = [
        SubjectBalance(2021, "1123", "预付账款", "借", 1_000_000.0),
        SubjectBalance(2022, "1123", "预付账款", "借", 1_030_000.0),  # +3%
    ]
    res = run_penetration(recs)
    assert res.summary["finding_count"] == 0


def test_small_delta_ignored():
    # 变动额低于绝对阈值(1万)应忽略，不误报
    recs = [
        SubjectBalance(2021, "5601", "销售费用", "借", 100_000.0),
        SubjectBalance(2022, "5601", "销售费用", "借", 105_000.0),  # +5% 但仅 +5000
    ]
    res = run_penetration(recs)
    assert res.summary["finding_count"] == 0


def test_prefix_aggregation():
    # 同一 4 位前缀下两个末级科目应被聚合
    recs = [
        SubjectBalance(2021, "100201", "工行存款", "借", 3_000_000.0),
        SubjectBalance(2021, "100202", "建行存款", "借", 2_000_000.0),
        SubjectBalance(2022, "100201", "工行存款", "借", 6_000_000.0),  # 整体 +60%
        SubjectBalance(2022, "100202", "建行存款", "借", 2_000_000.0),
    ]
    res = run_penetration(recs)
    r1 = next(f for f in res.findings if f["rule"] == "R1_YOY_SPIKE")
    assert r1["code_prefix"] == "1002"
    # 聚合后: 2021=5,000,000, 2022=8,000,000, delta=3,000,000 (+60%)
    assert r1["delta"] == 3_000_000.0
    assert r1["pct"] == 0.6


def _run_standalone() -> int:
    test_three_rules_fire()
    test_r1_severity_and_pct()
    test_clean_data_no_false_positive()
    test_small_delta_ignored()
    test_prefix_aggregation()
    print("test_ledger_penetration: 5 passed ✅")
    return 0


if __name__ == "__main__":
    raise SystemExit(_run_standalone())
