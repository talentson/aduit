# -*- coding: utf-8 -*-
"""项目台账阶段写入口的测试。

补这些用例的原因：`阶段` 原先没有写入口，bootstrap 固定写"准备"，于是
`run_all` 永远只跑准备分支——报告/整改/归档的门禁永不触发，整套校验的覆盖面
被静默削减。写入口必须有测试，否则下次改动又会无声退化。
"""
import sys
import tempfile
import unittest
from pathlib import Path

from auditengine import lib as lib
from auditengine import bootstrap as bs
from auditengine import ledger as ld
from auditengine import gates as cp


class ProjectStageTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        bs.bootstrap_root(self.root)
        self.proj = bs.ensure_project(self.root, "2026-080", "某某局", "预算执行审计")
        self.addCleanup(self._tmp.cleanup)

    def stage(self):
        return ld.query_project(self.root, "2026-080")[0]["阶段"]

    def test_default_stage_is_prepare(self):
        self.assertEqual(self.stage(), "准备")

    def test_update_stage_writes_ledger_and_leaves_the_card_alone(self):
        card_path = self.proj / "00_项目信息.md"
        before = card_path.read_text(encoding="utf-8")
        ld.update_project(self.root, "2026-080", "2026-080", {"阶段": "归档"})
        self.assertEqual(self.stage(), "归档")
        self.assertEqual(card_path.read_text(encoding="utf-8"), before,
                         "卡片是人工文书，引擎只写台账；不一致由 PROJECT_CARD_STAGE_STALE 报 WARN")

    def test_illegal_stage_rejected(self):
        with self.assertRaises(ValueError):
            ld.update_project(self.root, "2026-080", "2026-080", {"阶段": "快结束了"})

    def test_unknown_field_rejected(self):
        with self.assertRaises(ValueError):
            ld.update_project(self.root, "2026-080", "2026-080", {"壮态": "在办"})

    def test_unknown_project_code_rejected(self):
        with self.assertRaises(ValueError):
            ld.update_project(self.root, "2026-999", "2026-999", {"阶段": "实施"})

    def test_closeout_requires_archived_stage(self):
        with self.assertRaises(ValueError):
            ld.update_project(self.root, "2026-080", "2026-080", {"状态": "结项"})
        ld.update_project(self.root, "2026-080", "2026-080", {"阶段": "归档", "状态": "结项"})

    def test_stage_change_switches_which_gates_run(self):
        """核心：推进阶段后，被检查的东西必须真的变多——否则写入口是摆设。"""
        before = {f.code for f in cp.run_all(self.root, "2026-080")}
        ld.update_project(self.root, "2026-080", "2026-080", {"阶段": "归档"})
        after = {f.code for f in cp.run_all(self.root, "2026-080")}
        self.assertTrue(after - before,
                        f"改到归档阶段后没有任何新门禁被触发：{sorted(after)}")
        self.assertIn("ARCHIVE_MISMATCH", after)


if __name__ == "__main__":
    unittest.main(verbosity=2)
