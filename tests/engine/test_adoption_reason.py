# -*- coding: utf-8 -*-
"""采纳说明逐条理由的检查（规格 §5 报告阶段 WARN，此前无码实现）。"""
import sys
import tempfile
import unittest
from pathlib import Path

from auditengine import bootstrap as bs
from auditengine import gates as cp


def _write(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


class AdoptionReasonTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        bs.bootstrap_root(self.root)
        self.proj = bs.ensure_project(self.root, "2026-082", "某某局", "预算执行审计")
        self.addCleanup(self._tmp.cleanup)

    def codes(self):
        return {f.code for f in cp.run_stage_gates(self.root, "2026-082", "报告")}

    def test_bare_rejection_without_reason_is_warned(self):
        _write(self.proj / "04_报告" / "反馈意见采纳说明.md",
               "# 采纳说明\n\n- 反馈一：不采纳\n")
        self.assertIn("ADOPTION_REASON_MISSING", self.codes(),
                      "只写四个字不采纳，正是审理最常打回的地方")

    def test_reason_written_clears_the_warning(self):
        _write(self.proj / "04_报告" / "反馈意见采纳说明.md",
               "# 采纳说明\n\n- 反馈一：不采纳｜理由：该笔支出属单位内部审批权限，"
               "不构成审计发现问题，依据《预算法》第十四条\n")
        self.assertNotIn("ADOPTION_REASON_MISSING", self.codes())

    def test_partial_adoption_also_needs_reason(self):
        _write(self.proj / "04_报告" / "反馈意见采纳说明.md",
               "# 采纳说明\n\n- 反馈二：部分采纳\n")
        self.assertIn("ADOPTION_REASON_MISSING", self.codes())

    def test_plain_adoption_not_flagged(self):
        _write(self.proj / "04_报告" / "反馈意见采纳说明.md",
               "# 采纳说明\n\n- 反馈三：采纳，已据实调整报告第三节表述\n")
        self.assertNotIn("ADOPTION_REASON_MISSING", self.codes())


if __name__ == "__main__":
    unittest.main(verbosity=2)
