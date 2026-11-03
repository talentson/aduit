# -*- coding: utf-8 -*-
"""阶段无关不变量的测试。

REG_STATUS_MISSING 原先只在 实施 分支、REMEDY_PLAN_MISSING 只在 整改 分支触发。
项目推进到 报告/归档 后，这两类坏状态就再没有任何码检查——静默放行。
现在它们进 run_invariant_gates，每个阶段都必须能咬住，测试逐阶段验证。
"""
import sys
import tempfile
import unittest
from pathlib import Path

from auditengine import bootstrap as bs
from auditengine import ledger as ld
from auditengine import gates as cp

ALL_STAGES = ["准备", "实施", "报告", "处理", "整改", "归档"]


class InvariantGateTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        bs.bootstrap_root(self.root)
        self.proj = bs.ensure_project(self.root, "2026-081", "某某局", "预算执行审计")
        item = ld.add_item(self.root, "2026-081", {
            "事项名称": "接待费", "对应实施方案条目": "第二节一",
            "审计目标": "核实", "拟用审计方法": "账表核查"})
        self.issue = ld.add_issue(self.root, "2026-081", {
            "来源事项": item, "问题标题": "超标准接待", "问题类别": "违反中央八项规定精神",
            "依据法规": "《审计法》", "依据条款": "第四十九条",
            "依据全文状态": "缺失", "依据来源": "待补",
            "底稿编号": "DG-001", "证据编号": "ZJ-001",
            "处理方式": "不予处理", "整改要求": "", "整改状态": "未整改",
            "流转状态": "定稿", "责任类型": "不适用"})
        for sub, name in (("03_实施/底稿", "DG-001_超标准接待.md"),
                          ("03_实施/证据", "ZJ-001_a.pdf")):
            d = self.proj / sub
            d.mkdir(parents=True, exist_ok=True)
            (d / name).write_text("x", encoding="utf-8")
        self.addCleanup(self._tmp.cleanup)

    def codes_at(self, stage):
        return {f.code for f in cp.run_stage_gates(self.root, "2026-081", stage)}

    def test_basis_status_checked_at_every_stage(self):
        for stage in ALL_STAGES:
            self.assertIn("REG_STATUS_MISSING", self.codes_at(stage),
                          f"推进到 {stage} 后无人检查依据全文状态=缺失")

    def test_remedy_plan_checked_at_every_stage(self):
        for stage in ALL_STAGES:
            self.assertIn("REMEDY_PLAN_MISSING", self.codes_at(stage),
                          f"推进到 {stage} 后无人检查定稿问题缺整改要求")

    def test_fixed_rows_stop_reporting(self):
        ld.update_issue(self.root, "2026-081", self.issue,
                        {"依据全文状态": "有全文", "整改要求": "清退",
                         "整改到期日": "2026-12-31"})
        codes = self.codes_at("归档")
        self.assertNotIn("REG_STATUS_MISSING", codes)
        self.assertNotIn("REMEDY_PLAN_MISSING", codes)

    def test_run_all_reports_both_after_stage_advance(self):
        ld.update_project(self.root, "2026-081", "2026-081", {"阶段": "归档"})
        codes = {f.code for f in cp.run_all(self.root, "2026-081")}
        self.assertIn("REG_STATUS_MISSING", codes)
        self.assertIn("REMEDY_PLAN_MISSING", codes)


if __name__ == "__main__":
    unittest.main(verbosity=2)
