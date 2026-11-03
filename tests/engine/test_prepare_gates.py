# -*- coding: utf-8 -*-
"""准备阶段门禁的可达性证明。
COMMITMENT_MISSING 在实现里存在，但没有任何用例触发过它——没被走到的分支等于没有分支。
这里正反各证一次：缺承诺书必须报，补上承诺书必须不报。"""
import sys
import tempfile
import unittest
from pathlib import Path

from auditengine import bootstrap as bs
from auditengine import gates as cp


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class PrepareGateTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        bs.bootstrap_root(self.root)
        self.proj = bs.ensure_project(self.root, "2026-003", "某某局", "预算执行审计")
        self.addCleanup(self._tmp.cleanup)
        _write(self.proj / "02_准备" / "审计实施方案.md", "# 实施方案\n覆盖 SX-001")
        _write(self.proj / "02_准备" / "审计通知书.md",
               "---\n送达日期: 2026-09-20\n---\n正文")
        _write(self.proj / "02_准备" / "提供资料通知书.md", "---\n送达日期: 2026-09-20\n---\n正文")

    def codes(self):
        return [f.code for f in cp.run_stage_gates(self.root, "2026-003", "准备")]

    def test_missing_commitment_is_reachable(self):
        self.assertIn("COMMITMENT_MISSING", self.codes(),
                      "承诺书缺失时门禁必须报 COMMITMENT_MISSING；没被走到的分支等于没有分支")

    def test_commitment_present_clears_the_finding(self):
        _write(self.proj / "02_准备" / "被审计单位承诺书.md",

               "---\n签收日期: 2026-09-21\n---\n我单位承诺所提供资料真实、完整。")
        self.assertNotIn("COMMITMENT_MISSING", self.codes())

    def test_fully_prepared_project_is_not_blocked(self):
        _write(self.proj / "02_准备" / "审前调查了解记录.md", "# 审前调查\n内容")
        _write(self.proj / "02_准备" / "被审计单位承诺书.md", "---\n签收日期: 2026-09-21\n---\n承诺")
# 新门禁要求填进点日，否则三日送达检查无从判定
        card = self.proj / "00_项目信息.md"
        card.write_text(card.read_text(encoding="utf-8")
                        .replace("- 进点日：", "- 进点日：2026-09-25"), encoding="utf-8")

        # 事项清单必须有条目：规格 §5 把"事项清单为空"列为准备阶段 ERROR
        # （实现用 code ITEM_LIST_EMPTY，故这里登记一条事项）
        from auditengine import ledger as ld
        ld.add_item(self.root, "2026-003", {"事项名称": "三公经费", "完成状态": "未开展",
                                "对应实施方案条目": "第二节一", "审计目标": "核实接待费",
                                "拟用审计方法": "账表核查"})
        errors = [f for f in cp.run_stage_gates(self.root, "2026-003", "准备")
                  if f.level == "ERROR"]
        self.assertEqual([f.code for f in errors], [],
                         f"准备就绪仍被阻断：{[f.code for f in errors]}")

    def test_empty_item_list_blocks_prepare(self):
        # 顺带证明 ITEM_LIST_EMPTY 可达：实施方案写了但没登记任何事项，
        # 追溯链就没有起点，后续 来源事项 全部只能填"其他"。
        _write(self.proj / "02_准备" / "被审计单位承诺书.md", "---\n签收日期: 2026-09-21\n---\n承诺")
# 新门禁要求填进点日，否则三日送达检查无从判定
        card = self.proj / "00_项目信息.md"
        card.write_text(card.read_text(encoding="utf-8")
                        .replace("- 进点日：", "- 进点日：2026-09-25"), encoding="utf-8")

        self.assertIn("ITEM_LIST_EMPTY", self.codes())


class CategoryCodeTableTest(unittest.TestCase):
    """资料类别编码：编码表随包播种，通知书与台账两边同名才算一致。

    权威名单只有两处：技能包 `references/data-requests/类别编码.md` 的表格（人读的）
    与 bootstrap 播种出的 `_系统\\资料类别编码.csv`（门禁读的）。测试里不再手抄一份名单，
    否则这份测试就变成了第四份副本。
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        bs.bootstrap_root(self.root)
        self.proj = bs.ensure_project(self.root, "2026-004", "某某局", "预算执行审计")
        self.addCleanup(self._tmp.cleanup)
        self.csv = self.root / "_系统" / "资料类别编码.csv"

    def codes(self):
        return [f.code for f in cp.run_stage_gates(self.root, "2026-004", "准备")]

    def table(self, rows, header="| 编码 | 资料类别 | 优先级 | 对应事项 | 应提交资料明细 |"):
        return ("\n".join([header, "|---|---|---|---|---|"] + rows) + "\n")

    def test_code_table_is_seeded_and_matches_the_shipped_document(self):
        import csv as _csv
        import re
        self.assertTrue(self.csv.is_file(), "编码表没播种，门禁只能各自为政")
        with self.csv.open(encoding="utf-8-sig", newline="") as fh:
            rows = list(_csv.DictReader(fh))
        self.assertEqual([r["编码"] for r in rows], ["%02d" % i for i in range(12)])
        # 与技能包那份人读表格逐字一致（播种是不是从那来的）
        doc = (Path(r"C:\Users\admin\.qoder-cn\skills\audit-standards") /
               "references" / "data-requests" / "类别编码.md"
               ).read_text(encoding="utf-8")   # M1：编码表仍留技能包，M2 入仓
        pairs = re.findall(r"^\|\s*(\d{2})\s*\|\s*([^|]+?)\s*\|", doc, re.M)
        self.assertEqual(len(pairs), 12, str(len(pairs)))
        self.assertEqual([n for _, n in pairs], [r["资料类别"] for r in rows])

    def test_notice_and_handover_agreeing_is_not_flagged(self):
        _write(self.proj / "02_准备" / "提供资料通知书.md", self.table(
            ["| 00 | 项目概况 | 低 | SX-001 | 基本情况表 |",
             "| 01 | 决策立项 | 高 | SX-001 | 可研批复 |"]))
        _write(self.proj / "02_准备" / "资料交接台账.md", self.table(
            ["| 00 | 项目概况 | 未收到 | 低 | SX-001 |",
             "| 01 | 决策立项 | 未收到 | 高 | SX-001 |"],
            header="| 编码 | 资料类别 | 状态 | 优先级 | 对应事项 |"))
        self.assertNotIn("CATEGORY_NAME_MISMATCH", self.codes())
        self.assertNotIn("CATEGORY_CODE_UNKNOWN", self.codes())

    def test_same_code_different_name_is_error(self):
        _write(self.proj / "02_准备" / "提供资料通知书.md", self.table(
            ["| 01 | 决策立项 | 高 | SX-001 | 可研批复 |"]))
        _write(self.proj / "02_准备" / "资料交接台账.md", self.table(
            ["| 01 | 立项决策 | 未收到 | 高 | SX-001 |"],
            header="| 编码 | 资料类别 | 状态 | 优先级 | 对应事项 |"))
        found = [f for f in cp.run_stage_gates(self.root, "2026-004", "准备")
                 if f.code == "CATEGORY_NAME_MISMATCH"]
        self.assertEqual(len(found), 1, self.codes())
        self.assertIn("01", found[0].message)

    def test_code_outside_the_authority_list_is_error(self):
        _write(self.proj / "02_准备" / "提供资料通知书.md", self.table(
            ["| 12 | 其他资料 | 低 | SX-002 | 补充 |"]))
        found = [f for f in cp.run_stage_gates(self.root, "2026-004", "准备")
                 if f.code == "CATEGORY_CODE_UNKNOWN"]
        self.assertEqual(len(found), 1, self.codes())
        self.assertIn("12", found[0].message)

    def test_docs_without_a_code_column_are_left_alone(self):
        """没编码表的文书不该被这条门禁拦——旧项目按老格式写的通知书不该突然报错。"""
        _write(self.proj / "02_准备" / "提供资料通知书.md",
               "| 资料 | 期限 |\n|---|---|\n| 财务账套 | 5 日 |\n")
        self.assertNotIn("CATEGORY_CODE_UNKNOWN", self.codes())
        self.assertNotIn("CATEGORY_NAME_MISMATCH", self.codes())


if __name__ == "__main__":
    unittest.main(verbosity=2)
