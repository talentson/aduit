"""跨年科目余额穿透分析 · 演示脚本（无需数据库/第三方依赖）。

用法:
    python scripts/ledger_penetration_demo.py

构造一份合成的 3 年科目余额表（含注入的 3 类典型异常），
运行 app.services.ledger_penetration 引擎并输出可读报告，
同时做几条断言验证三条规则正确触发、干净数据无误报。
"""
from __future__ import annotations

import os
import sys

# 让脚本在仓库根目录直接运行时能 import app 包
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

try:  # 优先走标准包导入（完整 app 环境）
    from app.services.ledger_penetration import (  # noqa: E402
        PenetrationConfig,
        SubjectBalance,
        render_report,
        run_penetration,
    )
except ModuleNotFoundError:  # 无第三方依赖的独立运行（demo / 轻量 CI）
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
    render_report = _mod.render_report
    run_penetration = _mod.run_penetration


def build_sample_records() -> list[SubjectBalance]:
    """合成数据：2021/2022/2023 三年，覆盖正常科目 + 三类注入异常。"""
    recs: list[SubjectBalance] = []
    # 正常稳定科目（不应报警）
    for yr, cash in [(2021, 50_000), (2022, 52_000), (2023, 51_000)]:
        recs.append(SubjectBalance(yr, "1001", "库存现金", "借", float(cash)))
    for yr, bank in [(2021, 5_000_000), (2022, 5_100_000), (2023, 5_050_000)]:
        recs.append(SubjectBalance(yr, "1002", "银行存款", "借", float(bank)))

    # 异常1 (R1 同比异动): 应收账款 2021→2022 涨 50%
    recs.append(SubjectBalance(2021, "1122", "应收账款", "借", 1_000_000.0))
    recs.append(SubjectBalance(2022, "1122", "应收账款", "借", 1_500_000.0))
    recs.append(SubjectBalance(2023, "1122", "应收账款", "借", 1_620_000.0))

    # 异常2 (R2 由0骤增): 固定资产 2021≈0, 2022 突增 200 万
    recs.append(SubjectBalance(2021, "1601", "固定资产", "借", 0.0))
    recs.append(SubjectBalance(2022, "1601", "固定资产", "借", 2_000_000.0))
    recs.append(SubjectBalance(2023, "1601", "固定资产", "借", 2_100_000.0))

    # 异常3 (R3 同额反向): 应付账款 +80万、其他应付款 -80万（同期反向同额）
    recs.append(SubjectBalance(2021, "2202", "应付账款", "贷", 0.0))
    recs.append(SubjectBalance(2022, "2202", "应付账款", "贷", 800_000.0))
    recs.append(SubjectBalance(2021, "2241", "其他应付款", "贷", 0.0))
    # 2241 2022 转为借方 80万（net +80万），与 2202 的 -80万 反向同额
    recs.append(SubjectBalance(2022, "2241", "其他应付款", "借", 800_000.0))
    return recs


def build_clean_records() -> list[SubjectBalance]:
    """全稳定数据集，用于验证无误报。"""
    recs: list[SubjectBalance] = []
    for yr, v in [(2021, 1_000_000), (2022, 1_030_000), (2023, 1_050_000)]:
        # 年增长 3%，低于 40% 阈值且变动额低于绝对阈值噪声带附近
        recs.append(SubjectBalance(yr, "1123", "预付账款", "借", float(v)))
    return recs


def main() -> int:
    cfg = PenetrationConfig()

    print("\n########## 演示：含异常数据集 ##########")
    recs = build_sample_records()
    result = run_penetration(recs, cfg)
    print(render_report(result))

    # 断言三条规则均触发
    rules = {f["rule"] for f in result.findings}
    assert "R1_YOY_SPIKE" in rules, "R1 未触发"
    assert "R2_ZERO_JUMP" in rules, "R2 未触发"
    assert "R3_REVERSE_PAIR" in rules, "R3 未触发"
    assert result.summary["finding_count"] >= 3
    print(f"[断言通过] 三条规则均触发，共 {result.summary['finding_count']} 条疑点。")

    print("\n########## 演示：干净数据集（应无误报） ##########")
    clean = build_clean_records()
    clean_result = run_penetration(clean, cfg)
    assert clean_result.summary["finding_count"] == 0, (
        f"干净数据出现误报: {clean_result.findings}"
    )
    print(render_report(clean_result))
    print("[断言通过] 干净数据无误报。")

    print("\n全部演示与断言通过 ✅")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
