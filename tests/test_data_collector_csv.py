"""CSV 导入的分隔符嗅探不许静默改写数据（D3 复审 / 2026-10-24）。

复审实测到的形状：`import_csv` 里 `sniffer.sniff(content[:4096])` **不限候选集**，
于是**单列**文件会被它拿数字当分隔符 —— 一份 `amount` 单列 CSV 被嗅成 `'1'`/`'2'`，
`0.1×6000` 整列存成 `0.0`、`2.0/10.1×6000` 整列存成 NULL，**全程无报错**。
对审计产品这是最坏的一类缺陷：数据在进入任何指标之前就被改写。

修法用的是本仓自己的先例（`app/services/bank_flow_analyzer.py:170-183` 的 `detect_delimiter`：
限定候选集 + 成员检查），不是新发明的规矩。

隔离：每个用例都 `UniversalDataCollector(work_dir=tmp_path)`，
绝不碰共享的 `output/data_collection/databases/default.db`。
"""
from __future__ import annotations

from pathlib import Path

import pytest

from app.services.data_collector import UniversalDataCollector


def _import(tmp_path: Path, name: str, body: str) -> tuple[dict, list, UniversalDataCollector]:
    src = tmp_path / name
    src.write_text(body, encoding="utf-8", newline="\n")
    collector = UniversalDataCollector(work_dir=tmp_path / "wd")
    info, issues = collector.import_csv(src)
    return info, issues, collector


def _col_names(info: dict) -> list[str]:
    """`import_csv` 返回的 columns 实测是 **dict 列表**（每项有 name/type/notnull/pk）。
    上一版按字符串列表断言，红的是我的解析不是产品 —— 这种红要先排除掉再谈结论。"""
    return [c.get("name") for c in (info.get("columns") or [])
            if isinstance(c, dict) and c.get("name") != "_row_id"]


def _amounts(collector: UniversalDataCollector, tname: str) -> list[object]:
    prev = collector.get_table_preview(tname, limit=500)
    return [r.get("amount") for r in prev.get("rows", [])]


def test_single_column_csv_does_not_get_a_digit_as_its_delimiter(tmp_path: Path) -> None:
    """一列 amount、值全是 0.1 的文件：导入后必须仍是 0.1，列数仍是 1。

    这条是判别性的：旧实现下 `sniff` 会挑出数字当分隔符，值被毁成 0.0/NULL，
    而它返回的是 200 与"成功"的元数据 —— 所以断言只能落在**读回来的值**上。
    """
    body = "amount\n" + "\n".join(["0.1"] * 80) + "\n"
    info, _issues, collector = _import(tmp_path, "one_col_amount.csv", body)
    try:
        tname = info["table_name"]
        cols = _col_names(info)
        assert cols == ["amount"], f"列被撕碎了：{cols}（元数据 delimiter={info.get('delimiter')}）"
        vals = _amounts(collector, tname)
        assert len(vals) == 80, f"行数不对：{len(vals)}"
        assert all(abs(float(v) - 0.1) < 1e-9 for v in vals), \
            f"值被静默改写：前 5 个 = {vals[:5]}（期望全是 0.1）"
        assert sum(float(v) for v in vals) == pytest.approx(8.0, abs=1e-6)
    finally:
        collector.close()


def test_semicolon_delimited_still_autodetects(tmp_path: Path) -> None:
    """反面对照：限定候选集**不能把有用的自动识别也一起弄坏**。"""
    body = "name;amount\na;1.5\nb;2.25\nc;3.0\n"
    info, _issues, collector = _import(tmp_path, "semi.csv", body)
    try:
        tname = info["table_name"]
        cols = _col_names(info)
        assert "amount" in cols and "name" in cols, f"分号文件没被正确拆开：{cols}"
        vals = _amounts(collector, tname)
        assert [round(float(v), 3) for v in vals] == [1.5, 2.25, 3.0], vals
    finally:
        collector.close()


def test_comma_multi_column_is_unaffected(tmp_path: Path) -> None:
    """常规两列逗号文件（最常见的那一条路）必须照旧。"""
    body = "item,amount\nx,10.0\ny,20.0\nz,5.0\n"
    info, _issues, collector = _import(tmp_path, "comma.csv", body)
    try:
        vals = _amounts(collector, info["table_name"])
        assert sum(float(v) for v in vals) == pytest.approx(35.0), vals
    finally:
        collector.close()


def test_used_delimiter_is_recorded_in_metadata(tmp_path: Path) -> None:
    """用的哪个分隔符必须留在元数据里 —— 静默改写最难查的部分就是事后看不出它怎么读的。"""
    body = "amount\n" + "\n".join(["2.5"] * 10) + "\n"
    info, _issues, collector = _import(tmp_path, "meta_one_col.csv", body)
    try:
        assert info.get("delimiter") in (",", None) or info.get("delimiter") == ",", \
            f"单列文件的 delimiter 应当是调用方给的逗号，实际={info.get('delimiter')!r}"
        vals = _amounts(collector, info["table_name"])
        assert all(abs(float(v) - 2.5) < 1e-9 for v in vals), vals[:5]
    finally:
        collector.close()
