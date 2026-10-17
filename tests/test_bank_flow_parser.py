"""银行流水解析健壮性测试。

覆盖文章《银行流水日记账生成器 V1.1》提出的三个实战要点:
  1. 分隔符自动识别(防 TSV 被读成单列导致交易整批丢失)
  2. 日期校验 + 脏数据拦截(招行 Tab 前缀紧凑日期 / 页尾合计行误当交易)
  3. 科目层级编码(4/6/8 位 → "上级_明细" 路径)
全部纯标准库/ pandas, 不依赖外部服务。
"""
from __future__ import annotations

from pathlib import Path

import pytest

from app.services.bank_flow_analyzer import (
    BankFlowAnalyzer,
    build_account_path,
    clean_cell,
    detect_delimiter,
    parse_account_code,
    parse_date_cell,
)


# ══════════════════════════════════════════════════════════════════
# A. 单元格清洗
# ══════════════════════════════════════════════════════════════════
def test_clean_cell_strips_tab_bom_quotes():
    assert clean_cell("  \t20260720 ") == "20260720"
    assert clean_cell(" 2026") == "2026"                      # 不间断空格
    assert clean_cell("﻿2026") == "2026"                      # BOM
    assert clean_cell('"\t2026-07-20"') == "2026-07-20"       # 成对引号
    assert clean_cell("nan") == ""
    assert clean_cell(None) == ""
    assert clean_cell(float("nan")) == ""


# ══════════════════════════════════════════════════════════════════
# B. 日期解析(多格式 + 紧凑 + 脏数据拦截)
# ══════════════════════════════════════════════════════════════════
@pytest.mark.parametrize("raw,expected", [
    ("2026-07-20", "2026-07-20"),
    ("2026/7/3", "2026-07-03"),
    ("2026年7月20日", "2026-07-20"),
    ("\t20260720", "2026-07-20"),          # 招行 Tab 前缀紧凑日期
    ('"\t20260720"', "2026-07-20"),        # Tab 前缀 + 引号
    ("2026-07-20 09:08:46", "2026-07-20"),  # 拼接时间
    ("2026-07-20T09:08:46", "2026-07-20"),
])
def test_parse_date_cell_valid(raw, expected):
    assert parse_date_cell(raw) == expected


@pytest.mark.parametrize("raw", [
    "收入合计", "支出合计", "2026", "12345678", "abc", "", "nan",
    "10020701",          # 8 位但年份 1002 超范围 → 拦截, 防止误判账号
    "2026-13-40",        # 非法月日 → 拦截
])
def test_parse_date_cell_invalid(raw):
    assert parse_date_cell(raw) == ""


# ══════════════════════════════════════════════════════════════════
# C. 分隔符探测(quote-aware)
# ══════════════════════════════════════════════════════════════════
def test_detect_delimiter_comma():
    assert detect_delimiter('"a","b","c"\n"1","2","3"') == ","


def test_detect_delimiter_tab():
    assert detect_delimiter("a\tb\tc\n1\t2\t3") == "\t"


def test_detect_delimiter_semicolon():
    assert detect_delimiter("a;b;c\n1;2;3") == ";"


def test_detect_delimiter_quote_aware():
    # 字段内部藏 Tab 的标准逗号 CSV → 应判为逗号而非 Tab
    text = '"\t20260720","\t09:08:46","277.90"\n"\t20260721","\t10:00:00","100.00"'
    assert detect_delimiter(text) == ","


# ══════════════════════════════════════════════════════════════════
# D. 科目层级编码(4/6/8 位)
# ══════════════════════════════════════════════════════════════════
def test_parse_account_code_levels():
    assert parse_account_code("1002")["level"] == 1
    l2 = parse_account_code("100207")
    assert l2["level"] == 2 and l2["parent_code"] == "1002"
    l3 = parse_account_code("22210101")
    assert l3["level"] == 3 and l3["parent_code"] == "222101"
    assert parse_account_code("ABC")["level"] == 0


def test_build_account_path():
    # 仅名称: 编码_名称
    assert build_account_path("100207", "***招行卡") == "100207_***招行卡"
    # 名称表: 逐级拼接 "上级_明细"
    name_map = {"1002": "银行存款", "100207": "***招行卡",
                "2221": "应交税费", "222101": "应交增值税", "22210101": "进项税额"}
    assert build_account_path("100207", name_map=name_map) == "银行存款_***招行卡"
    assert build_account_path("22210101", name_map=name_map) == "应交税费_应交增值税_进项税额"
    # 无信息
    assert build_account_path("zzz") == "zzz"


# ══════════════════════════════════════════════════════════════════
# E. 集成: 真实文件解析
# ══════════════════════════════════════════════════════════════════
def _write(tmp_path: Path, name: str, content: str) -> str:
    p = tmp_path / name
    p.write_text(content, encoding="utf-8")
    return str(p)


def test_parse_csv_tsv_not_treated_as_single_column(tmp_path: Path):
    """银行导出的 Tab 分隔(.csv 扩展名)应被正确识别, 交易不丢失。"""
    csv_path = _write(tmp_path, "flow.tsv",
        "日期\t借方\t贷方\t余额\t摘要\n"
        "2026-07-20\t\t100.00\t500.00\t存款\n"
        "2026-07-21\t50.00\t\t450.00\t支出\n")
    txs = BankFlowAnalyzer().parse_csv(csv_path)
    assert len(txs) == 2
    assert txs[0].credit_amount == 100.0
    assert txs[1].debit_amount == 50.0


def test_parse_csv_cmb_tab_prefixed_compact_date(tmp_path: Path):
    """招行 CSV: 字段值前缀藏 TAB + 紧凑日期 + 页尾合计行。

    真实流水应全部读出, 且合计行不得混入。
    """
    csv_path = _write(tmp_path, "cmb.csv",
        '"交易日期","交易时间","借方金额","贷方金额","余额","摘要"\n'
        '"\t20260720","\t09:08:46","","277.90","1000.00","工资"\n'
        '"\t20260721","\t10:00:00","100.00","","900.00","消费"\n'
        '"收入合计","","","","1277.90",""\n')
    txs = BankFlowAnalyzer().parse_csv(csv_path)
    assert len(txs) == 2, f"应读出 2 笔真实流水, 实际 {len(txs)}"
    dates = sorted(t.trade_date for t in txs)
    assert dates == ["2026-07-20", "2026-07-21"]
    # 合计行(收入合计)不应混入
    assert not any("合计" in (t.summary or "") for t in txs)


def test_parse_csv_normal_comma_backward_compat(tmp_path: Path):
    """标准逗号 CSV(横杠日期)向后兼容。"""
    csv_path = _write(tmp_path, "normal.csv",
        "日期,支出,收入,余额,摘要\n"
        "2026-07-20,,100.00,500.00,存款\n"
        "2026-07-21,50.00,,450.00,支出\n")
    txs = BankFlowAnalyzer().parse_csv(csv_path)
    assert len(txs) == 2
    assert txs[0].credit_amount == 100.0


def test_parse_csv_skips_footer_summary_row(tmp_path: Path):
    """页尾合计行无合法日期 → 跳过, 不污染交易计数。"""
    csv_path = _write(tmp_path, "footer.csv",
        "日期,支出,收入,余额,摘要\n"
        "2026-07-20,,100.00,500.00,存款\n"
        "支出合计,,,,200.00\n")
    txs = BankFlowAnalyzer().parse_csv(csv_path)
    assert len(txs) == 1
    assert txs[0].trade_date == "2026-07-20"


def test_analyze_end_to_end_on_parsed(tmp_path: Path):
    """解析 + 分析全流程不报错, 异常检测可用。"""
    csv_path = _write(tmp_path, "e2e.csv",
        "日期,支出,收入,余额,摘要\n"
        "2026-07-20,,300000.00,300000.00,借款\n"
        "2026-07-21,300000.00,,0.00,还款\n")
    analyzer = BankFlowAnalyzer()
    txs = analyzer.parse_csv(csv_path)
    result = analyzer.analyze(txs, "测试户", "6222")
    from app.services.bank_flow_analyzer import result_to_dict
    rd = result_to_dict(result)
    assert rd["total_transactions"] == 2
    assert rd["risk_summary"]["risk_level"] in ("高风险", "中风险", "低风险", "正常")
